from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

import app.db as db_module
import app.main as main_module
from app.config import settings
from app.models import SavedProtocol, Subject, User
from app.schemas import UNAVAILABLE_INDICES_REASON
from app.security import hash_password


def _create_patient_in_db(username: str, password: str, display_name: str = "Пациент") -> Subject:
    with db_module.SessionLocal() as db:
        user = User(
            username=username,
            password_hash=hash_password(password),
            role="patient",
            display_name=display_name,
            is_active=True,
        )
        db.add(user)
        db.flush()
        subject = Subject(
            subject_code=f"SUBJ-{username}",
            display_name=display_name,
            user_id=user.id,
            is_demo=False,
            is_archived=False,
        )
        db.add(subject)
        db.commit()
        db.refresh(subject)
        return subject


def _login(client: TestClient, username: str, password: str) -> dict:
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200
    return resp.json()


def _create_and_login_patient(
    client: TestClient,
    username: str = "patient1",
    password: str = "Pass1234",
    display_name: str = "Пациент Первый",
) -> Subject:
    subject = _create_patient_in_db(username, password, display_name)
    _login(client, username, password)
    return subject


def _complete_all_tables(client: TestClient, session_code: str) -> dict:
    measurements = [
        {"table_number": 1, "duration_ms": 24350, "errors_count": 1},
        {"table_number": 2, "duration_ms": 22100, "errors_count": 0},
        {"table_number": 3, "duration_ms": 25800, "errors_count": 2},
        {"table_number": 4, "duration_ms": 23400, "errors_count": 0},
        {"table_number": 5, "duration_ms": 21950, "errors_count": 1},
    ]
    last_payload = {}
    for item in measurements:
        resp = client.post(f"/api/sessions/{session_code}/tables", json=item)
        assert resp.status_code == 200
        last_payload = resp.json()
    return last_payload


def test_patient_routes_require_patient_auth_and_demo_removed(client: TestClient) -> None:
    assert client.get("/api/subjects/demo").status_code == 404
    assert client.post("/api/sessions").status_code == 401
    assert client.get("/api/protocols").status_code == 401

    _login(client, settings.ADMIN_USERNAME, settings.ADMIN_PASSWORD)
    admin_start = client.post("/api/sessions")
    assert admin_start.status_code == 403
    assert admin_start.json()["error"]["code"] == "FORBIDDEN"

    admin_hist = client.get("/api/protocols")
    assert admin_hist.status_code == 403
    assert admin_hist.json()["error"]["code"] == "FORBIDDEN"


def test_cross_patient_idor_is_blocked(client: TestClient) -> None:
    _create_and_login_patient(client, username="patient_a", display_name="Пациент А")
    session_code = client.post("/api/sessions").json()["session_code"]
    in_progress_code = client.post("/api/sessions").json()["session_code"]
    _complete_all_tables(client, session_code)
    assert client.post("/api/protocols", json={"session_code": session_code}).status_code == 200
    client.post("/api/auth/logout")

    _create_and_login_patient(client, username="patient_b", display_name="Пациент Б")

    for method, url, body in [
        ("GET", f"/api/sessions/{session_code}", None),
        ("POST", f"/api/sessions/{in_progress_code}/tables", {"table_number": 1, "duration_ms": 1000, "errors_count": 0}),
        ("POST", f"/api/sessions/{in_progress_code}/abort", {}),
        ("POST", "/api/protocols", {"session_code": session_code}),
        ("GET", f"/api/protocols/{session_code}", None),
    ]:
        resp = client.request(method, url, json=body)
        assert resp.status_code == 403, f"Expected 403 for {method} {url}, got {resp.status_code}"
        assert resp.json()["error"]["code"] == "FORBIDDEN"

    hist = client.get("/api/protocols")
    assert hist.status_code == 200
    assert hist.json()["total"] == 0
    assert hist.json()["items"] == []


