from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import sessionmaker


def test_password_hashing_and_token_helpers() -> None:
    from app.security import (
        generate_session_token,
        hash_password,
        hash_session_token,
        normalize_username,
        verify_password,
    )

    assert normalize_username("  Ivanov.1  ") == "ivanov.1"
    hashed = hash_password("Secret123!")
    assert "Secret123!" not in hashed
    assert verify_password("Secret123!", hashed) is True
    assert verify_password("WrongPass!", hashed) is False
    assert verify_password("Secret123!", "scrypt$00$") is False

    token_a = generate_session_token()
    token_b = generate_session_token()
    assert token_a != token_b
    assert len(hash_session_token(token_a)) == 64


def test_concurrent_patient_creation_preserves_unique_login(client, monkeypatch) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    import app.admin_service as service
    from app.config import settings

    assert client.post("/api/auth/login", json={
        "username": settings.ADMIN_USERNAME, "password": settings.ADMIN_PASSWORD,
    }).status_code == 200
    original_hash = service.hash_password
    barrier = Barrier(2, timeout=5)

    def synchronized_hash(password):
        result = original_hash(password)
        barrier.wait()
        return result

    monkeypatch.setattr(service, "hash_password", synchronized_hash)
    payload = {"username": "racing_patient", "password": "Secret123", "display_name": "Пациент"}
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: client.post("/api/admin/patients", json=payload), range(2)))
    assert sorted(response.status_code for response in responses) == [201, 409]
    assert client.get("/api/admin/patients").json()["total"] == 1


def test_summary_accepts_last_representable_date(client) -> None:
    from app.config import settings

    assert client.post("/api/auth/login", json={
        "username": settings.ADMIN_USERNAME, "password": settings.ADMIN_PASSWORD,
    }).status_code == 200
    response = client.get("/api/admin/protocols/summary?date_to=9999-12-31")
    assert response.status_code == 200
    assert response.json()["total"] == 0


def test_password_reset_revokes_session_from_concurrent_login(client, monkeypatch) -> None:
    from concurrent.futures import ThreadPoolExecutor, TimeoutError
    from threading import Event

    import app.db as db_module
    import app.main as main_module
    from fastapi.testclient import TestClient

    if db_module.engine.dialect.name != "postgresql":
        pytest.skip("Requires PostgreSQL row locks")

    _login_as_admin(client)
    patient = client.post("/api/admin/patients", json={
        "username": "race_login", "password": "OldPassword1", "display_name": "Пациент",
    }).json()
    authenticated = Event()
    release = Event()
    original_create = main_module.create_auth_session

    def delayed_create(db, user):
        authenticated.set()
        assert release.wait(timeout=10)
        return original_create(db, user)

    monkeypatch.setattr(main_module, "create_auth_session", delayed_create)
    with TestClient(main_module.app) as patient_client, ThreadPoolExecutor(max_workers=2) as pool:
        login = pool.submit(patient_client.post, "/api/auth/login", json={
            "username": "race_login", "password": "OldPassword1",
        })
        try:
            assert authenticated.wait(timeout=5)
            reset = pool.submit(client.post, f"/api/admin/patients/{patient['subject_code']}/password",
                                json={"password": "NewPassword2"})
            try:
                reset.result(timeout=1)
            except TimeoutError:
                pass
        finally:
            release.set()
        assert login.result(timeout=5).status_code == 200
        assert reset.result(timeout=5).status_code == 200
        assert patient_client.get("/api/auth/me").status_code == 401


def test_alembic_0003_upgrades_legacy_demo_subject_and_downgrades(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.config import settings

    db_url = f"sqlite:///{tmp_path / 'mig.db'}"
    monkeypatch.setattr(settings, "DATABASE_URL", db_url)
    cfg = Config("/app/alembic.ini")
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "0002_add_aborted_at_table_number")
    eng = create_engine(db_url)
    with eng.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO subjects (subject_code, display_name, is_demo, is_archived) "
                "VALUES ('demo-subject', 'Демо', 1, 0)"
            )
        )

    command.upgrade(cfg, "head")
    inspector = inspect(eng)
    assert "users" in inspector.get_table_names()
    assert "auth_sessions" in inspector.get_table_names()
    subject_cols = {col["name"] for col in inspector.get_columns("subjects")}
    assert "user_id" in subject_cols

    with eng.connect() as conn:
        row = conn.execute(text("SELECT subject_code, user_id FROM subjects")).mappings().one()
        assert row["subject_code"] == "demo-subject"
        assert row["user_id"] is None

    command.downgrade(cfg, "0002_add_aborted_at_table_number")
    inspector_after = inspect(eng)
    assert "users" not in inspector_after.get_table_names()
    assert "auth_sessions" not in inspector_after.get_table_names()
    eng.dispose()


def test_sync_admin_user_updates_single_admin_and_revokes_sessions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.db as db_module
    from app.config import settings
    from app.models import AuthSession, Subject, User
    from app.security import verify_password

    test_engine = create_engine(f"sqlite:///{tmp_path / 'admin.db'}")
    db_module.Base.metadata.create_all(bind=test_engine)
    session_maker = sessionmaker(bind=test_engine, expire_on_commit=False)

    monkeypatch.setattr(settings, "ADMIN_USERNAME", "admin")
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "FirstPass1")
    monkeypatch.setattr(settings, "ADMIN_DISPLAY_NAME", "Психолог 1")

    with session_maker() as db:
        admin = db_module.sync_admin_user(db)
        assert admin.username == "admin"
        assert admin.role == "admin"
        assert verify_password("FirstPass1", admin.password_hash)
        assert db.scalar(select(Subject).where(Subject.subject_code == "demo-subject")) is None

        db.add(
            AuthSession(
                token_hash="a" * 64,
                user_id=admin.id,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            )
        )
        db.commit()

    monkeypatch.setattr(settings, "ADMIN_USERNAME", "psych_lead")
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "SecondPass2")

    with session_maker() as db:
        updated = db_module.sync_admin_user(db)
        admins = db.scalars(select(User).where(User.role == "admin")).all()
        assert len(admins) == 1
        assert updated.username == "psych_lead"
        assert verify_password("SecondPass2", updated.password_hash)
        assert db.scalars(select(AuthSession)).all() == []

    test_engine.dispose()


