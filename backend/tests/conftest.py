from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import app.db as db_module
import app.main as main_module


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
