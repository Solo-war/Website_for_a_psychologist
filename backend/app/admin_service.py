from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.auth_service import revoke_user_sessions
from app.errors import AppError
from app.models import SavedProtocol, Subject, User
from app.schemas import (
    STATUS_LABELS,
    AdminPatientCreateRequest,
    AdminPatientItem,
    AdminPatientUpdateRequest,
    AdminProtocolAverages,
    AdminProtocolSummaryItem,
    AdminProtocolSummaryResponse,
    TableMeasurement,
)
from app.security import hash_password
from app.services import compute_indices, ensure_utc, query_subject_protocols, utcnow


def _load_non_demo_subject(db: Session, subject_code: str) -> Subject:
    stmt = (
        select(Subject)
        .options(joinedload(Subject.user))
        .where(
            Subject.subject_code == subject_code,
            Subject.is_demo.is_(False),
        )
    )
    subject = db.execute(stmt).scalar_one_or_none()
    if subject is None:
        raise AppError(
            404,
            "SUBJECT_NOT_FOUND",
            f"Пациент с кодом '{subject_code}' не найден.",
        )
    return subject


def _count_saved_protocols(db: Session, subject_id: int) -> int:
    count = db.scalar(
        select(func.count(SavedProtocol.id)).where(SavedProtocol.subject_id == subject_id)
    )
    return int(count or 0)


def _to_admin_patient_item(subject: Subject, saved_protocols_count: int) -> AdminPatientItem:
    return AdminPatientItem(
        id=subject.id,
        subject_code=subject.subject_code,
        display_name=subject.display_name,
        username=subject.user.username if subject.user is not None else None,
        is_archived=subject.is_archived,
        created_at=ensure_utc(subject.created_at) or utcnow(),
        saved_protocols_count=saved_protocols_count,
    )


def list_patients(
    db: Session,
    *,
    include_archived: bool = True,
    search: str | None = None,
) -> list[AdminPatientItem]:
    """Возвращает список не-демо пациентов: сначала активные, затем по убыванию даты создания."""
    counts_subq = (
        select(
            SavedProtocol.subject_id.label("subject_id"),
            func.count(SavedProtocol.id).label("protocols_count"),
        )
        .group_by(SavedProtocol.subject_id)
        .subquery()
    )

    stmt = (
        select(
            Subject,
            User.username,
            func.coalesce(counts_subq.c.protocols_count, 0).label("saved_protocols_count"),
        )
        .outerjoin(User, Subject.user_id == User.id)
        .outerjoin(counts_subq, Subject.id == counts_subq.c.subject_id)
        .where(Subject.is_demo.is_(False))
    )

    if not include_archived:
        stmt = stmt.where(Subject.is_archived.is_(False))

    stmt = stmt.order_by(
        Subject.is_archived.asc(),
        Subject.created_at.desc(),
        Subject.id.desc(),
    )

    needle = search.strip().casefold() if search is not None else ""
    rows = db.execute(stmt).all()
    items: list[AdminPatientItem] = []
    for subject, username, saved_protocols_count in rows:
        if needle:
            haystack = (
                subject.display_name.casefold(),
                (username or "").casefold(),
                subject.subject_code.casefold(),
            )
            if not any(needle in field for field in haystack):
                continue
        items.append(
            AdminPatientItem(
                id=subject.id,
                subject_code=subject.subject_code,
                display_name=subject.display_name,
                username=username,
                is_archived=subject.is_archived,
                created_at=ensure_utc(subject.created_at) or utcnow(),
                saved_protocols_count=int(saved_protocols_count or 0),
            )
        )
    return items


def create_patient(db: Session, payload: AdminPatientCreateRequest) -> AdminPatientItem:
    """Создаёт учётную запись пациента (User) и связанный профиль Subject в одной транзакции."""
    existing_user = db.scalar(select(User).where(User.username == payload.username))
    if existing_user is not None:
        raise AppError(
            409,
            "USERNAME_TAKEN",
            f"Логин '{payload.username}' уже занят.",
        )

    user = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        role="patient",
        display_name=payload.display_name,
        is_active=True,
    )
    db.add(user)

    subject = Subject(
        subject_code=f"SUBJ-{uuid4().hex[:10]}",
        display_name=payload.display_name,
        user=user,
        is_demo=False,
        is_archived=False,
    )
    db.add(subject)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            409,
            "USERNAME_TAKEN",
            f"Логин '{payload.username}' уже занят.",
        ) from exc

    loaded = _load_non_demo_subject(db, subject.subject_code)
    return _to_admin_patient_item(loaded, 0)