def test_full_five_table_completion_auto_saves_protocol(client: TestClient) -> None:
    subject = _create_and_login_patient(client)
    create_resp = client.post("/api/sessions")
    assert create_resp.status_code == 201
    session_data = create_resp.json()
    session_code = session_data["session_code"]

    assert session_code.startswith("SCH-")
    assert session_data["subject"]["subject_code"] == subject.subject_code
    assert session_data["status"] == "in_progress"
    assert session_data["status_label"] == "В процессе"
    assert session_data["mode"] == "standard_5x5"
    assert session_data["measurements"] == []
    assert session_data["total_duration_ms"] == 0
    assert session_data["total_errors"] == 0
    assert session_data["is_saved"] is False
    assert session_data["finished_at"] is None
    from app.schemas import INCOMPLETE_SERIES_INDICES_REASON

    assert session_data["indices"] == {
        "available": False,
        "er": None,
        "vr": None,
        "pu": None,
        "reason": INCOMPLETE_SERIES_INDICES_REASON,
    }

    completed = _complete_all_tables(client, session_code)
    assert completed["status"] == "completed"
    assert completed["status_label"] == "Завершён"
    assert len(completed["measurements"]) == 5
    assert completed["total_duration_ms"] == 117600
    assert completed["total_errors"] == 4
    assert completed["is_saved"] is True
    assert completed["finished_at"] is not None
    assert completed["indices"] == {
        "available": True,
        "er": 23.52,
        "vr": 1.04,
        "pu": 0.99,
        "reason": None,
    }

    get_resp = client.get(f"/api/sessions/{session_code}")
    assert get_resp.status_code == 200
    assert get_resp.json()["status"] == "completed"
    assert get_resp.json()["is_saved"] is True

    history_resp = client.get("/api/protocols")
    assert history_resp.status_code == 200
    history_body = history_resp.json()
    assert history_body["total"] == 1
    assert history_body["items"][0]["session_code"] == session_code
    assert history_body["items"][0]["status"] == "completed"
    assert history_body["items"][0]["status_label"] == "Завершён"
    assert history_body["items"][0]["tables_completed"] == 5

    idempotent_save = client.post("/api/protocols", json={"session_code": session_code})
    assert idempotent_save.status_code == 200
    assert idempotent_save.json()["created"] is False


def test_table_sequence_and_validation_errors(client: TestClient) -> None:
    _create_and_login_patient(client)
    session_code = client.post("/api/sessions").json()["session_code"]

    bad_first = client.post(
        f"/api/sessions/{session_code}/tables",
        json={"table_number": 2, "duration_ms": 10000, "errors_count": 0},
    )
    assert bad_first.status_code == 409
    assert bad_first.json()["error"]["code"] == "INVALID_TABLE_SEQUENCE"

    ok_first = client.post(
        f"/api/sessions/{session_code}/tables",
        json={"table_number": 1, "duration_ms": 15000, "errors_count": 1},
    )
    assert ok_first.status_code == 200

    dup_first = client.post(
        f"/api/sessions/{session_code}/tables",
        json={"table_number": 1, "duration_ms": 15000, "errors_count": 0},
    )
    assert dup_first.status_code == 409
    assert dup_first.json()["error"]["code"] == "INVALID_TABLE_SEQUENCE"

    skip_second = client.post(
        f"/api/sessions/{session_code}/tables",
        json={"table_number": 3, "duration_ms": 12000, "errors_count": 0},
    )
    assert skip_second.status_code == 409
    assert skip_second.json()["error"]["code"] == "INVALID_TABLE_SEQUENCE"

    out_of_range = client.post(
        f"/api/sessions/{session_code}/tables",
        json={"table_number": 6, "duration_ms": 12000, "errors_count": 0},
    )
    assert out_of_range.status_code == 422
    assert out_of_range.json()["error"]["code"] == "VALIDATION_ERROR"

    negative_duration = client.post(
        f"/api/sessions/{session_code}/tables",
        json={"table_number": 2, "duration_ms": -1, "errors_count": 0},
    )
    assert negative_duration.status_code == 422
    assert negative_duration.json()["error"]["code"] == "VALIDATION_ERROR"

    missing_session = client.post(
        "/api/sessions/SCH-missing/tables",
        json={"table_number": 1, "duration_ms": 1000, "errors_count": 0},
    )
    assert missing_session.status_code == 404
    assert missing_session.json()["error"]["code"] == "SESSION_NOT_FOUND"