def test_auth_login_me_logout_and_case_normalization(client) -> None:
    from app.config import settings

    assert client.get("/api/auth/me").status_code == 401

    bad_resp = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    assert bad_resp.status_code == 401
    assert bad_resp.json()["error"]["code"] == "INVALID_CREDENTIALS"

    login_resp = client.post(
        "/api/auth/login",
        json={"username": "  ADMIN ", "password": settings.ADMIN_PASSWORD},
    )
    assert login_resp.status_code == 200
    assert login_resp.json()["user"]["role"] == "admin"
    assert login_resp.json()["subject"] is None
    set_cookie = login_resp.headers.get("set-cookie", "")
    assert "HttpOnly" in set_cookie
    assert "samesite=lax" in set_cookie.lower()

    me_resp = client.get("/api/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["user"]["username"] == "admin"

    logout_resp = client.post("/api/auth/logout")
    assert logout_resp.status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_archived_patient_cannot_login_and_expired_cookie_returns_401(client) -> None:
    import app.db as db_module
    from app.models import AuthSession, Subject, User
    from app.security import hash_password, hash_session_token

    with db_module.SessionLocal() as db:
        user = User(
            username="archived_p",
            password_hash=hash_password("Pass1234"),
            role="patient",
            display_name="Архивный",
            is_active=False,
        )
        db.add(user)
        db.flush()
        db.add(
            Subject(
                subject_code="SUBJ-arch1",
                display_name="Архивный",
                user_id=user.id,
                is_demo=False,
                is_archived=True,
            )
        )
        raw_expired = "expired-token-123"
        db.add(
            AuthSession(
                token_hash=hash_session_token(raw_expired),
                user_id=user.id,
                expires_at=datetime.now(timezone.utc) - timedelta(minutes=5),
            )
        )
        db.commit()

    arch_resp = client.post(
        "/api/auth/login",
        json={"username": "archived_p", "password": "Pass1234"},
    )
    assert arch_resp.status_code == 403
    assert arch_resp.json()["error"]["code"] == "ACCOUNT_ARCHIVED"

    client.cookies.set("schulte_session", "expired-token-123")
    expired_resp = client.get("/api/auth/me")
    assert expired_resp.status_code == 401
    assert expired_resp.json()["error"]["code"] == "UNAUTHENTICATED"
    assert "set-cookie" not in expired_resp.headers

    with db_module.SessionLocal() as db:
        remaining = db.scalars(
            select(AuthSession).where(
                AuthSession.token_hash == hash_session_token("expired-token-123")
            )
        ).all()
        assert remaining == []

    client.cookies.set("schulte_session", "forged-unknown-token")
    forged_resp = client.get("/api/auth/me")
    assert forged_resp.status_code == 401
    assert forged_resp.json()["error"]["code"] == "UNAUTHENTICATED"
    assert "set-cookie" not in forged_resp.headers


def test_old_unauthenticated_response_cannot_clear_new_login(client) -> None:
    from app.config import settings

    _login_as_admin(client)
    old_token = client.cookies.get(settings.COOKIE_NAME)
    logout = client.post("/api/auth/logout")
    assert "max-age=0" in logout.headers["set-cookie"].lower()
    _login_as_admin(client)
    new_token = client.cookies.get(settings.COOKIE_NAME)
    assert new_token != old_token
    response = client.get("/api/auth/me", headers={"Cookie": f"{settings.COOKIE_NAME}={old_token}"})
    assert response.status_code == 401
    assert client.cookies.get(settings.COOKIE_NAME) == new_token
    assert client.get("/api/auth/me").status_code == 200


def test_successful_login_rotates_only_the_cookie_used_by_this_browser(client) -> None:
    from app.config import settings
    from app.models import AuthSession
    from app.security import hash_session_token
    import app.db as db_module

    _login_as_admin(client)
    first_token = client.cookies.get(settings.COOKIE_NAME)
    second_login = client.post("/api/auth/login", json={
        "username": settings.ADMIN_USERNAME, "password": settings.ADMIN_PASSWORD,
    })
    assert second_login.status_code == 200
    assert client.cookies.get(settings.COOKIE_NAME) != first_token
    with db_module.SessionLocal() as db:
        assert db.scalar(select(AuthSession).where(
            AuthSession.token_hash == hash_session_token(first_token)
        )) is None


def test_authenticated_api_responses_are_not_cacheable(client) -> None:
    _login_as_admin(client)
    for path in ("/api/auth/me", "/api/admin/patients", "/api/admin/protocols/summary"):
        response = client.get(path)
        assert response.status_code == 200
        assert "no-store" in response.headers.get("cache-control", "")


def test_expired_sessions_are_pruned_on_startup_and_successful_login(client) -> None:
    import app.db as db_module
    from app.models import AuthSession, User

    now = datetime.now(timezone.utc)
    with db_module.SessionLocal() as db:
        admin = db.scalar(select(User).where(User.role == "admin"))
        user_id = admin.id
        db.add_all([
            AuthSession(
                user_id=user_id, token_hash="e" * 64,
                expires_at=now - timedelta(days=1),
            ),
            AuthSession(
                user_id=user_id, token_hash="a" * 64,
                expires_at=now + timedelta(days=1),
            ),
        ])
        db.commit()

    db_module.init_db(max_retries=1, retry_delay=0)
    with db_module.SessionLocal() as db:
        assert db.scalar(select(AuthSession).where(AuthSession.token_hash == "e" * 64)) is None
        assert db.scalar(select(AuthSession).where(AuthSession.token_hash == "a" * 64)) is not None
        db.add(AuthSession(
            user_id=user_id, token_hash="b" * 64,
            expires_at=now - timedelta(minutes=5),
        ))
        db.commit()

    _login_as_admin(client)
    with db_module.SessionLocal() as db:
        assert db.scalar(select(AuthSession).where(AuthSession.token_hash == "b" * 64)) is None
        assert db.scalar(select(AuthSession).where(AuthSession.token_hash == "a" * 64)) is not None


def test_concurrent_expired_session_cleanup_avoids_stale_data_error(
    client, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.auth_service as auth_service_module
    import app.db as db_module
    from app.models import AuthSession, Subject, User
    from app.security import hash_password, hash_session_token

    with db_module.SessionLocal() as db:
        user = User(
            username="race_p",
            password_hash=hash_password("Pass1234"),
            role="patient",
            display_name="Гонка",
            is_active=True,
        )
        db.add(user)
        db.flush()
        db.add(
            Subject(
                subject_code="SUBJ-race1",
                display_name="Гонка",
                user_id=user.id,
                is_demo=False,
                is_archived=False,
            )
        )
        raw_token = "concurrent-expired-token"
        token_digest = hash_session_token(raw_token)
        db.add(
            AuthSession(
                token_hash=token_digest,
                user_id=user.id,
                expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
            )
        )
        db.commit()

    original_ensure_utc = auth_service_module.ensure_utc

    def delete_in_parallel_before_cleanup(dt):
        # Simulate another concurrent request already deleting the same expired row
        with db_module.SessionLocal() as other_db:
            other_db.query(AuthSession).filter(AuthSession.token_hash == token_digest).delete()
            other_db.commit()
        return original_ensure_utc(dt)

    import warnings
    from sqlalchemy.exc import SAWarning

    monkeypatch.setattr(auth_service_module, "ensure_utc", delete_in_parallel_before_cleanup)
    client.cookies.set("schulte_session", raw_token)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", SAWarning)
        resp = client.get("/api/auth/me")
    assert [w for w in caught if issubclass(w.category, SAWarning)] == []
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "UNAUTHENTICATED"


def _login_as_admin(client) -> None:
    from app.config import settings

    resp = client.post(
        "/api/auth/login",
        json={"username": settings.ADMIN_USERNAME, "password": settings.ADMIN_PASSWORD},
    )
    assert resp.status_code == 200


def test_admin_endpoints_enforce_role_guard(client) -> None:
    assert client.get("/api/admin/patients").status_code == 401

    _login_as_admin(client)
    create_resp = client.post(
        "/api/admin/patients",
        json={"display_name": "Петров П.П.", "username": "petrov", "password": "Password1"},
    )
    assert create_resp.status_code == 201
    client.post("/api/auth/logout")

    # Log in as patient and try accessing admin routes -> 403
    assert (
        client.post("/api/auth/login", json={"username": "petrov", "password": "Password1"}).status_code
        == 200
    )
    for method, url, body in [
        ("GET", "/api/admin/patients", None),
        ("POST", "/api/admin/patients", {"display_name": "X", "username": "xxx", "password": "Password1"}),
    ]:
        resp = client.request(method, url, json=body)
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "FORBIDDEN"


def test_admin_create_list_search_and_update_patient(client) -> None:
    _login_as_admin(client)

    # Validation error for short password / invalid username
    bad_user = client.post(
        "/api/admin/patients",
        json={"display_name": "Тест", "username": "bad user!", "password": "Password1"},
    )
    assert bad_user.status_code == 422
    assert bad_user.json()["error"]["code"] == "VALIDATION_ERROR"

    bad_pass = client.post(
        "/api/admin/patients",
        json={"display_name": "Тест", "username": "valid_user", "password": "123"},
    )
    assert bad_pass.status_code == 422

    first = client.post(
        "/api/admin/patients",
        json={"display_name": "Иванов И.И.", "username": "  Ivanov.1 ", "password": "Password1"},
    )
    assert first.status_code == 201
    p1 = first.json()
    assert p1["subject_code"].startswith("SUBJ-")
    assert p1["username"] == "ivanov.1"
    assert p1["is_archived"] is False
    assert p1["saved_protocols_count"] == 0

    dup = client.post(
        "/api/admin/patients",
        json={"display_name": "Другой", "username": "IVANOV.1", "password": "Password1"},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "USERNAME_TAKEN"

    second = client.post(
        "/api/admin/patients",
        json={"display_name": "Сидорова А.А.", "username": "sidorova", "password": "Password2"},
    )
    assert second.status_code == 201
    p2 = second.json()

    # Archive p2 so active sorting places p1 before archived p2
    arch = client.post(
        f"/api/admin/patients/{p2['subject_code']}/archive",
        json={"is_archived": True},
    )
    assert arch.status_code == 200
    assert arch.json()["is_archived"] is True

    all_resp = client.get("/api/admin/patients")
    assert all_resp.status_code == 200
    assert [item["subject_code"] for item in all_resp.json()["items"]] == [
        p1["subject_code"],
        p2["subject_code"],
    ]

    active_only = client.get("/api/admin/patients", params={"include_archived": "false"})
    assert [item["subject_code"] for item in active_only.json()["items"]] == [p1["subject_code"]]

    search_resp = client.get("/api/admin/patients", params={"search": "Сидор"})
    assert [item["subject_code"] for item in search_resp.json()["items"]] == [p2["subject_code"]]

    # Update p1 display_name and username, and verify conflict against p2
    conflict_patch = client.patch(
        f"/api/admin/patients/{p1['subject_code']}",
        json={"username": "SIDOROVA"},
    )
    assert conflict_patch.status_code == 409
    assert conflict_patch.json()["error"]["code"] == "USERNAME_TAKEN"

    ok_patch = client.patch(
        f"/api/admin/patients/{p1['subject_code']}",
        json={"display_name": "Иванов И.П.", "username": "ivanov.new"},
    )
    assert ok_patch.status_code == 200
    assert ok_patch.json()["display_name"] == "Иванов И.П."
    assert ok_patch.json()["username"] == "ivanov.new"


def test_admin_password_reset_and_archive_revoke_active_sessions_and_preserve_protocols(
    client,
) -> None:
    from fastapi.testclient import TestClient
    import app.main as main_module

    _login_as_admin(client)
    created = client.post(
        "/api/admin/patients",
        json={"display_name": "Козлов К.К.", "username": "kozlov", "password": "OldPassword1"},
    ).json()
    subject_code = created["subject_code"]

    # Patient logs in via separate TestClient (separate cookie jar) and saves a protocol
    with TestClient(main_module.app) as patient_client:
        assert (
            patient_client.post(
                "/api/auth/login",
                json={"username": "kozlov", "password": "OldPassword1"},
            ).status_code
            == 200
        )
        session_code = patient_client.post("/api/sessions").json()["session_code"]
        for t in range(1, 6):
            assert (
                patient_client.post(
                    f"/api/sessions/{session_code}/tables",
                    json={"table_number": t, "duration_ms": 10000 + t * 500, "errors_count": 0},
                ).status_code
                == 200
            )
        assert (
            patient_client.post("/api/protocols", json={"session_code": session_code}).status_code
            == 200
        )

        # Admin resets password -> existing patient cookie is immediately invalidated
        reset_resp = client.post(
            f"/api/admin/patients/{subject_code}/password",
            json={"password": "NewPassword2"},
        )
        assert reset_resp.status_code == 200
        assert patient_client.get("/api/auth/me").status_code == 401
        assert (
            patient_client.post(
                "/api/auth/login",
                json={"username": "kozlov", "password": "OldPassword1"},
            ).status_code
            == 401
        )
        assert (
            patient_client.post(
                "/api/auth/login",
                json={"username": "kozlov", "password": "NewPassword2"},
            ).status_code
            == 200
        )

        # Admin archives patient -> existing patient cookie is immediately invalidated
        arch_resp = client.post(
            f"/api/admin/patients/{subject_code}/archive",
            json={"is_archived": True},
        )
        assert arch_resp.status_code == 200
        assert patient_client.get("/api/auth/me").status_code == 401
        relogin_arch = patient_client.post(
            "/api/auth/login",
            json={"username": "kozlov", "password": "NewPassword2"},
        )
        assert relogin_arch.status_code == 403
        assert relogin_arch.json()["error"]["code"] == "ACCOUNT_ARCHIVED"

        # Admin can still read archived patient's saved protocols (UC-08 / UC-09)
        admin_protos = client.get(f"/api/admin/patients/{subject_code}/protocols")
        assert admin_protos.status_code == 200
        assert admin_protos.json()["total"] == 1
        assert admin_protos.json()["items"][0]["session_code"] == session_code

        admin_detail = client.get(f"/api/admin/protocols/{session_code}")
        assert admin_detail.status_code == 200
        assert admin_detail.json()["session_code"] == session_code

        # Unarchive restores login
        unarch_resp = client.post(
            f"/api/admin/patients/{subject_code}/archive",
            json={"is_archived": False},
        )
        assert unarch_resp.status_code == 200
        assert (
            patient_client.post(
                "/api/auth/login",
                json={"username": "kozlov", "password": "NewPassword2"},
            ).status_code
            == 200
        )


def test_admin_hides_demo_subject_and_handles_legacy_null_user(client) -> None:
    import app.db as db_module
    from app.models import SavedProtocol, Subject, TestSession

    with db_module.SessionLocal() as db:
        demo = Subject(
            subject_code="demo-subject",
            display_name="Демонстрационный испытуемый",
            user_id=None,
            is_demo=True,
            is_archived=False,
        )
        legacy = Subject(
            subject_code="SUBJ-legacy",
            display_name="Архивный без логина",
            user_id=None,
            is_demo=False,
            is_archived=False,
        )
        db.add_all([demo, legacy])
        db.flush()

        for subj, scode, pcode in [
            (demo, "SCH-demo1", "PRT-demo1"),
            (legacy, "SCH-leg1", "PRT-leg1"),
        ]:
            ts = TestSession(
                session_code=scode,
                subject_id=subj.id,
                status="completed",
                mode="standard_5x5",
                conditions={"mode": "standard_5x5", "table_count": 5, "grid_size": 5},
            )
            db.add(ts)
            db.flush()
            db.add(
                SavedProtocol(
                    protocol_code=pcode,
                    session_id=ts.id,
                    session_code=scode,
                    subject_id=subj.id,
                    status="completed",
                    conditions={"mode": "standard_5x5", "table_count": 5, "grid_size": 5},
                    measurements=[{"table_number": 1, "duration_ms": 1000, "errors_count": 0}],
                    total_duration_ms=1000,
                    total_errors=0,
                    indices={"available": False, "er": None, "vr": None, "pu": None, "reason": "N/A"},
                    tested_at=datetime.now(timezone.utc),
                )
            )
        db.commit()

    _login_as_admin(client)

    list_resp = client.get("/api/admin/patients")
    assert list_resp.status_code == 200
    items = list_resp.json()["items"]
    assert len(items) == 1
    assert items[0]["subject_code"] == "SUBJ-legacy"
    assert items[0]["username"] is None
    assert items[0]["saved_protocols_count"] == 1

    # Demo subject is hidden from all admin endpoints
    assert client.get("/api/admin/patients/demo-subject/protocols").status_code == 404
    assert client.get("/api/admin/protocols/SCH-demo1").status_code == 404
    assert (
        client.post("/api/admin/patients/demo-subject/password", json={"password": "Password1"}).status_code
        == 404
    )

    # Legacy subject protocols are readable, but password/archive reject with 409 LEGACY_SUBJECT_NO_ACCOUNT
    leg_protos = client.get("/api/admin/patients/SUBJ-legacy/protocols")
    assert leg_protos.status_code == 200
    assert leg_protos.json()["total"] == 1
    assert client.get("/api/admin/protocols/SCH-leg1").status_code == 200

    pw_err = client.post(
        "/api/admin/patients/SUBJ-legacy/password",
        json={"password": "Password1"},
    )
    assert pw_err.status_code == 409
    assert pw_err.json()["error"]["code"] == "LEGACY_SUBJECT_NO_ACCOUNT"

    arch_err = client.post(
        "/api/admin/patients/SUBJ-legacy/archive",
        json={"is_archived": True},
    )
    assert arch_err.status_code == 409
    assert arch_err.json()["error"]["code"] == "LEGACY_SUBJECT_NO_ACCOUNT"


def test_alembic_0004_backfills_legacy_protocol_indices_and_downgrades(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json
    from app.config import settings

    db_url = f"sqlite:///{tmp_path / 'mig0004.db'}"
    monkeypatch.setattr(settings, "DATABASE_URL", db_url)
    cfg = Config("/app/alembic.ini")
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "0003_add_auth_and_users")
    eng = create_engine(db_url)
    measurements = json.dumps([
        {"table_number": 1, "duration_ms": 24350, "errors_count": 1},
        {"table_number": 2, "duration_ms": 22100, "errors_count": 0},
        {"table_number": 3, "duration_ms": 25800, "errors_count": 2},
        {"table_number": 4, "duration_ms": 23400, "errors_count": 0},
        {"table_number": 5, "duration_ms": 21950, "errors_count": 1},
    ])
    legacy_indices = json.dumps({
        "available": False,
        "er": None,
        "vr": None,
        "pu": None,
        "reason": "Индексы ЭР, ВР и ПУ недоступны: формулы расчёта не подтверждены в материалах проекта.",
    })
    with eng.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO subjects (subject_code, display_name, user_id, is_demo, is_archived) "
                "VALUES ('SUBJ-mig4', 'Миграция', NULL, 0, 0)"
            )
        )
        subj_id = conn.execute(text("SELECT id FROM subjects WHERE subject_code='SUBJ-mig4'")).scalar_one()
        conn.execute(
            text(
                "INSERT INTO test_sessions (session_code, subject_id, status, mode, conditions) "
                "VALUES ('SCH-mig4', :sid, 'completed', 'standard_5x5', '{}')"
            ),
            {"sid": subj_id},
        )
        sess_id = conn.execute(text("SELECT id FROM test_sessions WHERE session_code='SCH-mig4'")).scalar_one()
        conn.execute(
            text(
                "INSERT INTO saved_protocols (protocol_code, session_id, session_code, subject_id, status, conditions, measurements, total_duration_ms, total_errors, indices, tested_at) "
                "VALUES ('PRT-mig4', :sess_id, 'SCH-mig4', :sid, 'completed', '{}', :meas, 117600, 4, :idx, '2026-12-05T12:00:00')"
            ),
            {"sess_id": sess_id, "sid": subj_id, "meas": measurements, "idx": legacy_indices},
        )

    command.upgrade(cfg, "0004_backfill_protocol_indices")
    with eng.connect() as conn:
        raw_idx = conn.execute(
            text("SELECT indices FROM saved_protocols WHERE protocol_code='PRT-mig4'")
        ).scalar_one()
        parsed = json.loads(raw_idx) if isinstance(raw_idx, str) else raw_idx
        assert parsed == {"available": True, "er": 23.52, "vr": 1.04, "pu": 0.99, "reason": None}

    command.downgrade(cfg, "0003_add_auth_and_users")
    with eng.connect() as conn:
        raw_idx_down = conn.execute(
            text("SELECT indices FROM saved_protocols WHERE protocol_code='PRT-mig4'")
        ).scalar_one()
        parsed_down = json.loads(raw_idx_down) if isinstance(raw_idx_down, str) else raw_idx_down
        assert parsed_down["available"] is False
    eng.dispose()


def test_alembic_0005_allows_aborted_saved_protocols_and_downgrades(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sqlalchemy.exc import IntegrityError
    from app.config import settings

    db_url = f"sqlite:///{tmp_path / 'mig0005.db'}"
    monkeypatch.setattr(settings, "DATABASE_URL", db_url)
    cfg = Config("/app/alembic.ini")
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "0004_backfill_protocol_indices")
    eng = create_engine(db_url)
    with eng.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO subjects (subject_code, display_name, user_id, is_demo, is_archived) "
                "VALUES ('SUBJ-mig5', 'Миграция 5', NULL, 0, 0)"
            )
        )
        subj_id = conn.execute(text("SELECT id FROM subjects WHERE subject_code='SUBJ-mig5'")).scalar_one()
        for scode, status in [("SCH-m5c", "completed"), ("SCH-m5a", "aborted"), ("SCH-m5i", "in_progress")]:
            conn.execute(
                text(
                    "INSERT INTO test_sessions (session_code, subject_id, status, mode, conditions) "
                    "VALUES (:scode, :sid, :status, 'standard_5x5', '{}')"
                ),
                {"scode": scode, "sid": subj_id, "status": status},
            )
        sess_c = conn.execute(text("SELECT id FROM test_sessions WHERE session_code='SCH-m5c'")).scalar_one()
        sess_a = conn.execute(text("SELECT id FROM test_sessions WHERE session_code='SCH-m5a'")).scalar_one()
        sess_i = conn.execute(text("SELECT id FROM test_sessions WHERE session_code='SCH-m5i'")).scalar_one()
        conn.execute(
            text(
                "INSERT INTO saved_protocols (protocol_code, session_id, session_code, subject_id, status, conditions, measurements, total_duration_ms, total_errors, indices, tested_at) "
                "VALUES ('PRT-m5c', :sess_id, 'SCH-m5c', :sid, 'completed', '{}', '[]', 0, 0, '{}', '2026-12-28T00:00:00')"
            ),
            {"sess_id": sess_c, "sid": subj_id},
        )

    with pytest.raises(IntegrityError):
        with eng.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO saved_protocols (protocol_code, session_id, session_code, subject_id, status, conditions, measurements, total_duration_ms, total_errors, indices, tested_at) "
                    "VALUES ('PRT-m5a', :sess_id, 'SCH-m5a', :sid, 'aborted', '{}', '[]', 0, 0, '{}', '2026-12-28T00:00:00')"
                ),
                {"sess_id": sess_a, "sid": subj_id},
            )

    command.upgrade(cfg, "0005_allow_aborted_protocols")
    with eng.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO saved_protocols (protocol_code, session_id, session_code, subject_id, status, conditions, measurements, total_duration_ms, total_errors, indices, tested_at) "
                "VALUES ('PRT-m5a', :sess_id, 'SCH-m5a', :sid, 'aborted', '{}', '[]', 0, 0, '{}', '2026-12-28T00:00:00')"
            ),
            {"sess_id": sess_a, "sid": subj_id},
        )

    with pytest.raises(IntegrityError):
        with eng.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO saved_protocols (protocol_code, session_id, session_code, subject_id, status, conditions, measurements, total_duration_ms, total_errors, indices, tested_at) "
                    "VALUES ('PRT-m5i', :sess_id, 'SCH-m5i', :sid, 'in_progress', '{}', '[]', 0, 0, '{}', '2026-12-28T00:00:00')"
                ),
                {"sess_id": sess_i, "sid": subj_id},
            )

    command.downgrade(cfg, "0004_backfill_protocol_indices")
    with eng.connect() as conn:
        codes = conn.execute(text("SELECT protocol_code FROM saved_protocols ORDER BY protocol_code")).scalars().all()
        assert codes == ["PRT-m5c"]

    with pytest.raises(IntegrityError):
        with eng.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO saved_protocols (protocol_code, session_id, session_code, subject_id, status, conditions, measurements, total_duration_ms, total_errors, indices, tested_at) "
                    "VALUES ('PRT-m5a', :sess_id, 'SCH-m5a', :sid, 'aborted', '{}', '[]', 0, 0, '{}', '2026-12-28T00:00:00')"
                ),
                {"sess_id": sess_a, "sid": subj_id},
            )
    eng.dispose()


