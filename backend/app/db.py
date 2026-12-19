from __future__ import annotations

import logging
import time
from collections.abc import Generator
from typing import Any

from sqlalchemy import create_engine, delete, event, func, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.security import hash_password, normalize_username, verify_password

logger = logging.getLogger(__name__)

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


def sync_admin_user(db: Session):
    """Ensure the single admin account exists and matches configured env credentials."""
    from app.models import AuthSession, User

    target_username = normalize_username(settings.ADMIN_USERNAME)
    target_display_name = settings.ADMIN_DISPLAY_NAME.strip() or "Психолог (Администратор)"

    admin = db.scalar(select(User).where(User.role == "admin"))
    if admin is None:
        admin = User(
            username=target_username,
            password_hash=hash_password(settings.ADMIN_PASSWORD),
            role="admin",
            display_name=target_display_name,
            is_active=True,
        )
        db.add(admin)
        try:
            db.commit()
            db.refresh(admin)
            return admin
        except IntegrityError:
            db.rollback()
            admin = db.scalar(select(User).where(User.role == "admin"))
            if admin is None:
                raise

    credentials_changed = False
    if admin.username != target_username:
        admin.username = target_username
        credentials_changed = True
    if not verify_password(settings.ADMIN_PASSWORD, admin.password_hash):
        admin.password_hash = hash_password(settings.ADMIN_PASSWORD)
        credentials_changed = True
    if admin.display_name != target_display_name:
        admin.display_name = target_display_name
    if not admin.is_active:
        admin.is_active = True

    if credentials_changed:
        db.flush()
        db.execute(delete(AuthSession).where(AuthSession.user_id == admin.id))

    db.commit()
    db.refresh(admin)
    return admin


def init_db(
    max_retries: int | None = None,
    retry_delay: float | None = None,
) -> None:
    """Wait for database readiness, create tables in SQLite tests, and sync single admin."""
    from app.models import AuthSession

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
                sync_admin_user(db)
                db.execute(delete(AuthSession).where(AuthSession.expires_at <= func.now()))
                db.commit()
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
