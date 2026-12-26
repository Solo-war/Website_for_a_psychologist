from __future__ import annotations

import hmac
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
    hash_password,
    hash_session_token,
    normalize_username,
    verify_password,
)
from app.services import ensure_utc, utcnow

_DUMMY_PASSWORD_HASH = hash_password("dummy-password-for-timing-mitigation")


def authenticate_user(db: Session, username: str, password: str) -> User:
    """Проверяет учётные данные для входа и активность аккаунта, возвращая объект User."""
    normalized = normalize_username(username)
    if not normalized:
        verify_password(password, _DUMMY_PASSWORD_HASH)
        raise AppError(401, "INVALID_CREDENTIALS", "Неверный логин или пароль.")

    stmt = (
        select(User)
        .options(joinedload(User.subject))
        .where(User.username == normalized)
    )
    user = db.execute(stmt).scalar_one_or_none()
    if user is None:
        verify_password(password, _DUMMY_PASSWORD_HASH)
        raise AppError(401, "INVALID_CREDENTIALS", "Неверный логин или пароль.")

    verified_hash = user.password_hash
    if not verify_password(password, verified_hash):
        raise AppError(401, "INVALID_CREDENTIALS", "Неверный логин или пароль.")

    # Берём блокировку строки только после ресурсоёмкой проверки scrypt, чтобы вход
    # по-прежнему сериализовался с параллельным сбросом пароля или архивацией в PostgreSQL.
    locked_stmt = (
        select(User)
        .options(joinedload(User.subject))
        .where(User.id == user.id)
        .with_for_update(of=User)
        .execution_options(populate_existing=True)
    )
    locked_user = db.execute(locked_stmt).scalar_one_or_none()
    if locked_user is None or not hmac.compare_digest(locked_user.password_hash, verified_hash):
        raise AppError(401, "INVALID_CREDENTIALS", "Неверный логин или пароль.")

    if not locked_user.is_active:
        if (
            locked_user.role == "patient"
            and locked_user.subject is not None
            and not locked_user.subject.is_demo
        ):
            raise AppError(
                403,
                "ACCOUNT_ARCHIVED",
                "Учётная запись архивирована. Обратитесь к психологу.",
            )
        raise AppError(
            403,
            "ACCOUNT_DISABLED",
            "Учётная запись отключена. Обратитесь к администратору.",
        )

    if locked_user.role == "patient":
        if locked_user.subject is None or locked_user.subject.is_demo:
            raise AppError(
                403,
                "ACCOUNT_DISABLED",
                "Учётная запись недоступна. Обратитесь к администратору.",
            )
        if locked_user.subject.is_archived:
            raise AppError(
                403,
                "ACCOUNT_ARCHIVED",
                "Учётная запись архивирована. Обратитесь к психологу.",
            )

    return locked_user


def create_auth_session(db: Session, user: User) -> tuple[str, AuthSession]:
    """Создаёт новую серверную сессию аутентификации и возвращает кортеж (raw_token, AuthSession)."""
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
    """Удаляет все активные сессии аутентификации пользователя в рамках текущей транзакции."""
    db.execute(delete(AuthSession).where(AuthSession.user_id == user_id))


def revoke_session_by_token(db: Session, raw_token: str | None) -> None:
    """Удаляет одну сессию аутентификации по токену в рамках текущей транзакции."""
    if not raw_token:
        return
    token_digest = hash_session_token(raw_token)
    db.execute(delete(AuthSession).where(AuthSession.token_hash == token_digest))


def build_auth_me_response(user: User) -> AuthMeResponse:
    """Сериализует User и необязательный связанный Subject в AuthMeResponse."""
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
    """Идемпотентно удаляет одну запись AuthSession без риска ошибок ORM при проверке rowcount."""
    db.execute(delete(AuthSession).where(AuthSession.id == auth_session_id))
    db.commit()


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Определяет текущего авторизованного активного пользователя по cookie сессии."""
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
    """Проверяет, что авторизованный пользователь имеет роль 'patient' и активный профиль испытуемого."""
    if current_user.role != "patient" or current_user.subject is None:
        raise AppError(
            403,
            "FORBIDDEN",
            "Действие доступно только авторизованному пациенту.",
        )
    return current_user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Проверяет, что авторизованный пользователь имеет роль 'admin'."""
    if current_user.role != "admin":
        raise AppError(
            403,
            "FORBIDDEN",
            "Действие доступно только администратору.",
        )
    return current_user