def test_abort_flow_auto_saves_and_rejects_in_progress_save(client: TestClient) -> None:
    _create_and_login_patient(client)
    session_code = client.post("/api/sessions").json()["session_code"]

    save_in_progress = client.post("/api/protocols", json={"session_code": session_code})
    assert save_in_progress.status_code == 409
    assert save_in_progress.json()["error"]["code"] == "SESSION_NOT_COMPLETED"
    assert client.get("/api/protocols").json()["items"] == []

    for num, dur, err in [(1, 20000, 0), (2, 21000, 1), (3, 19500, 2)]:
        resp = client.post(
            f"/api/sessions/{session_code}/tables",
            json={"table_number": num, "duration_ms": dur, "errors_count": err},
        )
        assert resp.status_code == 200

    abort_resp = client.post(
        f"/api/sessions/{session_code}/abort",
        json={"current_table_number": 4},
    )
    assert abort_resp.status_code == 200
    aborted = abort_resp.json()
    assert aborted["status"] == "aborted"
    assert aborted["status_label"] == "Прерван"
    assert len(aborted["measurements"]) == 3
    assert aborted["total_duration_ms"] == 60500
    assert aborted["total_errors"] == 3
    assert aborted["finished_at"] is not None
    assert aborted["is_saved"] is True
    assert aborted["indices"]["available"] is False

    history = client.get("/api/protocols").json()
    assert history["total"] == 1
    assert history["items"][0]["session_code"] == session_code
    assert history["items"][0]["status"] == "aborted"
    assert history["items"][0]["status_label"] == "Прерван"
    assert history["items"][0]["tables_completed"] == 3
    assert history["items"][0]["total_duration_ms"] == 60500
    assert history["items"][0]["total_errors"] == 3

    detail = client.get(f"/api/protocols/{session_code}")
    assert detail.status_code == 200
    assert detail.json()["status"] == "aborted"
    assert detail.json()["status_label"] == "Прерван"
    assert detail.json()["indices"]["available"] is False
    assert len(detail.json()["measurements"]) == 3

    after_abort_table = client.post(
        f"/api/sessions/{session_code}/tables",
        json={"table_number": 4, "duration_ms": 10000, "errors_count": 0},
    )
    assert after_abort_table.status_code == 409
    assert after_abort_table.json()["error"]["code"] == "SESSION_NOT_IN_PROGRESS"

    double_abort = client.post(f"/api/sessions/{session_code}/abort")
    assert double_abort.status_code == 409
    assert double_abort.json()["error"]["code"] == "SESSION_NOT_IN_PROGRESS"

    save_aborted = client.post("/api/protocols", json={"session_code": session_code})
    assert save_aborted.status_code == 200
    assert save_aborted.json()["created"] is False
    assert save_aborted.json()["protocol"]["status"] == "aborted"
    assert save_aborted.json()["protocol"]["status_label"] == "Прерван"


def test_abort_with_zero_tables_auto_saves_empty_protocol(client: TestClient) -> None:
    _create_and_login_patient(client)
    session_code = client.post("/api/sessions").json()["session_code"]

    abort_resp = client.post(
        f"/api/sessions/{session_code}/abort",
        json={"current_table_number": 1},
    )
    assert abort_resp.status_code == 200
    aborted = abort_resp.json()
    assert aborted["status"] == "aborted"
    assert aborted["status_label"] == "Прерван"
    assert aborted["is_saved"] is True
    assert aborted["aborted_at_table_number"] == 1
    assert aborted["measurements"] == []
    assert aborted["total_duration_ms"] == 0
    assert aborted["total_errors"] == 0
    assert aborted["indices"]["available"] is False

    retry = client.post(
        f"/api/sessions/{session_code}/abort",
        json={"current_table_number": 1},
    )
    assert retry.status_code == 200
    assert retry.json() == aborted

    with db_module.SessionLocal() as db:
        rows = db.scalars(
            select(SavedProtocol).where(SavedProtocol.session_code == session_code)
        ).all()
        assert len(rows) == 1

    history = client.get("/api/protocols").json()
    assert history["total"] == 1
    assert history["items"][0]["status"] == "aborted"
    assert history["items"][0]["status_label"] == "Прерван"
    assert history["items"][0]["tables_completed"] == 0
    assert history["items"][0]["total_duration_ms"] == 0

    detail = client.get(f"/api/protocols/{session_code}")
    assert detail.status_code == 200
    assert detail.json()["measurements"] == []
    assert detail.json()["indices"]["available"] is False

    report = client.get(f"/api/protocols/{session_code}/report")
    assert report.status_code == 200
    assert report.content.startswith(b"%PDF")


