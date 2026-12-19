from __future__ import annotations

from datetime import timedelta

from fastapi import Depends, Request
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.db import get_db
from app.errors import AppError
from app.models import AuthSession, User
from app.schemas import AuthMeResponse, AuthUserResponse, SubjectResponse
from app.security import (
    generate_session_token,
    hash_session_token,
    normalize_username,
    verify_password,
)
from app.services import ensure_utc, utcnow


def authenticate_user(db: Session, username: str, password: str) -> User:
    """Validate login credentials and active status, returning the User."""
    normalized = normalize_username(username)
    if not normalized:
        raise AppError(401, "INVALID_CREDENTIALS", "Неверный логин или пароль.")

    stmt = (
        select(User)
        .options(joinedload(User.subject))
        .where(User.username == normalized)
        .with_for_update(of=User)
    )
    user = db.execute(stmt).scalar_one_or_none()
    if user is None or not verify_password(password, user.password_hash):
        raise AppError(401, "INVALID_CREDENTIALS", "Неверный логин или пароль.")

    if not user.is_active:
        raise AppError(
            403,
            "ACCOUNT_ARCHIVED",
            "Учётная запись архивирована. Обратитесь к психологу.",
        )

    if user.role == "patient":
        if user.subject is None or user.subject.is_archived or user.subject.is_demo:
            raise AppError(
                403,
                "ACCOUNT_ARCHIVED",
                "Учётная запись архивирована. Обратитесь к психологу.",
            )

    return user


def create_auth_session(db: Session, user: User) -> tuple[str, AuthSession]:
    """Create a new server-side auth session and return (raw_token, AuthSession)."""
    raw_token = generate_session_token()
    now = utcnow()
    db.execute(delete(AuthSession).where(
        AuthSession.user_id == user.id,
        AuthSession.expires_at <= now,
    ))
    auth_session = AuthSession(
        token_hash=hash_session_token(raw_token),
        user_id=user.id,
        created_at=now,
        expires_at=now + timedelta(hours=settings.SESSION_TTL_HOURS),
    )
    db.add(auth_session)
    db.commit()
    db.refresh(auth_session)
    return raw_token, auth_session


def revoke_user_sessions(db: Session, user_id: int) -> None:
    """Delete all active authentication sessions for a user inside current transaction."""
    db.execute(delete(AuthSession).where(AuthSession.user_id == user_id))


def revoke_session_by_token(db: Session, raw_token: str | None) -> None:
    """Delete a single authentication session inside the current transaction."""
    if not raw_token:
        return
    token_digest = hash_session_token(raw_token)
    db.execute(delete(AuthSession).where(AuthSession.token_hash == token_digest))


def build_auth_me_response(user: User) -> AuthMeResponse:
    """Serialize User and optional linked Subject into AuthMeResponse."""
    subject_payload = (
        SubjectResponse.model_validate(user.subject)
        if user.role == "patient" and user.subject is not None
        else None
    )
    return AuthMeResponse(
        user=AuthUserResponse.model_validate(user),
        subject=subject_payload,
    )


def _delete_auth_session_by_id(db: Session, auth_session_id: int) -> None:
    """Idempotently delete a single AuthSession row without ORM rowcount hazard."""
    db.execute(delete(AuthSession).where(AuthSession.id == auth_session_id))
    db.commit()


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Resolve the current authenticated active user from the session cookie."""
    raw_token = request.cookies.get(settings.COOKIE_NAME)
    if not raw_token:
        raise AppError(401, "UNAUTHENTICATED", "Требуется вход в систему.")

    token_digest = hash_session_token(raw_token)
    stmt = (
        select(AuthSession)
        .options(joinedload(AuthSession.user).joinedload(User.subject))
        .where(AuthSession.token_hash == token_digest)
    )
    auth_session = db.execute(stmt).scalar_one_or_none()
    if auth_session is None:
        raise AppError(401, "UNAUTHENTICATED", "Требуется вход в систему.")

    expires_at = ensure_utc(auth_session.expires_at)
    if expires_at is None or expires_at <= utcnow():
        _delete_auth_session_by_id(db, auth_session.id)
        raise AppError(401, "UNAUTHENTICATED", "Сессия истекла. Войдите снова.")

    user = auth_session.user
    if user is None or not user.is_active:
        _delete_auth_session_by_id(db, auth_session.id)
        raise AppError(401, "UNAUTHENTICATED", "Требуется вход в систему.")

    if user.role == "patient" and (
        user.subject is None or user.subject.is_archived or user.subject.is_demo
    ):
        _delete_auth_session_by_id(db, auth_session.id)
        raise AppError(401, "UNAUTHENTICATED", "Требуется вход в систему.")

    return user


def require_patient(current_user: User = Depends(get_current_user)) -> User:
    """Ensure the authenticated user has role 'patient' with an active subject."""
    if current_user.role != "patient" or current_user.subject is None:
        raise AppError(
            403,
            "FORBIDDEN",
            "Действие доступно только авторизованному пациенту.",
        )
    return current_user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Ensure the authenticated user has role 'admin'."""
    if current_user.role != "admin":
        raise AppError(
            403,
            "FORBIDDEN",
            "Действие доступно только администратору.",
        )
    return current_user