def update_patient(
    db: Session,
    subject_code: str,
    payload: AdminPatientUpdateRequest,
) -> AdminPatientItem:
    """Обновляет display_name и/или username пациента."""
    subject = _load_non_demo_subject(db, subject_code)

    if payload.username is not None:
        if subject.user is None:
            raise AppError(
                409,
                "LEGACY_SUBJECT_NO_ACCOUNT",
                "У исторической записи испытуемого отсутствует учётная запись для входа.",
            )
        conflict = db.scalar(
            select(User).where(
                User.username == payload.username,
                User.id != subject.user.id,
            )
        )
        if conflict is not None:
            raise AppError(
                409,
                "USERNAME_TAKEN",
                f"Логин '{payload.username}' уже занят.",
            )
        subject.user.username = payload.username

    if payload.display_name is not None:
        subject.display_name = payload.display_name
        if subject.user is not None:
            subject.user.display_name = payload.display_name

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            409,
            "USERNAME_TAKEN",
            "Указанный логин уже занят.",
        ) from exc

    loaded = _load_non_demo_subject(db, subject_code)
    return _to_admin_patient_item(loaded, _count_saved_protocols(db, loaded.id))


def reset_patient_password(db: Session, subject_code: str, new_password: str) -> None:
    """Сбрасывает пароль пациента и немедленно отзывает все активные сессии аутентификации."""
    subject = _load_non_demo_subject(db, subject_code)
    if subject.user is None:
        raise AppError(
            409,
            "LEGACY_SUBJECT_NO_ACCOUNT",
            "У исторической записи испытуемого отсутствует учётная запись для смены пароля.",
        )

    subject.user.password_hash = hash_password(new_password)
    # Блокируем обновлённого пользователя перед отзывом сессий, включая параллельные входы.
    db.flush()
    revoke_user_sessions(db, subject.user.id)
    db.commit()


def set_patient_archived(
    db: Session,
    subject_code: str,
    is_archived: bool,
) -> AdminPatientItem:
    """Архивирует или восстанавливает учётную запись пациента; при архивации отзывает сессии."""
    subject = _load_non_demo_subject(db, subject_code)
    if subject.user is None:
        raise AppError(
            409,
            "LEGACY_SUBJECT_NO_ACCOUNT",
            "У исторической записи испытуемого отсутствует учётная запись для архивации.",
        )

    subject.is_archived = is_archived
    subject.user.is_active = not is_archived
    if is_archived:
        db.flush()
        revoke_user_sessions(db, subject.user.id)

    db.commit()
    loaded = _load_non_demo_subject(db, subject_code)
    return _to_admin_patient_item(loaded, _count_saved_protocols(db, loaded.id))


def list_patient_protocols(
    db: Session,
    subject_code: str,
    *,
    limit: int = 50,
    offset: int = 0,
) -> tuple[Subject, list[SavedProtocol], int]:
    """Возвращает сохранённые протоколы любого не-демо пациента (активного или архивного) для психолога."""
    subject = _load_non_demo_subject(db, subject_code)
    protocols, total = query_subject_protocols(db, subject.id, limit=limit, offset=offset)
    return subject, protocols, total


def get_admin_protocol(db: Session, session_code: str) -> SavedProtocol:
    """Возвращает сохранённый протокол любого не-демо пациента для просмотра психологом."""
    stmt = (
        select(SavedProtocol)
        .options(joinedload(SavedProtocol.subject))
        .where(SavedProtocol.session_code == session_code)
    )
    protocol = db.execute(stmt).scalar_one_or_none()
    if protocol is None or protocol.subject is None or protocol.subject.is_demo:
        raise AppError(
            404,
            "PROTOCOL_NOT_FOUND",
            f"Сохранённый протокол для сеанса '{session_code}' не найден.",
        )
    return protocol


def _mean_or_none(values: list[float | int], decimals: int) -> float | None:
    if not values:
        return None
    return round(sum(values) / len(values), decimals)