@pytest.mark.parametrize("stored_indices", [
    {"available": False, "er": None, "vr": None, "pu": None, "reason": "N/A"},
    {"available": True, "er": 999, "vr": None, "pu": 1.0, "reason": None},
    {"available": True, "er": "invalid", "vr": 1.0, "pu": 1.0, "reason": None},
])
def test_protocol_read_fallback_recomputes_unavailable_legacy_indices(client, stored_indices) -> None:
    import app.db as db_module
    from app.models import SavedProtocol, Subject, TestSession

    with db_module.SessionLocal() as db:
        subj = Subject(
            subject_code="SUBJ-fallback",
            display_name="Старый Протокол",
            user_id=None,
            is_demo=False,
            is_archived=False,
        )
        db.add(subj)
        db.flush()
        ts = TestSession(
            session_code="SCH-fallback",
            subject_id=subj.id,
            status="completed",
            mode="standard_5x5",
            conditions={"mode": "standard_5x5", "table_count": 5, "grid_size": 5},
        )
        db.add(ts)
        db.flush()
        db.add(
            SavedProtocol(
                protocol_code="PRT-fallback",
                session_id=ts.id,
                session_code="SCH-fallback",
                subject_id=subj.id,
                status="completed",
                conditions={"mode": "standard_5x5", "table_count": 5, "grid_size": 5},
                measurements=[
                    {"table_number": 1, "duration_ms": 24350, "errors_count": 1},
                    {"table_number": 2, "duration_ms": 22100, "errors_count": 0},
                    {"table_number": 3, "duration_ms": 25800, "errors_count": 2},
                    {"table_number": 4, "duration_ms": 23400, "errors_count": 0},
                    {"table_number": 5, "duration_ms": 21950, "errors_count": 1},
                ],
                total_duration_ms=117600,
                total_errors=4,
                indices=stored_indices,
                tested_at=datetime.now(timezone.utc),
            )
        )
        db.commit()

    _login_as_admin(client)
    resp = client.get("/api/admin/protocols/SCH-fallback")
    assert resp.status_code == 200
    assert resp.json()["indices"] == {
        "available": True,
        "er": 23.52,
        "vr": 1.04,
        "pu": 0.99,
        "reason": None,
    }
    summary = client.get("/api/admin/protocols/summary")
    assert summary.status_code == 200
    assert summary.json()["averages"]["avg_er"] == 23.52
    assert summary.json()["averages"]["avg_vr"] == 1.04


