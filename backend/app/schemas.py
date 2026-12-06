from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

UNAVAILABLE_INDICES_REASON = (
    "Индексы ЭР, ВР и ПУ недоступны: формулы расчёта не подтверждены в материалах проекта."
)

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
    """Indices block; formulas are unconfirmed in project docs so indices remain unavailable."""

    available: bool = False
    er: float | None = None
    vr: float | None = None
    pu: float | None = None
    reason: str = UNAVAILABLE_INDICES_REASON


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


class CreateSessionRequest(BaseModel):
    """Optional request payload for creating a new session."""

    subject_code: str = Field(default="demo-subject", min_length=1, max_length=64)


class RecordTableRequest(BaseModel):
    """Request payload to record a completed table measurement."""

    table_number: int = Field(..., ge=1, le=5)
    duration_ms: int = Field(..., ge=0)
    errors_count: int = Field(default=0, ge=0)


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
