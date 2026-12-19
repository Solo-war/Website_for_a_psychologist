from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

INCOMPLETE_SERIES_INDICES_REASON = (
    "Индексы ЭР, ВР и ПУ доступны только после завершения всех 5 таблиц."
)
ZERO_DURATION_INDICES_REASON = (
    "Невозможно рассчитать индексы ВР и ПУ при нулевом общем времени прохождения."
)
UNAVAILABLE_INDICES_REASON = INCOMPLETE_SERIES_INDICES_REASON
MAX_DB_INTEGER = 2**31 - 1
MAX_DB_OFFSET = 2**63 - 1

STATUS_LABELS: dict[str, str] = {
    "in_progress": "В процессе",
    "completed": "Завершён",
    "aborted": "Прерван",
}


class TestConditions(BaseModel):
    """Fixed test conditions recorded when starting a session."""

    mode: str = "standard_5x5"
    table_count: int = 5
    grid_size: int = 5
    font_size: str = "medium"
    contrast: str = "standard"
    show_timer: bool = True
    sound_on_error: bool = False


class TableMeasurement(BaseModel):
    """Single Schulte table measurement."""

    table_number: int = Field(..., ge=1, le=5)
    duration_ms: int = Field(..., ge=0)
    errors_count: int = Field(default=0, ge=0)


class IndicesBlock(BaseModel):
    """Schulte psychophysiological indices (ER, VR, PU)."""

    available: bool = False
    er: float | None = None
    vr: float | None = None
    pu: float | None = None
    reason: str | None = INCOMPLETE_SERIES_INDICES_REASON


class SubjectResponse(BaseModel):
    """Public subject representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_code: str
    display_name: str
    is_demo: bool
    is_archived: bool


class SessionResponse(BaseModel):
    """Test session state and measurements."""

    session_code: str
    subject: SubjectResponse
    status: Literal["in_progress", "completed", "aborted"]
    status_label: str
    mode: str
    conditions: TestConditions
    measurements: list[TableMeasurement]
    total_duration_ms: int
    total_errors: int
    indices: IndicesBlock
    is_saved: bool
    started_at: datetime
    finished_at: datetime | None
    aborted_at_table_number: int | None = None


class ProtocolResponse(BaseModel):
    """Detailed saved protocol response."""

    protocol_code: str
    session_code: str
    subject: SubjectResponse
    status: Literal["completed"]
    status_label: str
    conditions: TestConditions
    measurements: list[TableMeasurement]
    total_duration_ms: int
    total_errors: int
    indices: IndicesBlock
    tested_at: datetime
    saved_at: datetime


class HealthResponse(BaseModel):
    """Healthcheck response."""

    status: str
    database: str


class LoginRequest(BaseModel):
    """Credentials payload for logging in."""

    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=256)


class AuthUserResponse(BaseModel):
    """Authenticated user account summary."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    role: Literal["admin", "patient"]
    display_name: str


class AuthMeResponse(BaseModel):
    """Current authenticated user and linked patient subject (if role == 'patient')."""

    user: AuthUserResponse
    subject: SubjectResponse | None = None


class LogoutResponse(BaseModel):
    """Logout confirmation payload."""

    status: str = "ok"


class RecordTableRequest(BaseModel):
    """Request payload to record a completed table measurement."""

    table_number: int = Field(..., ge=1, le=5)
    duration_ms: int = Field(..., ge=0, le=MAX_DB_INTEGER)
    errors_count: int = Field(default=0, ge=0, le=MAX_DB_INTEGER)


class AbortSessionRequest(BaseModel):
    """Optional request payload to abort an active session."""

    current_table_number: int | None = Field(default=None, ge=1, le=5)


class SaveProtocolRequest(BaseModel):
    """Request payload to save a completed session to history."""

    session_code: str = Field(..., min_length=1, max_length=64)


class SaveProtocolResponse(BaseModel):
    """Response for saving a protocol (UC-03)."""

    created: bool
    message: str
    protocol: ProtocolResponse


