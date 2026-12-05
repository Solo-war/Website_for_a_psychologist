from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

import app.db as db_module
import app.main as main_module
from app.models import SavedProtocol, Subject
from app.schemas import UNAVAILABLE_INDICES_REASON


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Create a TestClient backed by an isolated database per test."""
    test_db_url = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tmp_path / 'test.db'}"

    engine_kwargs = db_module._build_engine_kwargs(test_db_url)
    test_engine = create_engine(test_db_url, **engine_kwargs)

    if test_db_url.startswith("sqlite"):

        @event.listens_for(test_engine, "connect")
        def _enable_fk(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    test_session_local = sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    monkeypatch.setattr(db_module, "engine", test_engine)
    monkeypatch.setattr(db_module, "SessionLocal", test_session_local)

    if test_db_url.startswith("postgresql"):
        db_module.Base.metadata.drop_all(bind=test_engine)
        db_module.Base.metadata.create_all(bind=test_engine)

    with TestClient(main_module.app) as test_client:
        yield test_client

    test_engine.dispose()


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


def test_health_and_demo_subject(client: TestClient) -> None:
    health_resp = client.get("/api/health")
    assert health_resp.status_code == 200
    assert health_resp.json() == {"status": "ok", "database": "ok"}

    demo_resp = client.get("/api/subjects/demo")
    assert demo_resp.status_code == 200
    demo_data = demo_resp.json()
    assert demo_data["subject_code"] == "demo-subject"
    assert demo_data["display_name"] == "Демонстрационный испытуемый"
    assert demo_data["is_demo"] is True
    assert demo_data["is_archived"] is False

    # Re-running init_db must remain idempotent
    db_module.init_db(max_retries=1, retry_delay=0)
    with db_module.SessionLocal() as db:
        subjects = db.scalars(select(Subject).where(Subject.subject_code == "demo-subject")).all()
        assert len(subjects) == 1


def test_full_five_table_completion_and_not_auto_saved(client: TestClient) -> None:
    create_resp = client.post("/api/sessions", json={"subject_code": "demo-subject"})
    assert create_resp.status_code == 201
    session_data = create_resp.json()
    session_code = session_data["session_code"]

    assert session_code.startswith("SCH-")
    assert session_data["status"] == "in_progress"
    assert session_data["status_label"] == "В процессе"
    assert session_data["mode"] == "standard_5x5"
    assert session_data["measurements"] == []
    assert session_data["total_duration_ms"] == 0
    assert session_data["total_errors"] == 0
    assert session_data["is_saved"] is False
    assert session_data["finished_at"] is None
    assert session_data["indices"] == {
        "available": False,
        "er": None,
        "vr": None,
        "pu": None,
        "reason": UNAVAILABLE_INDICES_REASON,
    }

    completed = _complete_all_tables(client, session_code)
    assert completed["status"] == "completed"
    assert completed["status_label"] == "Завершён"
    assert len(completed["measurements"]) == 5
    assert completed["total_duration_ms"] == 117600
    assert completed["total_errors"] == 4
    assert completed["is_saved"] is False
    assert completed["finished_at"] is not None
    assert completed["indices"]["available"] is False

    get_resp = client.get(f"/api/sessions/{session_code}")
    assert get_resp.status_code == 200
    assert get_resp.json()["status"] == "completed"
    assert get_resp.json()["is_saved"] is False

    # Completing UC-01 / viewing UC-02 must NOT add an entry to saved history
    history_resp = client.get("/api/protocols")
    assert history_resp.status_code == 200
    assert history_resp.json()["items"] == []


def test_table_sequence_and_validation_errors(client: TestClient) -> None:
    session_code = client.post("/api/sessions").json()["session_code"]

    # Out-of-order first table (2 instead of 1)
    bad_first = client.post(
        f"/api/sessions/{session_code}/tables",
        json={"table_number": 2, "duration_ms": 10000, "errors_count": 0},
    )
    assert bad_first.status_code == 409
    assert bad_first.json()["error"]["code"] == "INVALID_TABLE_SEQUENCE"

    # Record table 1 validly
    ok_first = client.post(
        f"/api/sessions/{session_code}/tables",
        json={"table_number": 1, "duration_ms": 15000, "errors_count": 1},
    )
    assert ok_first.status_code == 200

    # Duplicate table 1
    dup_first = client.post(
        f"/api/sessions/{session_code}/tables",
        json={"table_number": 1, "duration_ms": 15000, "errors_count": 0},
    )
    assert dup_first.status_code == 409
    assert dup_first.json()["error"]["code"] == "INVALID_TABLE_SEQUENCE"

    # Skip table 2 -> send table 3
    skip_second = client.post(
        f"/api/sessions/{session_code}/tables",
        json={"table_number": 3, "duration_ms": 12000, "errors_count": 0},
    )
    assert skip_second.status_code == 409
    assert skip_second.json()["error"]["code"] == "INVALID_TABLE_SEQUENCE"

    # Validation errors -> 422 VALIDATION_ERROR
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

    # Non-existent session
    missing_session = client.post(
        "/api/sessions/SCH-missing/tables",
        json={"table_number": 1, "duration_ms": 1000, "errors_count": 0},
    )
    assert missing_session.status_code == 404
    assert missing_session.json()["error"]["code"] == "SESSION_NOT_FOUND"


def test_abort_flow_and_reject_saving_non_completed_session(client: TestClient) -> None:
    session_code = client.post("/api/sessions", json={}).json()["session_code"]

    # Attempting to save in_progress session must fail with 409 SESSION_NOT_COMPLETED
    save_in_progress = client.post("/api/protocols", json={"session_code": session_code})
    assert save_in_progress.status_code == 409
    assert save_in_progress.json()["error"]["code"] == "SESSION_NOT_COMPLETED"

    # Complete 3 tables then abort before first click on table 4 (UC-01 A2)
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
    assert aborted["is_saved"] is False

    # Cannot record more tables or abort again
    after_abort_table = client.post(
        f"/api/sessions/{session_code}/tables",
        json={"table_number": 4, "duration_ms": 10000, "errors_count": 0},
    )
    assert after_abort_table.status_code == 409
    assert after_abort_table.json()["error"]["code"] == "SESSION_NOT_IN_PROGRESS"

    double_abort = client.post(f"/api/sessions/{session_code}/abort")
    assert double_abort.status_code == 409
    assert double_abort.json()["error"]["code"] == "SESSION_NOT_IN_PROGRESS"

    # UC-03 A2: aborted session cannot be saved to history
    save_aborted = client.post("/api/protocols", json={"session_code": session_code})
    assert save_aborted.status_code == 409
    assert save_aborted.json()["error"]["code"] == "SESSION_NOT_COMPLETED"


def test_idempotent_protocol_save_and_history_list_detail(client: TestClient) -> None:
    # First completed session
    session_1 = client.post("/api/sessions").json()["session_code"]
    _complete_all_tables(client, session_1)

    first_save = client.post("/api/protocols", json={"session_code": session_1})
    assert first_save.status_code == 201
    first_body = first_save.json()
    assert first_body["created"] is True
    assert first_body["message"] == "Результат сохранён"
    assert first_body["protocol"]["protocol_code"].startswith("PRT-")
    assert first_body["protocol"]["session_code"] == session_1
    assert first_body["protocol"]["status"] == "completed"
    assert first_body["protocol"]["status_label"] == "Завершён"
    assert first_body["protocol"]["total_duration_ms"] == 117600
    assert first_body["protocol"]["total_errors"] == 4
    assert first_body["protocol"]["indices"]["available"] is False

    # UC-03 A3: repeat save returns 200 and same protocol without duplicate
    repeat_save = client.post("/api/protocols", json={"session_code": session_1})
    assert repeat_save.status_code == 200
    repeat_body = repeat_save.json()
    assert repeat_body["created"] is False
    assert repeat_body["message"] == "Результат сохранён"
    assert repeat_body["protocol"]["protocol_code"] == first_body["protocol"]["protocol_code"]

    # Session endpoint now reflects is_saved=True
    session_after_save = client.get(f"/api/sessions/{session_1}").json()
    assert session_after_save["is_saved"] is True

    # Second completed session saved later should appear first in descending order
    session_2 = client.post("/api/sessions").json()["session_code"]
    _complete_all_tables(client, session_2)
    second_save = client.post("/api/protocols", json={"session_code": session_2})
    assert second_save.status_code == 201

    # UC-04 list
    list_resp = client.get("/api/protocols", params={"subject_code": "demo-subject"})
    assert list_resp.status_code == 200
    list_data = list_resp.json()
    assert list_data["subject"]["subject_code"] == "demo-subject"
    assert len(list_data["items"]) == 2
    assert list_data["items"][0]["session_code"] == session_2
    assert list_data["items"][1]["session_code"] == session_1
    assert list_data["items"][0]["tables_completed"] == 5

    # UC-04 detail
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
    session_code = client.post("/api/sessions").json()["session_code"]
    _complete_all_tables(client, session_code)

    # First save normally so row exists, then simulate a race where _load_protocol
    # returns None before insert, triggering IntegrityError on commit.
    first = client.post("/api/protocols", json={"session_code": session_code})
    assert first.status_code == 201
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


def test_archived_subject_cannot_start_session(client: TestClient) -> None:
    with db_module.SessionLocal() as db:
        archived = Subject(
            subject_code="archived-subject",
            display_name="Архивный испытуемый",
            is_demo=False,
            is_archived=True,
        )
        db.add(archived)
        db.commit()

    resp = client.post("/api/sessions", json={"subject_code": "archived-subject"})
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "SUBJECT_ARCHIVED"

    missing = client.post("/api/sessions", json={"subject_code": "nonexistent"})
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "SUBJECT_NOT_FOUND"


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

    calls: list[bool] = []
    original_load = services_module._load_session

    def spy_load(db, session_code: str, *, for_update: bool = False):
        calls.append(for_update)
        return original_load(db, session_code, for_update=for_update)

    monkeypatch.setattr(services_module, "_load_session", spy_load)
    created = client.post("/api/sessions", json={}).json()
    code = created["session_code"]

    client.post(
        f"/api/sessions/{code}/tables",
        json={"table_number": 1, "duration_ms": 1000, "errors_count": 0},
    )
    client.post(f"/api/sessions/{code}/abort", json={})

    assert True in calls


def test_abort_records_current_table_number(client: TestClient) -> None:
    code = client.post("/api/sessions", json={}).json()["session_code"]
    resp = client.post(f"/api/sessions/{code}/abort", json={"current_table_number": 3})
    assert resp.status_code == 200
    assert resp.json()["aborted_at_table_number"] == 3


def test_list_protocols_supports_limit_and_offset(client: TestClient) -> None:
    for _ in range(3):
        code = client.post("/api/sessions", json={}).json()["session_code"]
        _complete_all_tables(client, code)
        assert client.post("/api/protocols", json={"session_code": code}).status_code == 201

    page = client.get("/api/protocols?limit=2&offset=1")
    assert page.status_code == 200
    body = page.json()
    assert body["total"] == 3
    assert body["limit"] == 2
    assert body["offset"] == 1
    assert len(body["items"]) == 2





