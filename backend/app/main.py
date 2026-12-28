from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date

from fastapi import APIRouter, Body, Depends, FastAPI, Query, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from urllib.parse import quote
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.admin_service import (
    create_patient,
    get_admin_protocol,
    get_admin_protocols_summary,
    list_patient_protocols,
    list_patients,
    reset_patient_password,
    set_patient_archived,
    update_patient,
)
from app.auth_service import (
    authenticate_user,
    build_auth_me_response,
    create_auth_session,
    get_current_user,
    require_admin,
    require_patient,
    revoke_session_by_token,
)
from app.config import settings
from app.db import get_db, init_db
from app.errors import AppError, register_exception_handlers
from app.models import SavedProtocol, TestSession, User
from app.schemas import (
    STATUS_LABELS,
    MAX_DB_OFFSET,
    AbortSessionRequest,
    AdminArchiveRequest,
    AdminPasswordResetRequest,
    AdminPatientCreateRequest,
    AdminPatientItem,
    AdminPatientListResponse,
    AdminPatientUpdateRequest,
    AdminProtocolSummaryResponse,
    AuthMeResponse,
    HealthResponse,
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
    compute_indices,
    compute_measurements_summary,
    create_test_session,
    ensure_utc,
    generate_compare_protocol_report,
    generate_protocol_report,
    get_saved_protocol,
    get_test_session,
    list_subject_protocols,
    order_protocols_chronologically,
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
        indices=compute_indices(measurements if session.status == "completed" else []),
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
        status=protocol.status,  # type: ignore[arg-type]
        status_label=STATUS_LABELS[protocol.status],
        conditions=TestConditions.model_validate(protocol.conditions),
        measurements=measurements,
        total_duration_ms=protocol.total_duration_ms,
        total_errors=protocol.total_errors,
        indices=compute_indices(measurements if protocol.status == "completed" else []),
        tested_at=ensure_utc(protocol.tested_at) or utcnow(),
        saved_at=ensure_utc(protocol.saved_at) or utcnow(),
    )


def _build_protocol_list_response(
    subject,
    protocols: list[SavedProtocol],
    total: int,
    limit: int,
    offset: int,
) -> ProtocolListResponse:
    items = [
        ProtocolListItem(
            protocol_code=item.protocol_code,
            session_code=item.session_code,
            status=item.status,  # type: ignore[arg-type]
            status_label=STATUS_LABELS[item.status],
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


@app.middleware("http")
async def disable_api_cache(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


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
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthMeResponse:
    user = authenticate_user(db, payload.username, payload.password)
    revoke_session_by_token(db, request.cookies.get(settings.COOKIE_NAME))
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
    db.commit()
    response.delete_cookie(
        key=settings.COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
    )
    return LogoutResponse(status="ok")


@api_router.get("/auth/me", response_model=AuthMeResponse)
def get_me(current_user: User = Depends(get_current_user)) -> AuthMeResponse:
    return build_auth_me_response(current_user)


@api_router.post(
    "/sessions",
    response_model=SessionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_session(
    current_user: User = Depends(require_patient),
    db: Session = Depends(get_db),
) -> SessionResponse:
    assert current_user.subject is not None
    session = create_test_session(db, current_user.subject)
    return _build_session_response(session)


@api_router.post("/sessions/{session_code}/tables", response_model=SessionResponse)
def record_table_measurement(
    session_code: str,
    payload: RecordTableRequest,
    current_user: User = Depends(require_patient),
    db: Session = Depends(get_db),
) -> SessionResponse:
    assert current_user.subject is not None
    session = record_session_table(db, session_code, current_user.subject, payload)
    return _build_session_response(session)


@api_router.post("/sessions/{session_code}/abort", response_model=SessionResponse)
def abort_session(
    session_code: str,
    payload: AbortSessionRequest | None = Body(default=None),
    current_user: User = Depends(require_patient),
    db: Session = Depends(get_db),
) -> SessionResponse:
    assert current_user.subject is not None
    session = abort_test_session(db, session_code, current_user.subject, payload)
    return _build_session_response(session)


@api_router.get("/sessions/{session_code}", response_model=SessionResponse)
def get_session(
    session_code: str,
    current_user: User = Depends(require_patient),
    db: Session = Depends(get_db),
) -> SessionResponse:
    assert current_user.subject is not None
    session = get_test_session(db, session_code, current_user.subject)
    return _build_session_response(session)


@api_router.post(
    "/protocols",
    response_model=SaveProtocolResponse,
    status_code=status.HTTP_201_CREATED,
)
def save_protocol(
    payload: SaveProtocolRequest,
    current_user: User = Depends(require_patient),
    db: Session = Depends(get_db),
) -> JSONResponse:
    assert current_user.subject is not None
    created, protocol = save_session_protocol(db, payload.session_code, current_user.subject)
    body = SaveProtocolResponse(
        created=created,
        message="Результат сохранён",
        protocol=_build_protocol_response(protocol),
    )
    status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return JSONResponse(status_code=status_code, content=body.model_dump(mode="json"))


@api_router.get("/protocols", response_model=ProtocolListResponse)
def list_protocols(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=MAX_DB_OFFSET),
    current_user: User = Depends(require_patient),
    db: Session = Depends(get_db),
) -> ProtocolListResponse:
    assert current_user.subject is not None
    protocols, total = list_subject_protocols(
        db,
        current_user.subject,
        limit=limit,
        offset=offset,
    )
    return _build_protocol_list_response(current_user.subject, protocols, total, limit, offset)


@api_router.get("/protocols/{session_code}", response_model=ProtocolResponse)
def get_protocol(
    session_code: str,
    current_user: User = Depends(require_patient),
    db: Session = Depends(get_db),
) -> ProtocolResponse:
    assert current_user.subject is not None
    protocol = get_saved_protocol(db, session_code, current_user.subject)
    return _build_protocol_response(protocol)


@api_router.get("/protocols/{session_code}/report")
def patient_protocol_report(
    session_code: str,
    current_user: User = Depends(require_patient),
    db: Session = Depends(get_db),
):
    assert current_user.subject is not None
    protocol = get_saved_protocol(db, session_code, current_user.subject)
    pdf_bytes = generate_protocol_report(protocol, current_user.subject)
    filename_utf8 = f"отчёт_{protocol.protocol_code}.pdf"
    filename_ascii = f"report_{protocol.protocol_code}.pdf"
    encoded = quote(filename_utf8.encode("utf-8"))
    return StreamingResponse(
        iter([pdf_bytes]),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename_ascii}"; filename*=UTF-8\'\'{encoded}'
        },
    )


@api_router.get("/admin/protocols/compare/report")
def admin_compare_protocol_report(
    session_a: str = Query(..., min_length=1, max_length=64),
    session_b: str = Query(..., min_length=1, max_length=64),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    code_a = session_a.strip()
    code_b = session_b.strip()
    if not code_a or not code_b:
        raise AppError(422, "VALIDATION_ERROR", "Укажите оба кода сессии для сравнения.")
    if code_a == code_b:
        raise AppError(422, "VALIDATION_ERROR", "Выберите два разных протокола для сравнения.")
    protocol_a = get_admin_protocol(db, code_a)
    protocol_b = get_admin_protocol(db, code_b)
    ordered_a, ordered_b = order_protocols_chronologically(protocol_a, protocol_b)
    pdf_bytes = generate_compare_protocol_report(ordered_a, ordered_b)
    filename_utf8 = f"сравнение_{ordered_a.protocol_code}_{ordered_b.protocol_code}.pdf"
    filename_ascii = f"compare_{ordered_a.protocol_code}_{ordered_b.protocol_code}.pdf"
    encoded = quote(filename_utf8.encode("utf-8"))
    return StreamingResponse(
        iter([pdf_bytes]),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename_ascii}"; filename*=UTF-8\'\'{encoded}'
        },
    )


