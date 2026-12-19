from __future__ import annotations

import os
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker

import app.db as db_module
import app.main as main_module


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Create a TestClient backed by an isolated database per test."""
    test_db_url = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tmp_path / 'test.db'}"

    engine_kwargs = db_module._build_engine_kwargs(test_db_url)
    test_schema = f"test_{uuid4().hex}" if test_db_url.startswith("postgresql") else None
    if test_schema:
        engine_kwargs["connect_args"] = {"options": f"-csearch_path={test_schema}"}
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

    schema_created = False
    try:
        if test_schema:
            with test_engine.begin() as conn:
                conn.execute(text(f'CREATE SCHEMA "{test_schema}"'))
            schema_created = True
            db_module.Base.metadata.create_all(bind=test_engine)

        with TestClient(main_module.app) as test_client:
            yield test_client
    finally:
        try:
            if schema_created:
                with test_engine.begin() as conn:
                    conn.execute(text(f'DROP SCHEMA "{test_schema}" CASCADE'))
        finally:
            test_engine.dispose()