def test_admin_protocols_summary_requires_admin_and_handles_empty(client) -> None:
    import app.db as db_module
    from app.models import Subject, User
    from app.security import hash_password

    assert client.get("/api/admin/protocols/summary").status_code == 401

    with db_module.SessionLocal() as db:
        u = User(
            username="p_guard",
            password_hash=hash_password("Pass1234"),
            role="patient",
            display_name="Пациент",
            is_active=True,
        )
        db.add(u)
        db.flush()
        db.add(
            Subject(
                subject_code="SUBJ-pguard",
                display_name="Пациент",
                user_id=u.id,
                is_demo=False,
                is_archived=False,
            )
        )
        db.commit()

    assert (
        client.post("/api/auth/login", json={"username": "p_guard", "password": "Pass1234"}).status_code
        == 200
    )
    assert client.get("/api/admin/protocols/summary").status_code == 403

    client.post("/api/auth/logout")
    _login_as_admin(client)
    empty_resp = client.get("/api/admin/protocols/summary")
    assert empty_resp.status_code == 200
    assert empty_resp.json() == {
        "total": 0,
        "limit": 50,
        "offset": 0,
        "averages": {
            "protocols_count": 0,
            "avg_t1_ms": None,
            "avg_t2_ms": None,
            "avg_t3_ms": None,
            "avg_t4_ms": None,
            "avg_t5_ms": None,
            "avg_total_duration_ms": None,
            "avg_total_errors": None,
            "avg_er": None,
            "avg_vr": None,
            "avg_pu": None,
        },
        "items": [],
    }


