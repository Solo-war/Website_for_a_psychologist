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
    """Модель данных / схема (Pydantic): условия проведения теста.

    Отвечает за фиксацию параметров тестирования (режим, число таблиц, размер сетки,
    шрифт, контраст, отображение таймера и звук при ошибке) при старте сессии.
    """

    mode: str = "standard_5x5"
    table_count: int = 5
    grid_size: int = 5
    font_size: str = "medium"
    contrast: str = "standard"
    show_timer: bool = True
    sound_on_error: bool = False


class TableMeasurement(BaseModel):
    """Модель данных / схема (Pydantic): замер одной таблицы Шульте.

    Отвечает за валидацию и передачу номера таблицы (1–5), времени прохождения
    в миллисекундах и количества ошибок.
    """

    table_number: int = Field(..., ge=1, le=5)
    duration_ms: int = Field(..., ge=0)
    errors_count: int = Field(default=0, ge=0)


class IndicesBlock(BaseModel):
    """Модель данных / схема (Pydantic): блок расчётных индексов Шульте (ЭР, ВР, ПУ).

    Отвечает за передачу флага доступности индексов, значений ЭР, ВР, ПУ
    и причины недоступности расчёта (если серия не завершена или время равно нулю).
    """

    available: bool = False
    er: float | None = None
    vr: float | None = None
    pu: float | None = None
    reason: str | None = INCOMPLETE_SERIES_INDICES_REASON


class SubjectResponse(BaseModel):
    """Модель данных / схема (Pydantic): публичное представление испытуемого.

    Отвечает за сериализацию основных данных профиля испытуемого в ответах API.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_code: str
    display_name: str
    is_demo: bool
    is_archived: bool


class SessionResponse(BaseModel):
    """Модель данных / схема (Pydantic): состояние и результаты сессии тестирования.

    Отвечает за передачу статуса сессии, условий, списка замеров, суммарного времени
    и ошибок, расчётных индексов, признака сохранения протокола и временных меток.
    """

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
    """Модель данных / схема (Pydantic): подробный сохранённый протокол.

    Отвечает за сериализацию полной карточки завершённого протокола, включая
    испытуемого, условия, замеры, итоги, индексы и даты прохождения и сохранения.
    """

    protocol_code: str
    session_code: str
    subject: SubjectResponse
    status: Literal["completed", "aborted"]
    status_label: str
    conditions: TestConditions
    measurements: list[TableMeasurement]
    total_duration_ms: int
    total_errors: int
    indices: IndicesBlock
    tested_at: datetime
    saved_at: datetime


class HealthResponse(BaseModel):
    """Модель данных / схема (Pydantic): ответ проверки работоспособности сервиса.

    Отвечает за передачу статуса backend-приложения и доступности базы данных.
    """

    status: str
    database: str


class LoginRequest(BaseModel):
    """Модель данных / схема (Pydantic): тело запроса на вход в систему.

    Отвечает за валидацию логина и пароля при аутентификации пользователя.
    """

    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=256)


class AuthUserResponse(BaseModel):
    """Модель данных / схема (Pydantic): краткие данные аутентифицированного пользователя.

    Отвечает за передачу идентификатора, логина, роли и отображаемого имени пользователя.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    role: Literal["admin", "patient"]
    display_name: str


class AuthMeResponse(BaseModel):
    """Модель данных / схема (Pydantic): ответ с данными текущего пользователя.

    Отвечает за передачу профиля авторизованного пользователя и связанного профиля
    испытуемого (для роли `patient`).
    """

    user: AuthUserResponse
    subject: SubjectResponse | None = None


class LogoutResponse(BaseModel):
    """Модель данных / схема (Pydantic): подтверждение выхода из системы.

    Отвечает за возврат статуса успешного завершения пользовательской сессии.
    """

    status: str = "ok"


class RecordTableRequest(BaseModel):
    """Модель данных / схема (Pydantic): запрос на запись замера таблицы.

    Отвечает за валидацию номера таблицы (1–5), длительности прохождения и числа
    ошибок при сохранении результата очередной таблицы.
    """

    table_number: int = Field(..., ge=1, le=5)
    duration_ms: int = Field(..., ge=0, le=MAX_DB_INTEGER)
    errors_count: int = Field(default=0, ge=0, le=MAX_DB_INTEGER)


