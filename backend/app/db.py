from __future__ import annotations

import logging
import time
from collections.abc import Generator
from typing import Any

from sqlalchemy import create_engine, event, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings

logger = logging.getLogger(__name__)

DEMO_SUBJECT_CODE = "demo-subject"
DEMO_SUBJECT_NAME = "Демонстрационный испытуемый"


class Base(DeclarativeBase):
    """Base declarative class for SQLAlchemy ORM models."""


def _build_engine_kwargs(database_url: str) -> dict[str, Any]:
    kwargs: dict[str, Any] = {"pool_pre_ping": True}
    if database_url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if database_url.endswith(":memory:") or ":memory:" in database_url:
            kwargs["poolclass"] = StaticPool
    return kwargs


engine = create_engine(settings.DATABASE_URL, **_build_engine_kwargs(settings.DATABASE_URL))

if settings.DATABASE_URL.startswith("sqlite"):

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection: Any, _connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """Yield a database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def seed_demo_subject(db: Session) -> None:
    """Ensure the default demo subject exists idempotently."""
    from app.models import Subject

    existing = db.scalar(select(Subject).where(Subject.subject_code == DEMO_SUBJECT_CODE))
    if existing is not None:
        return

    demo_subject = Subject(
        subject_code=DEMO_SUBJECT_CODE,
        display_name=DEMO_SUBJECT_NAME,
        is_demo=True,
        is_archived=False,
    )
    db.add(demo_subject)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()


def init_db(
    max_retries: int | None = None,
    retry_delay: float | None = None,
) -> None:
    """Wait for database readiness, create tables, and seed demo subject."""
    import app.models  # noqa: F401

    retries = settings.DB_INIT_MAX_RETRIES if max_retries is None else max_retries
    delay = settings.DB_INIT_RETRY_DELAY_SECONDS if retry_delay is None else retry_delay

    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            if engine.dialect.name == "sqlite":
                Base.metadata.create_all(bind=engine)
            with SessionLocal() as db:
                seed_demo_subject(db)
            return
        except OperationalError as exc:
            last_error = exc
            logger.warning(
                "Database is not ready yet (attempt %s/%s): %s",
                attempt,
                retries,
                exc,
            )
            if attempt < retries:
                time.sleep(delay)

    if last_error is not None:
        raise last_error
