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

    token_a = generate_session_token()
    token_b = generate_session_token()
    assert token_a != token_b
    assert len(hash_session_token(token_a)) == 64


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