def test_auto_save_is_atomic_on_commit_failure(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sqlalchemy.orm import Session as OrmSession

    _create_and_login_patient(client)
    complete_code = client.post("/api/sessions").json()["session_code"]
    for number in range(1, 5):
        assert client.post(
            f"/api/sessions/{complete_code}/tables",
            json={"table_number": number, "duration_ms": 1000, "errors_count": 0},
        ).status_code == 200

    abort_code = client.post("/api/sessions").json()["session_code"]
    original_commit = OrmSession.commit

    def fail_commit(self):
        raise RuntimeError("simulated commit failure")

    monkeypatch.setattr(OrmSession, "commit", fail_commit)
    with pytest.raises(RuntimeError, match="simulated commit failure"):
        client.post(
            f"/api/sessions/{complete_code}/tables",
            json={"table_number": 5, "duration_ms": 1000, "errors_count": 0},
        )
    with pytest.raises(RuntimeError, match="simulated commit failure"):
        client.post(f"/api/sessions/{abort_code}/abort", json={"current_table_number": 1})
    monkeypatch.setattr(OrmSession, "commit", original_commit)

    assert client.get(f"/api/sessions/{complete_code}").json()["status"] == "in_progress"
    assert client.get(f"/api/sessions/{complete_code}").json()["is_saved"] is False
    assert client.get(f"/api/sessions/{abort_code}").json()["status"] == "in_progress"
    assert client.get(f"/api/sessions/{abort_code}").json()["is_saved"] is False
    assert client.get("/api/protocols").json()["total"] == 0


def test_idempotent_protocol_save_and_history_list_detail(client: TestClient) -> None:
    subject = _create_and_login_patient(client)

    session_1 = client.post("/api/sessions").json()["session_code"]
    _complete_all_tables(client, session_1)

    first_save = client.post("/api/protocols", json={"session_code": session_1})
    assert first_save.status_code == 200
    first_body = first_save.json()
    assert first_body["created"] is False
    assert first_body["message"] == "Результат сохранён"
    assert first_body["protocol"]["protocol_code"].startswith("PRT-")
    assert first_body["protocol"]["session_code"] == session_1
    assert first_body["protocol"]["status"] == "completed"
    assert first_body["protocol"]["status_label"] == "Завершён"
    assert first_body["protocol"]["total_duration_ms"] == 117600
    assert first_body["protocol"]["total_errors"] == 4
    assert first_body["protocol"]["indices"] == {
        "available": True,
        "er": 23.52,
        "vr": 1.04,
        "pu": 0.99,
        "reason": None,
    }

    repeat_save = client.post("/api/protocols", json={"session_code": session_1})
    assert repeat_save.status_code == 200
    repeat_body = repeat_save.json()
    assert repeat_body["created"] is False
    assert repeat_body["message"] == "Результат сохранён"
    assert repeat_body["protocol"]["protocol_code"] == first_body["protocol"]["protocol_code"]

    session_after_save = client.get(f"/api/sessions/{session_1}").json()
    assert session_after_save["is_saved"] is True

    session_2 = client.post("/api/sessions").json()["session_code"]
    _complete_all_tables(client, session_2)
    second_save = client.post("/api/protocols", json={"session_code": session_2})
    assert second_save.status_code == 200
    assert second_save.json()["created"] is False

    list_resp = client.get("/api/protocols")
    assert list_resp.status_code == 200
    list_data = list_resp.json()
    assert list_data["subject"]["subject_code"] == subject.subject_code
    assert len(list_data["items"]) == 2
    assert list_data["items"][0]["session_code"] == session_2
    assert list_data["items"][1]["session_code"] == session_1
    assert list_data["items"][0]["tables_completed"] == 5

    detail_resp = client.get(f"/api/protocols/{session_1}")
    assert detail_resp.status_code == 200
    detail_data = detail_resp.json()
    assert detail_data["protocol_code"] == first_body["protocol"]["protocol_code"]
    assert len(detail_data["measurements"]) == 5

    missing_detail = client.get("/api/protocols/SCH-unknown")
    assert missing_detail.status_code == 404
    assert missing_detail.json()["error"]["code"] == "PROTOCOL_NOT_FOUND"


def test_save_protocol_handles_unique_constraint_race(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _create_and_login_patient(client)
    session_code = client.post("/api/sessions").json()["session_code"]
    _complete_all_tables(client, session_code)

    first = client.post("/api/protocols", json={"session_code": session_code})
    assert first.status_code == 200
    assert first.json()["created"] is False
    expected_protocol_code = first.json()["protocol"]["protocol_code"]

    import app.services as services_module

    original_load_protocol = services_module._load_protocol
    calls = {"count": 0}

    def fake_load_protocol(db, code):
        calls["count"] += 1
        if calls["count"] == 1:
            return None
        return original_load_protocol(db, code)

    monkeypatch.setattr(services_module, "_load_protocol", fake_load_protocol)

    race_resp = client.post("/api/protocols", json={"session_code": session_code})
    assert race_resp.status_code == 200
    race_body = race_resp.json()
    assert race_body["created"] is False
    assert race_body["protocol"]["protocol_code"] == expected_protocol_code

    with db_module.SessionLocal() as db:
        rows = db.scalars(
            select(SavedProtocol).where(SavedProtocol.session_code == session_code)
        ).all()
        assert len(rows) == 1


def test_health_returns_503_when_db_unavailable(client: TestClient) -> None:
    def broken_db():
        class BrokenSession:
            def execute(self, *_args, **_kwargs):
                raise OperationalError("SELECT 1", {}, Exception("connection refused"))

        yield BrokenSession()

    main_module.app.dependency_overrides[db_module.get_db] = broken_db
    try:
        resp = client.get("/api/health")
        assert resp.status_code == 503
        assert resp.json()["error"]["code"] == "DATABASE_UNAVAILABLE"
    finally:
        main_module.app.dependency_overrides.clear()


def test_compute_measurements_summary_orders_and_sums() -> None:
    from app.models import SessionTableMeasurement
    from app.services import compute_measurements_summary

    raw = [
        SessionTableMeasurement(table_number=2, duration_ms=2000, errors_count=1),
        SessionTableMeasurement(table_number=1, duration_ms=1500, errors_count=0),
    ]
    ordered, total_ms, total_errors = compute_measurements_summary(raw)
    assert [m.table_number for m in ordered] == [1, 2]
    assert total_ms == 3500
    assert total_errors == 1


def test_state_mutations_request_row_lock(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.services as services_module

    _create_and_login_patient(client)
    calls: list[bool] = []
    original_load = services_module._load_session

    def spy_load(db, session_code: str, *, for_update: bool = False):
        calls.append(for_update)
        return original_load(db, session_code, for_update=for_update)

    monkeypatch.setattr(services_module, "_load_session", spy_load)
    created = client.post("/api/sessions").json()
    code = created["session_code"]

    client.post(
        f"/api/sessions/{code}/tables",
        json={"table_number": 1, "duration_ms": 1000, "errors_count": 0},
    )
    client.post(f"/api/sessions/{code}/abort", json={})

    assert True in calls


def test_abort_records_current_table_number(client: TestClient) -> None:
    _create_and_login_patient(client)
    code = client.post("/api/sessions").json()["session_code"]
    wrong = client.post(f"/api/sessions/{code}/abort", json={"current_table_number": 3})
    assert wrong.status_code == 409
    assert client.get(f"/api/sessions/{code}").json()["status"] == "in_progress"
    for number in (1, 2):
        assert client.post(
            f"/api/sessions/{code}/tables",
            json={"table_number": number, "duration_ms": 1000},
        ).status_code == 200
    resp = client.post(f"/api/sessions/{code}/abort", json={"current_table_number": 3})
    assert resp.status_code == 200
    assert resp.json()["aborted_at_table_number"] == 3
    assert resp.json()["is_saved"] is True
    retry = client.post(f"/api/sessions/{code}/abort", json={"current_table_number": 3})
    assert retry.status_code == 200
    assert retry.json() == resp.json()


def test_retry_committed_measurement_does_not_duplicate_or_change_result(client: TestClient) -> None:
    _create_and_login_patient(client)
    code = client.post("/api/sessions").json()["session_code"]
    for number in range(1, 6):
        payload = {"table_number": number, "duration_ms": 1000 + number, "errors_count": 1}
        recorded = client.post(f"/api/sessions/{code}/tables", json=payload)
        assert recorded.status_code == 200
        retry = client.post(f"/api/sessions/{code}/tables", json=payload)
        assert retry.status_code == 200
        assert retry.json() == recorded.json()
    assert retry.json()["status"] == "completed"
    assert retry.json()["is_saved"] is True
    assert retry.json()["total_errors"] == 5
    assert client.post("/api/protocols", json={"session_code": code}).status_code == 200
    with db_module.SessionLocal() as db:
        rows = db.scalars(
            select(SavedProtocol).where(SavedProtocol.session_code == code)
        ).all()
        assert len(rows) == 1


def test_concurrent_measurement_retries_on_postgresql(client: TestClient) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    if db_module.engine.dialect.name != "postgresql":
        pytest.skip("Requires PostgreSQL row locks")

    _create_and_login_patient(client)
    code = client.post("/api/sessions").json()["session_code"]
    barrier = Barrier(2, timeout=5)

    def submit(_):
        barrier.wait()
        return client.post(
            f"/api/sessions/{code}/tables",
            json={"table_number": 1, "duration_ms": 1250, "errors_count": 1},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(submit, range(2)))
    assert [response.status_code for response in responses] == [200, 200]
    state = client.get(f"/api/sessions/{code}").json()
    assert state["measurements"] == [{"table_number": 1, "duration_ms": 1250, "errors_count": 1}]
    assert state["total_duration_ms"] == 1250


def test_measurement_limits_keep_session_totals_storable(client: TestClient) -> None:
    _create_and_login_patient(client)
    code = client.post("/api/sessions").json()["session_code"]
    url = f"/api/sessions/{code}/tables"
    maximum = 2**31 - 1
    assert client.post(url, json={"table_number": 1, "duration_ms": maximum + 1}).status_code == 422
    assert client.post(
        url, json={"table_number": 1, "duration_ms": maximum, "errors_count": maximum}
    ).status_code == 200
    for invalid in ({"duration_ms": 1}, {"duration_ms": 0, "errors_count": 1}):
        assert client.post(url, json={"table_number": 2, **invalid}).status_code == 422
    for number in range(2, 6):
        assert client.post(url, json={"table_number": number, "duration_ms": 0}).status_code == 200
    saved = client.post("/api/protocols", json={"session_code": code})
    assert saved.status_code == 200
    assert saved.json()["created"] is False
    assert saved.json()["protocol"]["total_duration_ms"] == maximum
    assert saved.json()["protocol"]["total_errors"] == maximum


def test_list_protocols_supports_limit_and_offset(client: TestClient) -> None:
    _create_and_login_patient(client)
    for _ in range(3):
        code = client.post("/api/sessions").json()["session_code"]
        _complete_all_tables(client, code)
        assert client.post("/api/protocols", json={"session_code": code}).status_code == 200

    page = client.get("/api/protocols?limit=2&offset=1")
    assert page.status_code == 200
    body = page.json()
    assert body["total"] == 3
    assert body["limit"] == 2
    assert body["offset"] == 1
    assert len(body["items"]) == 2
    empty_page = client.get("/api/protocols?limit=2&offset=8").json()
    assert empty_page["total"] == 3
    assert empty_page["items"] == []


def test_protocol_pagination_rejects_offset_outside_database_range(client: TestClient) -> None:
    subject = _create_and_login_patient(client)
    invalid_offset = 2**63
    result = client.get(f"/api/protocols?offset={invalid_offset}")
    assert result.status_code == 422
    _login(client, settings.ADMIN_USERNAME, settings.ADMIN_PASSWORD)
    for path in (f"/api/admin/patients/{subject.subject_code}/protocols", "/api/admin/protocols/summary"):
        assert client.get(path, params={"offset": invalid_offset}).status_code == 422


def test_postgresql_fixture_uses_private_schema(client: TestClient) -> None:
    from sqlalchemy import text

    if db_module.engine.dialect.name != "postgresql":
        pytest.skip("Requires PostgreSQL schemas")
    with db_module.SessionLocal() as db:
        assert db.scalar(text("SELECT current_schema()")).startswith("test_")
        assert "public" not in db.scalar(text("SELECT current_schemas(false)"))
    assert client.get("/api/health").status_code == 200


def test_protocol_list_count_and_page_share_one_postgresql_snapshot(client: TestClient) -> None:
    from datetime import datetime, timezone
    from sqlalchemy import event
    from app.models import SessionTableMeasurement, TestSession
    from app.services import query_subject_protocols, save_session_protocol

    if db_module.engine.dialect.name != "postgresql":
        pytest.skip("Requires PostgreSQL READ COMMITTED")

    subject = _create_and_login_patient(client)
    session_code = "SCH-snaptest1"
    now = datetime.now(timezone.utc)
    with db_module.SessionLocal() as seed_db:
        ts = TestSession(
            session_code=session_code,
            subject_id=subject.id,
            status="completed",
            mode="standard_5x5",
            conditions={"mode": "standard_5x5", "table_count": 5, "grid_size": 5},
            started_at=now,
            finished_at=now,
        )
        seed_db.add(ts)
        seed_db.flush()
        for num in range(1, 6):
            seed_db.add(
                SessionTableMeasurement(
                    session_id=ts.id,
                    table_number=num,
                    duration_ms=20000,
                    errors_count=0,
                    completed_at=now,
                )
            )
        seed_db.commit()
    saved_during_read = False

    with db_module.SessionLocal() as reader:
        def save_between_statements(_conn, _cursor, statement, _params, _context, _executemany):
            nonlocal saved_during_read
            if not saved_during_read and "saved_protocols" in statement.lower():
                saved_during_read = True
                with db_module.SessionLocal() as writer:
                    created, _ = save_session_protocol(writer, session_code, writer.get(Subject, subject.id))
                    assert created

        connection = reader.connection()
        event.listen(connection, "after_cursor_execute", save_between_statements)
        try:
            items, total = query_subject_protocols(reader, subject.id)
        finally:
            event.remove(connection, "after_cursor_execute", save_between_statements)
        assert saved_during_read
        assert len(items) == total
        items, total = query_subject_protocols(reader, subject.id)
        assert total == len(items) == 1


def test_compute_indices_calculates_classic_er_vr_pu_and_guards_edge_cases() -> None:
    from app.schemas import (
        INCOMPLETE_SERIES_INDICES_REASON,
        ZERO_DURATION_INDICES_REASON,
        TableMeasurement,
    )
    from app.services import compute_indices

    complete = [
        TableMeasurement(table_number=1, duration_ms=24350, errors_count=1),
        TableMeasurement(table_number=2, duration_ms=22100, errors_count=0),
        TableMeasurement(table_number=3, duration_ms=25800, errors_count=2),
        TableMeasurement(table_number=4, duration_ms=23400, errors_count=0),
        TableMeasurement(table_number=5, duration_ms=21950, errors_count=1),
    ]
    ok = compute_indices(complete)
    assert ok.available is True
    assert ok.er == 23.52
    assert ok.vr == 1.04
    assert ok.pu == 0.99
    assert ok.reason is None

    incomplete = compute_indices(complete[:3])
    assert incomplete.available is False
    assert incomplete.er is None
    assert incomplete.vr is None
    assert incomplete.pu is None
    assert incomplete.reason == INCOMPLETE_SERIES_INDICES_REASON
    duplicate = compute_indices([*complete, complete[0]])
    assert duplicate.available is False
    assert duplicate.reason == INCOMPLETE_SERIES_INDICES_REASON

    zero_dur = compute_indices(
        [TableMeasurement(table_number=i, duration_ms=0, errors_count=0) for i in range(1, 6)]
    )
    assert zero_dur.available is False
    assert zero_dur.er is None
    assert zero_dur.vr is None
    assert zero_dur.pu is None
    assert zero_dur.reason == ZERO_DURATION_INDICES_REASON