def test_admin_protocols_summary_computes_full_averages_filters_and_excludes_demo(client) -> None:
    import app.db as db_module
    from app.models import SavedProtocol, Subject, TestSession, User
    from app.security import hash_password
    from app.services import compute_indices
    from app.schemas import TableMeasurement

    def _seed_protocol(
        db,
        subj_id: int,
        code_suffix: str,
        durations: list[int],
        errors: list[int],
        tested_at: datetime,
        legacy_unavailable: bool = False,
    ) -> None:
        measurements_dicts = [
            {"table_number": idx + 1, "duration_ms": durations[idx], "errors_count": errors[idx]}
            for idx in range(5)
        ]
        ts = TestSession(
            session_code=f"SCH-{code_suffix}",
            subject_id=subj_id,
            status="completed",
            mode="standard_5x5",
            conditions={"mode": "standard_5x5", "table_count": 5, "grid_size": 5},
        )
        db.add(ts)
        db.flush()
        idx_dict = (
            {"available": False, "er": None, "vr": None, "pu": None, "reason": "N/A"}
            if legacy_unavailable
            else compute_indices([TableMeasurement.model_validate(m) for m in measurements_dicts]).model_dump()
        )
        db.add(
            SavedProtocol(
                protocol_code=f"PRT-{code_suffix}",
                session_id=ts.id,
                session_code=f"SCH-{code_suffix}",
                subject_id=subj_id,
                status="completed",
                conditions={"mode": "standard_5x5", "table_count": 5, "grid_size": 5},
                measurements=measurements_dicts,
                total_duration_ms=sum(durations),
                total_errors=sum(errors),
                indices=idx_dict,
                tested_at=tested_at,
                saved_at=tested_at,
            )
        )

    with db_module.SessionLocal() as db:
        u1 = User(
            username="ivanov",
            password_hash=hash_password("Pass1234"),
            role="patient",
            display_name="Иванов И.И.",
            is_active=True,
        )
        u2 = User(
            username="petrov",
            password_hash=hash_password("Pass1234"),
            role="patient",
            display_name="Петров П.П.",
            is_active=False,
        )
        db.add_all([u1, u2])
        db.flush()
        active_p = Subject(
            subject_code="SUBJ-sum1",
            display_name="Иванов И.И.",
            user_id=u1.id,
            is_demo=False,
            is_archived=False,
        )
        archived_p = Subject(
            subject_code="SUBJ-sum2",
            display_name="Петров П.П.",
            user_id=u2.id,
            is_demo=False,
            is_archived=True,
        )
        demo_p = Subject(
            subject_code="demo-subject",
            display_name="Демо",
            user_id=None,
            is_demo=True,
            is_archived=False,
        )
        db.add_all([active_p, archived_p, demo_p])
        db.flush()

        _seed_protocol(
            db,
            active_p.id,
            "sumA",
            [20000, 22000, 24000, 21000, 18000],
            [1, 0, 1, 0, 0],
            datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc),
        )
        _seed_protocol(
            db,
            active_p.id,
            "sumB",
            [24350, 22100, 25800, 23400, 21950],
            [1, 0, 2, 0, 1],
            datetime(2026, 12, 5, 14, 0, tzinfo=timezone.utc),
        )
        _seed_protocol(
            db,
            archived_p.id,
            "sumC",
            [15000, 16000, 17000, 14000, 13000],
            [0, 0, 0, 0, 0],
            datetime(2026, 12, 6, 9, 0, tzinfo=timezone.utc),
            legacy_unavailable=True,
        )
        _seed_protocol(
            db,
            demo_p.id,
            "sumDemo",
            [99000, 99000, 99000, 99000, 99000],
            [9, 9, 9, 9, 9],
            datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc),
        )
        db.commit()

    _login_as_admin(client)

    # Paginated slice (limit=1, offset=1 -> sumB) must still compute averages across all 3 non-demo rows
    resp = client.get("/api/admin/protocols/summary?limit=1&offset=1")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 3
    assert len(body["items"]) == 1
    assert body["items"][0]["session_code"] == "SCH-sumB"
    assert body["items"][0]["username"] == "ivanov"
    assert body["items"][0]["status"] == "completed"
    assert body["items"][0]["status_label"] == "Завершён"
    assert body["items"][0]["tables_completed"] == 5
    assert body["items"][0]["er"] == 23.52
    assert body["averages"] == {
        "protocols_count": 3,
        "avg_t1_ms": 19783.3,
        "avg_t2_ms": 20033.3,
        "avg_t3_ms": 22266.7,
        "avg_t4_ms": 19466.7,
        "avg_t5_ms": 17650.0,
        "avg_total_duration_ms": 99200.0,
        "avg_total_errors": 2.0,
        "avg_er": 19.84,
        "avg_vr": 1.0,
        "avg_pu": 0.97,
    }
    beyond_last_page = client.get("/api/admin/protocols/summary?limit=1&offset=10").json()
    assert beyond_last_page["total"] == 3
    assert beyond_last_page["items"] == []
    assert beyond_last_page["averages"] == body["averages"]

    # Exclude archived -> only active_p's 2 rows
    no_arch = client.get("/api/admin/protocols/summary?include_archived=false")
    assert no_arch.status_code == 200
    assert no_arch.json()["total"] == 2
    assert no_arch.json()["averages"]["protocols_count"] == 2

    # Filter by patient subject_code
    by_subj = client.get("/api/admin/protocols/summary?subject_code=SUBJ-sum1")
    assert by_subj.status_code == 200
    assert by_subj.json()["total"] == 2
    assert by_subj.json()["averages"]["protocols_count"] == 2

    # Empty subject_code is normalized to None
    blank_subj = client.get("/api/admin/protocols/summary?subject_code=")
    assert blank_subj.status_code == 200
    assert blank_subj.json()["total"] == 3

    # Date range filter (2026-12-05 .. 2026-12-06 -> excludes sumA)
    by_date = client.get("/api/admin/protocols/summary?date_from=2026-12-05&date_to=2026-12-06")
    assert by_date.status_code == 200
    assert by_date.json()["total"] == 2
    assert [row["session_code"] for row in by_date.json()["items"]] == ["SCH-sumC", "SCH-sumB"]
    # Legacy row sumC also has computed fallback indices
    assert by_date.json()["items"][0]["er"] == 15.0
    assert by_date.json()["items"][0]["pu"] == 0.93

    # Reversed dates -> 422
    bad_dates = client.get("/api/admin/protocols/summary?date_from=2026-12-06&date_to=2026-12-01")
    assert bad_dates.status_code == 422

    # Unknown or demo subject_code -> 404
    assert client.get("/api/admin/protocols/summary?subject_code=SUBJ-nope").status_code == 404
    assert client.get("/api/admin/protocols/summary?subject_code=demo-subject").status_code == 404


