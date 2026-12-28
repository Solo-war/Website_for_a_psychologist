from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

JSONBType = JSON().with_variant(JSONB(), "postgresql")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    """Модель БД (SQLAlchemy): учётная запись пользователя (`users`).

    Отвечает за хранение логина, хеша пароля, роли (`admin` или `patient`),
    отображаемого имени и признака активности аккаунта.
    """

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('admin', 'patient')", name="ck_users_role"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )

    auth_sessions: Mapped[list[AuthSession]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    subject: Mapped[Subject | None] = relationship(back_populates="user", uselist=False)


class AuthSession(Base):
    """Модель БД (SQLAlchemy): серверная сессия аутентификации (`auth_sessions`).

    Отвечает за хранение хеша cookie-токена, привязки к пользователю и времени
    истечения сессии.
    """

    __tablename__ = "auth_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    user: Mapped[User] = relationship(back_populates="auth_sessions")


class Subject(Base):
    """Модель БД (SQLAlchemy): профиль испытуемого (`subjects`).

    Отвечает за хранение кода и имени испытуемого, связи с учётной записью
    пользователя, признаков демо- и архивного профиля, а также связей с сессиями
    и сохранёнными протоколами.
    """

    __tablename__ = "subjects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subject_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), unique=True, nullable=True
    )
    is_demo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    is_archived: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )

    user: Mapped[User | None] = relationship(back_populates="subject")
    sessions: Mapped[list[TestSession]] = relationship(back_populates="subject")
    saved_protocols: Mapped[list[SavedProtocol]] = relationship(back_populates="subject")


class TestSession(Base):
    """Модель БД (SQLAlchemy): сессия тестирования Шульте (`test_sessions`).

    Отвечает за хранение кода сессии, статуса (`in_progress`, `completed`, `aborted`),
    режима, зафиксированных условий проведения, временных меток и связи с замерами
    по таблицам и итоговым протоколом.
    """

    __tablename__ = "test_sessions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('in_progress', 'completed', 'aborted')",
            name="ck_test_sessions_status",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    subject_id: Mapped[int] = mapped_column(Integer, ForeignKey("subjects.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    mode: Mapped[str] = mapped_column(
        String(32), nullable=False, default="standard_5x5", server_default=text("'standard_5x5'")
    )
    conditions: Mapped[dict[str, Any]] = mapped_column(JSONBType, nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    aborted_at_table_number: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)

    subject: Mapped[Subject] = relationship(back_populates="sessions")
    measurements: Mapped[list[SessionTableMeasurement]] = relationship(
        back_populates="session",
        order_by="SessionTableMeasurement.table_number",
        cascade="all, delete-orphan",
    )
    saved_protocol: Mapped[SavedProtocol | None] = relationship(
        back_populates="session", uselist=False
    )


class SessionTableMeasurement(Base):
    """Модель БД (SQLAlchemy): замер по одной таблице Шульте (`session_table_measurements`).

    Отвечает за хранение номера таблицы (1–5), времени прохождения в миллисекундах,
    количества ошибок и времени завершения таблицы в рамках сессии.
    """

    __tablename__ = "session_table_measurements"
    __table_args__ = (
        CheckConstraint("table_number BETWEEN 1 AND 5", name="ck_measurements_table_number"),
        CheckConstraint("duration_ms >= 0", name="ck_measurements_duration_ms"),
        CheckConstraint("errors_count >= 0", name="ck_measurements_errors_count"),
        UniqueConstraint("session_id", "table_number", name="uq_session_table_number"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("test_sessions.id", ondelete="CASCADE"), nullable=False
    )
    table_number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    errors_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )

    session: Mapped[TestSession] = relationship(back_populates="measurements")


class SavedProtocol(Base):
    """Модель БД (SQLAlchemy): сохранённый протокол завершённого или прерванного теста (`saved_protocols`).

    Отвечает за хранение снимка условий, замеров по таблицам, суммарных показателей
    времени и ошибок, рассчитанных индексов (ЭР, ВР, ПУ) и дат прохождения и сохранения.
    """

    __tablename__ = "saved_protocols"
    __table_args__ = (
        CheckConstraint(
            "status IN ('completed', 'aborted')",
            name="ck_saved_protocols_status",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    protocol_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    session_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("test_sessions.id"), unique=True, nullable=False
    )
    session_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    subject_id: Mapped[int] = mapped_column(Integer, ForeignKey("subjects.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    conditions: Mapped[dict[str, Any]] = mapped_column(JSONBType, nullable=False)
    measurements: Mapped[list[dict[str, Any]]] = mapped_column(JSONBType, nullable=False)
    total_duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    total_errors: Mapped[int] = mapped_column(Integer, nullable=False)
    indices: Mapped[dict[str, Any]] = mapped_column(JSONBType, nullable=False)
    tested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    saved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )

    session: Mapped[TestSession] = relationship(back_populates="saved_protocol")
    subject: Mapped[Subject] = relationship(back_populates="saved_protocols")