class ProtocolListItem(BaseModel):
    """Summary row for saved protocols list (UC-04)."""

    protocol_code: str
    session_code: str
    status: Literal["completed"]
    status_label: str
    total_duration_ms: int
    total_errors: int
    tables_completed: int
    tested_at: datetime
    saved_at: datetime


class ProtocolListResponse(BaseModel):
    """Saved protocols list response for a subject (UC-04)."""

    subject: SubjectResponse
    total: int
    limit: int
    offset: int
    items: list[ProtocolListItem]


_USERNAME_PATTERN = r"^[a-z0-9._-]{3,64}$"


def _validate_and_normalize_username(value: str) -> str:
    import re
    from app.security import normalize_username

    normalized = normalize_username(value)
    if not re.fullmatch(_USERNAME_PATTERN, normalized):
        raise ValueError(
            "Логин должен содержать от 3 до 64 символов: латинские буквы, цифры, '.', '_' или '-'."
        )
    return normalized


def _validate_display_name(value: str) -> str:
    stripped = value.strip()
    if not stripped or len(stripped) > 255:
        raise ValueError("Имя пациента должно содержать от 1 до 255 символов.")
    return stripped


class AdminPatientCreateRequest(BaseModel):
    """Payload to create a new patient account by psychologist."""

    display_name: str = Field(..., min_length=1, max_length=255)
    username: str = Field(..., min_length=1, max_length=128)
    password: str = Field(..., min_length=6, max_length=256)

    @field_validator("display_name")
    @classmethod
    def check_display_name(cls, value: str) -> str:
        return _validate_display_name(value)

    @field_validator("username")
    @classmethod
    def check_username(cls, value: str) -> str:
        return _validate_and_normalize_username(value)


class AdminPatientUpdateRequest(BaseModel):
    """Payload to update patient display_name and/or username."""

    display_name: str | None = Field(default=None, min_length=1, max_length=255)
    username: str | None = Field(default=None, min_length=1, max_length=128)

    @field_validator("display_name")
    @classmethod
    def check_display_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_display_name(value)

    @field_validator("username")
    @classmethod
    def check_username(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_and_normalize_username(value)


class AdminPasswordResetRequest(BaseModel):
    """Payload to reset a patient's password."""

    password: str = Field(..., min_length=6, max_length=256)


class AdminArchiveRequest(BaseModel):
    """Payload to archive or restore a patient account."""

    is_archived: bool


class AdminPatientItem(BaseModel):
    """Patient item returned in admin patient management endpoints."""

    id: int
    subject_code: str
    display_name: str
    username: str | None
    is_archived: bool
    created_at: datetime
    saved_protocols_count: int


class AdminPatientListResponse(BaseModel):
    """List of patients for admin cabinet."""

    total: int
    items: list[AdminPatientItem]


class AdminProtocolAverages(BaseModel):
    """Aggregated average Schulte metrics across all filtered saved protocols."""

    protocols_count: int = 0
    avg_t1_ms: float | None = None
    avg_t2_ms: float | None = None
    avg_t3_ms: float | None = None
    avg_t4_ms: float | None = None
    avg_t5_ms: float | None = None
    avg_total_duration_ms: float | None = None
    avg_total_errors: float | None = None
    avg_er: float | None = None
    avg_vr: float | None = None
    avg_pu: float | None = None


class AdminProtocolSummaryItem(BaseModel):
    """Flattened saved protocol row for the psychologist cross-patient summary table."""

    protocol_code: str
    session_code: str
    subject_code: str
    display_name: str
    username: str | None = None
    is_archived: bool
    t1_ms: int | None = None
    t2_ms: int | None = None
    t3_ms: int | None = None
    t4_ms: int | None = None
    t5_ms: int | None = None
    total_duration_ms: int
    total_errors: int
    er: float | None = None
    vr: float | None = None
    pu: float | None = None
    tested_at: datetime
    saved_at: datetime


class AdminProtocolSummaryResponse(BaseModel):
    """Response payload for psychologist all-results summary and averages."""

    total: int
    limit: int
    offset: int
    averages: AdminProtocolAverages
    items: list[AdminProtocolSummaryItem]