def test_admin_protocols_summary_status_filters_and_combined_averages(client) -> None:
    import app.db as db_module
    from app.models import SavedProtocol, Subject, TestSession, User
    from app.schemas import INCOMPLETE_SERIES_INDICES_REASON, TableMeasurement
    from app.security import hash_password
    from app.services import compute_indices

    with db_module.SessionLocal() as db:
        u = User(
            username="status_p",
            password_hash=hash_password("Pass1234"),
            role="patient",
            display_name="Статусов С.С.",
            is_active=True,
        )
        db.add(u)
        db.flush()
        subj = Subject(
            subject_code="SUBJ-status",
            display_name="Статусов С.С.",
            user_id=u.id,
            is_demo=False,
            is_archived=False,
        )
        db.add(subj)
        db.flush()

        comp_meas = [
            {"table_number": 1, "duration_ms": 20000, "errors_count": 1},
            {"table_number": 2, "duration_ms": 22000, "errors_count": 0},
            {"table_number": 3, "duration_ms": 24000, "errors_count": 1},
            {"table_number": 4, "duration_ms": 21000, "errors_count": 0},
            {"table_number": 5, "duration_ms": 18000, "errors_count": 0},
        ]
        abort_partial_meas = [
            {"table_number": 1, "duration_ms": 10000, "errors_count": 1},
            {"table_number": 2, "duration_ms": 12000, "errors_count": 0},
        ]
        unavail_idx = {
            "available": False,
            "er": None,
            "vr": None,
            "pu": None,
            "reason": INCOMPLETE_SERIES_INDICES_REASON,
        }

        for code_suffix, status, meas, tested_at, idx_dict in [
            (
                "stComp",
                "completed",
                comp_meas,
                datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc),
                compute_indices([TableMeasurement.model_validate(m) for m in comp_meas]).model_dump(),
            ),
            (
                "stAbrt2",
                "aborted",
                abort_partial_meas,
                datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc),
                unavail_idx,
            ),
            (
                "stAbrt0",
                "aborted",
                [],
                datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc),
                unavail_idx,
            ),
        ]:
            ts = TestSession(
                session_code=f"SCH-{code_suffix}",
                subject_id=subj.id,
                status=status,
                mode="standard_5x5",
                conditions={"mode": "standard_5x5", "table_count": 5, "grid_size": 5},
                aborted_at_table_number=(len(meas) + 1 if status == "aborted" else None),
            )
            db.add(ts)
            db.flush()
            db.add(
                SavedProtocol(
                    protocol_code=f"PRT-{code_suffix}",
                    session_id=ts.id,
                    session_code=f"SCH-{code_suffix}",
                    subject_id=subj.id,
                    status=status,
                    conditions={"mode": "standard_5x5", "table_count": 5, "grid_size": 5},
                    measurements=meas,
                    total_duration_ms=sum(m["duration_ms"] for m in meas),
                    total_errors=sum(m["errors_count"] for m in meas),
                    indices=idx_dict,
                    tested_at=tested_at,
                    saved_at=tested_at,
                )
            )
        # In-progress session must never appear in saved_protocols or summary
        db.add(
            TestSession(
                session_code="SCH-stInProg",
                subject_id=subj.id,
                status="in_progress",
                mode="standard_5x5",
                conditions={"mode": "standard_5x5", "table_count": 5, "grid_size": 5},
            )
        )
        db.commit()

    _login_as_admin(client)

    # Default (include_completed=true, include_aborted=false) -> completed only
    default_resp = client.get("/api/admin/protocols/summary")
    assert default_resp.status_code == 200
    default_body = default_resp.json()
    assert default_body["total"] == 1
    assert [row["session_code"] for row in default_body["items"]] == ["SCH-stComp"]
    assert default_body["items"][0]["status"] == "completed"
    assert default_body["items"][0]["status_label"] == "Завершён"
    assert default_body["items"][0]["tables_completed"] == 5
    assert default_body["averages"]["protocols_count"] == 1

    # Both enabled -> completed + aborted combined, averages skip None for missing tables/indices
    both_resp = client.get(
        "/api/admin/protocols/summary?include_completed=true&include_aborted=true"
    )
    assert both_resp.status_code == 200
    both_body = both_resp.json()
    assert both_body["total"] == 3
    assert [row["session_code"] for row in both_body["items"]] == [
        "SCH-stAbrt0",
        "SCH-stAbrt2",
        "SCH-stComp",
    ]
    assert [(row["status"], row["status_label"], row["tables_completed"]) for row in both_body["items"]] == [
        ("aborted", "Прерван", 0),
        ("aborted", "Прерван", 2),
        ("completed", "Завершён", 5),
    ]
    assert both_body["averages"] == {
        "protocols_count": 3,
        "avg_t1_ms": 15000.0,
        "avg_t2_ms": 17000.0,
        "avg_t3_ms": 24000.0,
        "avg_t4_ms": 21000.0,
        "avg_t5_ms": 18000.0,
        "avg_total_duration_ms": 42333.3,
        "avg_total_errors": 1.0,
        "avg_er": 21.0,
        "avg_vr": 0.95,
        "avg_pu": 1.0,
    }

    # Aborted only
    aborted_resp = client.get(
        "/api/admin/protocols/summary?include_completed=false&include_aborted=true"
    )
    assert aborted_resp.status_code == 200
    aborted_body = aborted_resp.json()
    assert aborted_body["total"] == 2
    assert [row["session_code"] for row in aborted_body["items"]] == ["SCH-stAbrt0", "SCH-stAbrt2"]
    assert aborted_body["averages"] == {
        "protocols_count": 2,
        "avg_t1_ms": 10000.0,
        "avg_t2_ms": 12000.0,
        "avg_t3_ms": None,
        "avg_t4_ms": None,
        "avg_t5_ms": None,
        "avg_total_duration_ms": 11000.0,
        "avg_total_errors": 0.5,
        "avg_er": None,
        "avg_vr": None,
        "avg_pu": None,
    }

    # Both false -> empty immediately (but validation still runs)
    none_resp = client.get(
        "/api/admin/protocols/summary?include_completed=false&include_aborted=false"
    )
    assert none_resp.status_code == 200
    assert none_resp.json() == {
        "total": 0,
        "limit": 50,
        "offset": 0,
        "averages": {
            "protocols_count": 0,
            "avg_t1_ms": None,
            "avg_t2_ms": None,
            "avg_t3_ms": None,
            "avg_t4_ms": None,
            "avg_t5_ms": None,
            "avg_total_duration_ms": None,
            "avg_total_errors": None,
            "avg_er": None,
            "avg_vr": None,
            "avg_pu": None,
        },
        "items": [],
    }
    assert (
        client.get(
            "/api/admin/protocols/summary?include_completed=false&include_aborted=false"
            "&date_from=2026-12-10&date_to=2026-12-01"
        ).status_code
        == 422
    )
    assert (
        client.get(
            "/api/admin/protocols/summary?include_completed=false&include_aborted=false"
            "&subject_code=SUBJ-nope"
        ).status_code
        == 404
    )