def get_admin_protocols_summary(
    db: Session,
    *,
    subject_code: str | None = None,
    include_archived: bool = True,
    include_completed: bool = True,
    include_aborted: bool = False,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 50,
    offset: int = 0,
) -> AdminProtocolSummaryResponse:
    """Возвращает сводный список сохранённых протоколов по всем пациентам с расчётом средних значений на сервере по всей выборке."""
    if date_from is not None and date_to is not None and date_from > date_to:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            "Дата начала периода не может быть позже даты окончания.",
        )

    normalized_subject_code = subject_code.strip() if subject_code and subject_code.strip() else None
    if normalized_subject_code is not None:
        _load_non_demo_subject(db, normalized_subject_code)

    allowed_statuses: list[str] = []
    if include_completed:
        allowed_statuses.append("completed")
    if include_aborted:
        allowed_statuses.append("aborted")
    if not allowed_statuses:
        return AdminProtocolSummaryResponse(
            total=0,
            limit=limit,
            offset=offset,
            averages=AdminProtocolAverages(),
            items=[],
        )

    stmt = (
        select(SavedProtocol)
        .join(SavedProtocol.subject)
        .options(joinedload(SavedProtocol.subject).joinedload(Subject.user))
        .where(
            Subject.is_demo.is_(False),
            SavedProtocol.status.in_(allowed_statuses),
        )
    )
    if normalized_subject_code is not None:
        stmt = stmt.where(Subject.subject_code == normalized_subject_code)
    if not include_archived:
        stmt = stmt.where(Subject.is_archived.is_(False))
    if date_from is not None:
        stmt = stmt.where(
            SavedProtocol.tested_at >= datetime.combine(date_from, time.min, tzinfo=timezone.utc)
        )
    if date_to is not None and date_to < date.max:
        stmt = stmt.where(
            SavedProtocol.tested_at
            < datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=timezone.utc)
        )

    stmt = stmt.order_by(SavedProtocol.tested_at.desc(), SavedProtocol.id.desc())
    protocols = db.scalars(stmt.execution_options(yield_per=200))

    table_buckets: dict[int, list[int]] = {n: [] for n in range(1, 6)}
    total_durations: list[int] = []
    total_errors_list: list[int] = []
    er_vals: list[float] = []
    vr_vals: list[float] = []
    pu_vals: list[float] = []
    items: list[AdminProtocolSummaryItem] = []

    for index, protocol in enumerate(protocols):
        measurements = [TableMeasurement.model_validate(item) for item in protocol.measurements]
        by_table = {m.table_number: m.duration_ms for m in measurements}
        resolved_indices = compute_indices(measurements if protocol.status == "completed" else [])

        for table_num in range(1, 6):
            if table_num in by_table:
                table_buckets[table_num].append(by_table[table_num])
        total_durations.append(protocol.total_duration_ms)
        total_errors_list.append(protocol.total_errors)

        er_val = resolved_indices.er if resolved_indices.available else None
        vr_val = resolved_indices.vr if resolved_indices.available else None
        pu_val = resolved_indices.pu if resolved_indices.available else None
        if er_val is not None:
            er_vals.append(er_val)
        if vr_val is not None:
            vr_vals.append(vr_val)
        if pu_val is not None:
            pu_vals.append(pu_val)

        if not offset <= index < offset + limit:
            continue
        subj = protocol.subject
        items.append(
            AdminProtocolSummaryItem(
                protocol_code=protocol.protocol_code,
                session_code=protocol.session_code,
                subject_code=subj.subject_code,
                display_name=subj.display_name,
                username=subj.user.username if subj.user is not None else None,
                is_archived=subj.is_archived,
                status=protocol.status,  # type: ignore[arg-type]
                status_label=STATUS_LABELS.get(protocol.status, protocol.status),
                tables_completed=len(measurements),
                t1_ms=by_table.get(1),
                t2_ms=by_table.get(2),
                t3_ms=by_table.get(3),
                t4_ms=by_table.get(4),
                t5_ms=by_table.get(5),
                total_duration_ms=protocol.total_duration_ms,
                total_errors=protocol.total_errors,
                er=er_val,
                vr=vr_val,
                pu=pu_val,
                tested_at=ensure_utc(protocol.tested_at) or utcnow(),
                saved_at=ensure_utc(protocol.saved_at) or utcnow(),
            )
        )

    averages = AdminProtocolAverages(
        protocols_count=len(total_durations),
        avg_t1_ms=_mean_or_none(table_buckets[1], 1),
        avg_t2_ms=_mean_or_none(table_buckets[2], 1),
        avg_t3_ms=_mean_or_none(table_buckets[3], 1),
        avg_t4_ms=_mean_or_none(table_buckets[4], 1),
        avg_t5_ms=_mean_or_none(table_buckets[5], 1),
        avg_total_duration_ms=_mean_or_none(total_durations, 1),
        avg_total_errors=_mean_or_none(total_errors_list, 2),
        avg_er=_mean_or_none(er_vals, 2),
        avg_vr=_mean_or_none(vr_vals, 2),
        avg_pu=_mean_or_none(pu_vals, 2),
    )

    return AdminProtocolSummaryResponse(
        total=len(total_durations),
        limit=limit,
        offset=offset,
        averages=averages,
        items=items,
    )

