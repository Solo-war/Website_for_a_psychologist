from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Body, Depends, FastAPI, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.db import DEMO_SUBJECT_CODE, get_db, init_db
from app.errors import AppError, register_exception_handlers
from app.models import SavedProtocol, SessionTableMeasurement, Subject, TestSession
from app.schemas import (
    STATUS_LABELS,
    AbortSessionRequest,
    CreateSessionRequest,
    HealthResponse,
    IndicesBlock,
    ProtocolListItem,
    ProtocolListResponse,
    ProtocolResponse,
    RecordTableRequest,
    SaveProtocolRequest,
    SaveProtocolResponse,
    SessionResponse,
    SubjectResponse,
    TableMeasurement,
    TestConditions,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _load_session(db: Session, session_code: str) -> TestSession | None:
    stmt = (
        select(TestSession)
        .options(
            joinedload(TestSession.subject),
            joinedload(TestSession.measurements),
            joinedload(TestSession.saved_protocol),
        )
        .where(TestSession.session_code == session_code)
    )
    return db.execute(stmt).unique().scalar_one_or_none()


def _load_protocol(db: Session, session_code: str) -> SavedProtocol | None:
    stmt = (
        select(SavedProtocol)
        .options(joinedload(SavedProtocol.subject))
        .where(SavedProtocol.session_code == session_code)
    )
    return db.execute(stmt).scalar_one_or_none()


def _build_session_response(session: TestSession) -> SessionResponse:
    ordered_measurements = sorted(session.measurements, key=lambda item: item.table_number)
    measurements = [
        TableMeasurement(
            table_number=item.table_number,
            duration_ms=item.duration_ms,
            errors_count=item.errors_count,
        )
        for item in ordered_measurements
    ]
    total_duration_ms = sum(item.duration_ms for item in measurements)
    total_errors = sum(item.errors_count for item in measurements)

    return SessionResponse(
        session_code=session.session_code,
        subject=SubjectResponse.model_validate(session.subject),
        status=session.status,  # type: ignore[arg-type]
        status_label=STATUS_LABELS[session.status],
        mode=session.mode,
        conditions=TestConditions.model_validate(session.conditions),
        measurements=measurements,
        total_duration_ms=total_duration_ms,
        total_errors=total_errors,
        indices=IndicesBlock(),
        is_saved=session.saved_protocol is not None,
        started_at=_ensure_utc(session.started_at) or _utcnow(),
        finished_at=_ensure_utc(session.finished_at),
    )


def _build_protocol_response(protocol: SavedProtocol) -> ProtocolResponse:
    measurements = [TableMeasurement.model_validate(item) for item in protocol.measurements]
    return ProtocolResponse(
        protocol_code=protocol.protocol_code,
        session_code=protocol.session_code,
        subject=SubjectResponse.model_validate(protocol.subject),
        status="completed",
        status_label=STATUS_LABELS["completed"],
        conditions=TestConditions.model_validate(protocol.conditions),
        measurements=measurements,
        total_duration_ms=protocol.total_duration_ms,
        total_errors=protocol.total_errors,
        indices=IndicesBlock.model_validate(protocol.indices),
        tested_at=_ensure_utc(protocol.tested_at) or _utcnow(),
        saved_at=_ensure_utc(protocol.saved_at) or _utcnow(),
    )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Schulte Tables MVP API",
    version="0.1.0",
    lifespan=lifespan,
)

allow_wildcard_origin = settings.CORS_ORIGINS == ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=not allow_wildcard_origin,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)

api_router = APIRouter(prefix="/api")


