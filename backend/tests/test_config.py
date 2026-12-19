from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from pydantic import ValidationError
from sqlalchemy.engine import URL, make_url

from app.config import Settings, settings


def test_database_credentials_are_encoded_and_explicit_url_takes_precedence(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("POSTGRES_USER", "patient@db")
    monkeypatch.setenv("POSTGRES_PASSWORD", "p@ss:/%#?")
    monkeypatch.setenv("POSTGRES_DB", "test/db")
    actual = make_url(Settings(_env_file=None).DATABASE_URL)
    assert actual.username == "patient@db"
    assert actual.password == "p@ss:/%#?"
    assert actual.database == "test/db"
    assert actual.host == "db"
    assert Settings(DATABASE_URL="sqlite:///:memory:", _env_file=None).DATABASE_URL == "sqlite:///:memory:"


def test_cors_origins_accept_csv_environment(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173, https://example.test")
    assert Settings(_env_file=None).CORS_ORIGINS == [
        "http://localhost:5173", "https://example.test",
    ]


@pytest.mark.parametrize("overrides", [
    {"SESSION_TTL_HOURS": 0},
    {"DB_INIT_MAX_RETRIES": 0},
    {"DB_INIT_RETRY_DELAY_SECONDS": -1},
    {"ADMIN_USERNAME": "a" * 65},
    {"ADMIN_PASSWORD": "a" * 257},
    {"ADMIN_DISPLAY_NAME": "a" * 256},
])
def test_settings_reject_values_that_prevent_valid_startup(overrides):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **overrides)


def test_alembic_handles_percent_in_database_url(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "test%db.sqlite"
    monkeypatch.setattr(settings, "DATABASE_URL", URL.create("sqlite", database=str(db_path)).render_as_string())
    cfg = Config("/app/alembic.ini")
    command.upgrade(cfg, "head")
    assert db_path.exists()
