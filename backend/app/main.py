from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import APIRouter, Body, Depends, FastAPI, Query, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth_service import (
    authenticate_user,
    build_auth_me_response,
    create_auth_session,
    get_current_user,
    revoke_session_by_token,
)
from app.config import settings
from app.db import DEMO_SUBJECT_CODE, get_db, init_db
from app.errors import AppError, register_exception_handlers
from app.models import SavedProtocol, TestSession, User
from app.schemas import (
    STATUS_LABELS,
    AbortSessionRequest,
    AuthMeResponse,
    CreateSessionRequest,
    HealthResponse,
    IndicesBlock,
    LoginRequest,
    LogoutResponse,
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
from app.services import (
    abort_test_session,
    compute_measurements_summary,
    create_test_session,
    ensure_utc,
    get_active_demo_subject,
    get_saved_protocol,
    get_test_session,
    list_subject_protocols,
    record_session_table,
    save_session_protocol,
    utcnow,
)


def _build_session_response(session: TestSession) -> SessionResponse:
    measurements, total_duration_ms, total_errors = compute_measurements_summary(
        session.measurements
    )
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
        started_at=ensure_utc(session.started_at) or utcnow(),
        finished_at=ensure_utc(session.finished_at),
        aborted_at_table_number=session.aborted_at_table_number,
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
        tested_at=ensure_utc(protocol.tested_at) or utcnow(),
        saved_at=ensure_utc(protocol.saved_at) or utcnow(),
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


@api_router.post("/auth/login", response_model=AuthMeResponse)
def login(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthMeResponse:
    user = authenticate_user(db, payload.username, payload.password)
    raw_token, _auth_session = create_auth_session(db, user)
    response.set_cookie(
        key=settings.COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
        path="/",
        max_age=settings.SESSION_TTL_HOURS * 3600,
    )
    return build_auth_me_response(user)


@api_router.post("/auth/logout", response_model=LogoutResponse)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> LogoutResponse:
    revoke_session_by_token(db, request.cookies.get(settings.COOKIE_NAME))
    response.delete_cookie(key=settings.COOKIE_NAME, path="/")
    return LogoutResponse(status="ok")


@api_router.get("/auth/me", response_model=AuthMeResponse)
def get_me(current_user: User = Depends(get_current_user)) -> AuthMeResponse:
    return build_auth_me_response(current_user)


@api_router.get("/subjects/demo", response_model=SubjectResponse)
def get_demo_subject(db: Session = Depends(get_db)) -> SubjectResponse:
    subject = get_active_demo_subject(db)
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
    session = create_test_session(db, subject_code)
    return _build_session_response(session)


@api_router.post("/sessions/{session_code}/tables", response_model=SessionResponse)
def record_table_measurement(
    session_code: str,
    payload: RecordTableRequest,
    db: Session = Depends(get_db),
) -> SessionResponse:
    session = record_session_table(db, session_code, payload)
    return _build_session_response(session)


@api_router.post("/sessions/{session_code}/abort", response_model=SessionResponse)
def abort_session(
    session_code: str,
    payload: AbortSessionRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> SessionResponse:
    session = abort_test_session(db, session_code, payload)
    return _build_session_response(session)


@api_router.get("/sessions/{session_code}", response_model=SessionResponse)
def get_session(
    session_code: str,
    db: Session = Depends(get_db),
) -> SessionResponse:
    session = get_test_session(db, session_code)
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
    created, protocol = save_session_protocol(db, payload.session_code)
    body = SaveProtocolResponse(
        created=created,
        message="Результат сохранён",
        protocol=_build_protocol_response(protocol),
    )
    status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return JSONResponse(status_code=status_code, content=body.model_dump(mode="json"))


@api_router.get("/protocols", response_model=ProtocolListResponse)
def list_protocols(
    subject_code: str = Query(default=DEMO_SUBJECT_CODE),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> ProtocolListResponse:
    subject, total, protocols = list_subject_protocols(
        db,
        subject_code,
        limit=limit,
        offset=offset,
    )
    items = [
        ProtocolListItem(
            protocol_code=item.protocol_code,
            session_code=item.session_code,
            status="completed",
            status_label=STATUS_LABELS["completed"],
            total_duration_ms=item.total_duration_ms,
            total_errors=item.total_errors,
            tables_completed=len(item.measurements),
            tested_at=ensure_utc(item.tested_at) or utcnow(),
            saved_at=ensure_utc(item.saved_at) or utcnow(),
        )
        for item in protocols
    ]
    return ProtocolListResponse(
        subject=SubjectResponse.model_validate(subject),
        total=total,
        limit=limit,
        offset=offset,
        items=items,
    )


@api_router.get("/protocols/{session_code}", response_model=ProtocolResponse)
def get_protocol(
    session_code: str,
    db: Session = Depends(get_db),
) -> ProtocolResponse:
    protocol = get_saved_protocol(db, session_code)
    return _build_protocol_response(protocol)


app.include_router(api_router)