@api_router.get("/admin/protocols/{session_code}/report")
def admin_protocol_report(
    session_code: str,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    protocol = get_admin_protocol(db, session_code)
    if protocol.subject is None:
        raise AppError(
            404,
            "PROTOCOL_NOT_FOUND",
            f"Сохранённый протокол для сеанса '{session_code}' не найден.",
        )
    pdf_bytes = generate_protocol_report(protocol, protocol.subject)
    filename_utf8 = f"отчёт_{protocol.protocol_code}.pdf"
    filename_ascii = f"report_{protocol.protocol_code}.pdf"
    encoded = quote(filename_utf8.encode("utf-8"))
    return StreamingResponse(
        iter([pdf_bytes]),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename_ascii}"; filename*=UTF-8\'\'{encoded}'
        },
    )


@api_router.get("/admin/patients", response_model=AdminPatientListResponse)
def admin_list_patients(
    include_archived: bool = Query(default=True),
    search: str | None = Query(default=None),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminPatientListResponse:
    items = list_patients(db, include_archived=include_archived, search=search)
    return AdminPatientListResponse(total=len(items), items=items)


@api_router.post(
    "/admin/patients",
    response_model=AdminPatientItem,
    status_code=status.HTTP_201_CREATED,
)
def admin_create_patient(
    payload: AdminPatientCreateRequest,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminPatientItem:
    return create_patient(db, payload)


@api_router.patch("/admin/patients/{subject_code}", response_model=AdminPatientItem)
def admin_update_patient(
    subject_code: str,
    payload: AdminPatientUpdateRequest,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminPatientItem:
    return update_patient(db, subject_code, payload)


@api_router.post("/admin/patients/{subject_code}/password", response_model=LogoutResponse)
def admin_reset_patient_password(
    subject_code: str,
    payload: AdminPasswordResetRequest,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> LogoutResponse:
    reset_patient_password(db, subject_code, payload.password)
    return LogoutResponse(status="ok")


@api_router.post("/admin/patients/{subject_code}/archive", response_model=AdminPatientItem)
def admin_archive_patient(
    subject_code: str,
    payload: AdminArchiveRequest,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminPatientItem:
    return set_patient_archived(db, subject_code, payload.is_archived)


@api_router.get("/admin/patients/{subject_code}/protocols", response_model=ProtocolListResponse)
def admin_list_patient_protocols(
    subject_code: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=MAX_DB_OFFSET),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ProtocolListResponse:
    subject, protocols, total = list_patient_protocols(
        db,
        subject_code,
        limit=limit,
        offset=offset,
    )
    return _build_protocol_list_response(subject, protocols, total, limit, offset)


@api_router.get("/admin/protocols/summary", response_model=AdminProtocolSummaryResponse)
def admin_protocols_summary(
    subject_code: str | None = Query(default=None),
    include_archived: bool = Query(default=True),
    include_completed: bool = Query(default=True),
    include_aborted: bool = Query(default=False),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=MAX_DB_OFFSET),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminProtocolSummaryResponse:
    return get_admin_protocols_summary(
        db,
        subject_code=subject_code,
        include_archived=include_archived,
        include_completed=include_completed,
        include_aborted=include_aborted,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )


@api_router.get("/admin/protocols/{session_code}", response_model=ProtocolResponse)
def admin_get_protocol(
    session_code: str,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ProtocolResponse:
    protocol = get_admin_protocol(db, session_code)
    return _build_protocol_response(protocol)


app.include_router(api_router)