class AbortSessionRequest(BaseModel):
    """Модель данных / схема (Pydantic): запрос на прерывание активной сессии.

    Отвечает за передачу необязательного номера текущей таблицы, на которой
    было прервано тестирование.
    """

    current_table_number: int | None = Field(default=None, ge=1, le=5)


class SaveProtocolRequest(BaseModel):
    """Модель данных / схема (Pydantic): запрос на сохранение протокола.

    Отвечает за валидацию кода завершённой сессии (`session_code`), которую
    необходимо сохранить в историю.
    """

    session_code: str = Field(..., min_length=1, max_length=64)


class SaveProtocolResponse(BaseModel):
    """Модель данных / схема (Pydantic): ответ на сохранение протокола (UC-03).

    Отвечает за передачу признака нового создания, текстового сообщения
    и данных сохранённого протокола.
    """

    created: bool
    message: str
    protocol: ProtocolResponse


class ProtocolListItem(BaseModel):
    """Модель данных / схема (Pydantic): строка списка сохранённых протоколов (UC-04).

    Отвечает за краткое представление протокола (коды, статус, суммарное время,
    ошибки, число пройденных таблиц и даты) в табличных списках.
    """

    protocol_code: str
    session_code: str
    status: Literal["completed", "aborted"]
    status_label: str
    total_duration_ms: int
    total_errors: int
    tables_completed: int
    tested_at: datetime
    saved_at: datetime


class ProtocolListResponse(BaseModel):
    """Модель данных / схема (Pydantic): список сохранённых протоколов испытуемого (UC-04).

    Отвечает за передачу данных испытуемого, параметров пагинации (`total`, `limit`, `offset`)
    и массива кратких записей протоколов.
    """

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
    """Модель данных / схема (Pydantic): запрос психолога на создание пациента.

    Отвечает за валидацию и нормализацию имени, логина и пароля нового аккаунта пациента.
    """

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
    """Модель данных / схема (Pydantic): запрос психолога на обновление данных пациента.

    Отвечает за валидацию и нормализацию изменяемых полей (`display_name` и/или `username`).
    """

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
    """Модель данных / схема (Pydantic): запрос на сброс пароля пациента.

    Отвечает за валидацию нового пароля пациента, задаваемого администратором.
    """

    password: str = Field(..., min_length=6, max_length=256)


class AdminArchiveRequest(BaseModel):
    """Модель данных / схема (Pydantic): запрос на архивацию или восстановление пациента.

    Отвечает за передачу целевого значения флага `is_archived`.
    """

    is_archived: bool


class AdminPatientItem(BaseModel):
    """Модель данных / схема (Pydantic): карточка пациента в админ-панели.

    Отвечает за передачу основных сведений о пациенте, его логина, статуса архивации,
    даты создания и количества сохранённых протоколов.
    """

    id: int
    subject_code: str
    display_name: str
    username: str | None
    is_archived: bool
    created_at: datetime
    saved_protocols_count: int


class AdminPatientListResponse(BaseModel):
    """Модель данных / схема (Pydantic): список пациентов для кабинета психолога.

    Отвечает за передачу общего количества найденных пациентов и списка их карточек.
    """

    total: int
    items: list[AdminPatientItem]


class AdminProtocolAverages(BaseModel):
    """Модель данных / схема (Pydantic): усреднённые показатели по выборке протоколов.

    Отвечает за передачу числа протоколов и средних значений времени по таблицам 1–5,
    общего времени, ошибок и индексов ЭР, ВР и ПУ.
    """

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
    """Модель данных / схема (Pydantic): плоская строка сводной таблицы результатов психолога.

    Отвечает за представление одного сохранённого протокола вместе с данными пациента,
    временем по таблицам 1–5, итогами и расчётными индексами.
    """

    protocol_code: str
    session_code: str
    subject_code: str
    display_name: str
    username: str | None = None
    is_archived: bool
    status: Literal["completed", "aborted"] = "completed"
    status_label: str = "Завершён"
    tables_completed: int = 5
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
    """Модель данных / схема (Pydantic): ответ сводки результатов по всем пациентам.

    Отвечает за передачу параметров пагинации, агрегированных средних показателей
    и списка строк сводной таблицы протоколов.
    """

    total: int
    limit: int
    offset: int
    averages: AdminProtocolAverages
    items: list[AdminProtocolSummaryItem]