@api_router.get("/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise AppError(503, "DATABASE_UNAVAILABLE", "База данных недоступна.") from exc
    return HealthResponse(status="ok", database="ok")


@api_router.get("/subjects/demo", response_model=SubjectResponse)
def get_demo_subject(db: Session = Depends(get_db)) -> SubjectResponse:
    subject = db.scalar(
        select(Subject).where(
            Subject.subject_code == DEMO_SUBJECT_CODE,
            Subject.is_archived.is_(False),
        )
    )
    if subject is None:
        raise AppError(404, "SUBJECT_NOT_FOUND", "Демонстрационный испытуемый не найден.")
    return SubjectResponse.model_validate(subject)


@api_router.post(
    "/sessions",
    response_model=SessionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_session(
    payload: CreateSessionRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> SessionResponse:
    subject_code = payload.subject_code if payload is not None else DEMO_SUBJECT_CODE
    subject = db.scalar(select(Subject).where(Subject.subject_code == subject_code))
    if subject is None:
        raise AppError(
            404,
            "SUBJECT_NOT_FOUND",
            f"Испытуемый с кодом '{subject_code}' не найден.",
        )
    if subject.is_archived:
        raise AppError(
            409,
            "SUBJECT_ARCHIVED",
            f"Невозможно начать тест: испытуемый '{subject_code}' архивирован.",
        )

    conditions = TestConditions()
    session = TestSession(
        session_code=f"SCH-{uuid4().hex[:12]}",
        subject_id=subject.id,
        status="in_progress",
        mode=conditions.mode,
        conditions=conditions.model_dump(),
        started_at=_utcnow(),
        finished_at=None,
    )
    db.add(session)
    db.commit()

    loaded = _load_session(db, session.session_code)
    assert loaded is not None
    return _build_session_response(loaded)


@api_router.post("/sessions/{session_code}/tables", response_model=SessionResponse)
def record_table_measurement(
    session_code: str,
    payload: RecordTableRequest,
    db: Session = Depends(get_db),
) -> SessionResponse:
    session = _load_session(db, session_code)
    if session is None:
        raise AppError(
            404,
            "SESSION_NOT_FOUND",
            f"Сеанс '{session_code}' не найден.",
        )
    if session.status != "in_progress":
        raise AppError(
            409,
            "SESSION_NOT_IN_PROGRESS",
            "Нельзя зафиксировать таблицу: сеанс уже завершён или прерван.",
        )

    expected_table_number = len(session.measurements) + 1
    if expected_table_number > 5 or payload.table_number != expected_table_number:
        raise AppError(
            409,
            "INVALID_TABLE_SEQUENCE",
            f"Нарушена последовательность таблиц: ожидается таблица № {expected_table_number}, получена № {payload.table_number}.",
        )

    now = _utcnow()
    measurement = SessionTableMeasurement(
        session_id=session.id,
        table_number=payload.table_number,
        duration_ms=payload.duration_ms,
        errors_count=payload.errors_count,
        completed_at=now,
    )
    db.add(measurement)

    if payload.table_number == 5:
        session.status = "completed"
        session.finished_at = now

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            409,
            "INVALID_TABLE_SEQUENCE",
            "Нарушена последовательность номеров таблиц: таблица уже зафиксирована.",
        ) from exc

    db.expire_all()
    loaded = _load_session(db, session_code)
    assert loaded is not None
    return _build_session_response(loaded)


@api_router.post("/sessions/{session_code}/abort", response_model=SessionResponse)
def abort_session(
    session_code: str,
    _payload: AbortSessionRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> SessionResponse:
    session = _load_session(db, session_code)
    if session is None:
        raise AppError(
            404,
            "SESSION_NOT_FOUND",
            f"Сеанс '{session_code}' не найден.",
        )
    if session.status != "in_progress":
        raise AppError(
            409,
            "SESSION_NOT_IN_PROGRESS",
            "Нельзя прервать сеанс: он уже завершён или прерван.",
        )

    session.status = "aborted"
    session.finished_at = _utcnow()
    db.commit()

    db.expire_all()
    loaded = _load_session(db, session_code)
    assert loaded is not None
    return _build_session_response(loaded)


@api_router.get("/sessions/{session_code}", response_model=SessionResponse)
def get_session(
    session_code: str,
    db: Session = Depends(get_db),
) -> SessionResponse:
    session = _load_session(db, session_code)
    if session is None:
        raise AppError(
            404,
            "SESSION_NOT_FOUND",
            f"Сеанс '{session_code}' не найден.",
        )
    return _build_session_response(session)


@api_router.post(
    "/protocols",
    response_model=SaveProtocolResponse,
    status_code=status.HTTP_201_CREATED,
)
def save_protocol(
    payload: SaveProtocolRequest,
    db: Session = Depends(get_db),
) -> JSONResponse:
    session = _load_session(db, payload.session_code)
    if session is None:
        raise AppError(
            404,
            "SESSION_NOT_FOUND",
            f"Сеанс '{payload.session_code}' не найден.",
        )
    if session.status != "completed":
        raise AppError(
            409,
            "SESSION_NOT_COMPLETED",
            "Сохранение доступно только для завершённого сеанса: показатели полной серии отсутствуют.",
        )

    existing = _load_protocol(db, session.session_code)
    if existing is not None:
        body = SaveProtocolResponse(
            created=False,
            message="Результат сохранён",
            protocol=_build_protocol_response(existing),
        )
        return JSONResponse(status_code=status.HTTP_200_OK, content=body.model_dump(mode="json"))

    ordered_measurements = sorted(session.measurements, key=lambda item: item.table_number)
    measurements_snapshot = [
        TableMeasurement(
            table_number=item.table_number,
            duration_ms=item.duration_ms,
            errors_count=item.errors_count,
        ).model_dump()
        for item in ordered_measurements
    ]
    total_duration_ms = sum(item["duration_ms"] for item in measurements_snapshot)
    total_errors = sum(item["errors_count"] for item in measurements_snapshot)
    now = _utcnow()

    protocol = SavedProtocol(
        protocol_code=f"PRT-{uuid4().hex[:12]}",
        session_id=session.id,
        session_code=session.session_code,
        subject_id=session.subject_id,
        status="completed",
        conditions=TestConditions.model_validate(session.conditions).model_dump(),
        measurements=measurements_snapshot,
        total_duration_ms=total_duration_ms,
        total_errors=total_errors,
        indices=IndicesBlock().model_dump(),
        tested_at=_ensure_utc(session.finished_at) or now,
        saved_at=now,
    )
    db.add(protocol)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing_after_race = _load_protocol(db, session.session_code)
        if existing_after_race is None:
            raise
        body = SaveProtocolResponse(
            created=False,
            message="Результат сохранён",
            protocol=_build_protocol_response(existing_after_race),
        )
        return JSONResponse(status_code=status.HTTP_200_OK, content=body.model_dump(mode="json"))

    loaded_protocol = _load_protocol(db, session.session_code)
    assert loaded_protocol is not None
    body = SaveProtocolResponse(
        created=True,
        message="Результат сохранён",
        protocol=_build_protocol_response(loaded_protocol),
    )
    return JSONResponse(status_code=status.HTTP_201_CREATED, content=body.model_dump(mode="json"))


@api_router.get("/protocols", response_model=ProtocolListResponse)
def list_protocols(
    subject_code: str = Query(default=DEMO_SUBJECT_CODE),
    db: Session = Depends(get_db),
) -> ProtocolListResponse:
    subject = db.scalar(select(Subject).where(Subject.subject_code == subject_code))
    if subject is None:
        raise AppError(
            404,
            "SUBJECT_NOT_FOUND",
            f"Испытуемый с кодом '{subject_code}' не найден.",
        )

    protocols = db.scalars(
        select(SavedProtocol)
        .where(SavedProtocol.subject_id == subject.id)
        .order_by(SavedProtocol.saved_at.desc(), SavedProtocol.id.desc())
    ).all()

    items = [
        ProtocolListItem(
            protocol_code=item.protocol_code,
            session_code=item.session_code,
            status="completed",
            status_label=STATUS_LABELS["completed"],
            total_duration_ms=item.total_duration_ms,
            total_errors=item.total_errors,
            tables_completed=len(item.measurements),
            tested_at=_ensure_utc(item.tested_at) or _utcnow(),
            saved_at=_ensure_utc(item.saved_at) or _utcnow(),
        )
        for item in protocols
    ]
    return ProtocolListResponse(
        subject=SubjectResponse.model_validate(subject),
        items=items,
    )


@api_router.get("/protocols/{session_code}", response_model=ProtocolResponse)
def get_protocol(
    session_code: str,
    db: Session = Depends(get_db),
) -> ProtocolResponse:
    protocol = _load_protocol(db, session_code)
    if protocol is None:
        raise AppError(
            404,
            "PROTOCOL_NOT_FOUND",
            f"Сохранённый протокол для сеанса '{session_code}' не найден.",
        )
    return _build_protocol_response(protocol)


app.include_router(api_router)