def test_default_session_ttl_is_30_days_and_persists_cookie_max_age(client) -> None:
    import app.db as db_module
    from app.config import settings
    from app.models import AuthSession
    from app.services import ensure_utc

    assert settings.SESSION_TTL_HOURS == 720

    resp = client.post(
        "/api/auth/login",
        json={"username": settings.ADMIN_USERNAME, "password": settings.ADMIN_PASSWORD},
    )
    assert resp.status_code == 200
    set_cookie = resp.headers.get("set-cookie", "")
    assert "Max-Age=2592000" in set_cookie

    with db_module.SessionLocal() as db:
        session_row = db.scalars(select(AuthSession)).first()
        assert session_row is not None
        ttl = ensure_utc(session_row.expires_at) - ensure_utc(session_row.created_at)
        assert ttl == timedelta(hours=720)


def test_http_exception_uses_unified_error_envelope(client) -> None:
    not_found = client.get("/api/does-not-exist")
    assert not_found.status_code == 404
    nf_body = not_found.json()
    assert "detail" not in nf_body
    assert nf_body["error"]["code"] == "NOT_FOUND"
    assert isinstance(nf_body["error"]["message"], str) and nf_body["error"]["message"]

    method_not_allowed = client.post("/api/health")
    assert method_not_allowed.status_code == 405
    mna_body = method_not_allowed.json()
    assert "detail" not in mna_body
    assert mna_body["error"]["code"] == "METHOD_NOT_ALLOWED"
    assert isinstance(mna_body["error"]["message"], str) and mna_body["error"]["message"]
    assert "allow" in {k.lower() for k in method_not_allowed.headers}


def test_sync_admin_user_raises_runtime_error_on_patient_username_collision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.db as db_module
    from app.config import settings
    from app.models import User
    from app.security import hash_password

    test_engine = create_engine(f"sqlite:///{tmp_path / 'collision.db'}")
    db_module.Base.metadata.create_all(bind=test_engine)
    session_maker = sessionmaker(bind=test_engine, expire_on_commit=False)

    with session_maker() as db:
        db.add(
            User(
                username="taken_patient",
                password_hash=hash_password("Pass1234"),
                role="patient",
                display_name="Пациент",
                is_active=True,
            )
        )
        db.commit()

    monkeypatch.setattr(settings, "ADMIN_USERNAME", "taken_patient")
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "AdminPass1")
    with session_maker() as db:
        with pytest.raises(RuntimeError, match="taken_patient"):
            db_module.sync_admin_user(db)

    # Create admin with a free username, then attempt to collide on rename
    monkeypatch.setattr(settings, "ADMIN_USERNAME", "real_admin")
    with session_maker() as db:
        db_module.sync_admin_user(db)

    monkeypatch.setattr(settings, "ADMIN_USERNAME", "taken_patient")
    with session_maker() as db:
        with pytest.raises(RuntimeError, match="taken_patient"):
            db_module.sync_admin_user(db)

    test_engine.dispose()


def test_init_db_rejects_invalid_max_retries() -> None:
    import app.db as db_module

    with pytest.raises(ValueError, match="max_retries must be >= 1"):
        db_module.init_db(max_retries=0)


def test_authenticate_user_inactive_without_patient_subject_and_dummy_verify(
    client, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.auth_service as auth_service_module
    import app.db as db_module
    from app.errors import AppError
    from app.models import Subject, User
    from app.security import hash_password

    with db_module.SessionLocal() as db:
        inactive_orphan = User(
            username="orphan_inactive",
            password_hash=hash_password("Pass1234"),
            role="patient",
            display_name="Без карточки",
            is_active=False,
        )
        inactive_demo_user = User(
            username="demo_inactive",
            password_hash=hash_password("Pass1234"),
            role="patient",
            display_name="Демо",
            is_active=False,
        )
        db.add_all([inactive_orphan, inactive_demo_user])
        db.flush()
        db.add(
            Subject(
                subject_code="SUBJ-demo-inact",
                display_name="Демо",
                user_id=inactive_demo_user.id,
                is_demo=True,
                is_archived=False,
            )
        )
        db.commit()

    with db_module.SessionLocal() as db:
        with pytest.raises(AppError) as orphan_exc:
            auth_service_module.authenticate_user(db, "orphan_inactive", "Pass1234")
        assert orphan_exc.value.status_code == 403
        assert orphan_exc.value.code == "ACCOUNT_DISABLED"
        assert "архивир" not in orphan_exc.value.message.lower()

        with pytest.raises(AppError) as demo_exc:
            auth_service_module.authenticate_user(db, "demo_inactive", "Pass1234")
        assert demo_exc.value.status_code == 403
        assert demo_exc.value.code == "ACCOUNT_DISABLED"
        assert "архивир" not in demo_exc.value.message.lower()

    verify_calls = 0
    original_verify = auth_service_module.verify_password

    def counting_verify(password: str, password_hash: str) -> bool:
        nonlocal verify_calls
        verify_calls += 1
        return original_verify(password, password_hash)

    monkeypatch.setattr(auth_service_module, "verify_password", counting_verify)
    with db_module.SessionLocal() as db:
        with pytest.raises(AppError) as missing_exc:
            auth_service_module.authenticate_user(db, "no_such_user", "Pass1234")
        assert missing_exc.value.status_code == 401
        assert missing_exc.value.code == "INVALID_CREDENTIALS"
    assert verify_calls == 1

