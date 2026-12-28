from __future__ import annotations

import io
import logging
import math
from datetime import datetime, timezone
from uuid import uuid4

import matplotlib
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as pdf_canvas
from sqlalchemy import func, select, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased, joinedload

from app.errors import AppError
from app.models import SavedProtocol, SessionTableMeasurement, Subject, TestSession
from app.schemas import (
    INCOMPLETE_SERIES_INDICES_REASON,
    MAX_DB_INTEGER,
    STATUS_LABELS,
    ZERO_DURATION_INDICES_REASON,
    AbortSessionRequest,
    IndicesBlock,
    RecordTableRequest,
    TableMeasurement,
    TestConditions,
)

matplotlib.use("Agg")

logger = logging.getLogger(__name__)

# Регистрируем шрифты с поддержкой кириллицы (DejaVu, ставится через fonts-dejavu-core в Dockerfile)
_DEJAVU_DIR = "/usr/share/fonts/truetype/dejavu"
try:
    pdfmetrics.registerFont(TTFont("DejaVu", f"{_DEJAVU_DIR}/DejaVuSans.ttf"))
    pdfmetrics.registerFont(TTFont("DejaVu-Bold", f"{_DEJAVU_DIR}/DejaVuSans-Bold.ttf"))
    _FONT = "DejaVu"
    _FONT_BOLD = "DejaVu-Bold"
except Exception as exc:
    # Fallback к встроенным шрифтам (кириллица не отобразится, но PDF соберётся)
    logger.warning(
        "Не удалось загрузить шрифты DejaVu из %s (%s); используется fallback Helvetica.",
        _DEJAVU_DIR,
        exc,
    )
    _FONT = "Helvetica"
    _FONT_BOLD = "Helvetica-Bold"


def utcnow() -> datetime:
    """Возвращает текущую временную метку в часовом поясе UTC."""
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime | None) -> datetime | None:
    """Приводит наивный или tz-aware datetime к часовому поясу UTC."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_measurements_summary(
    measurements: list[SessionTableMeasurement],
) -> tuple[list[TableMeasurement], int, int]:
    """Сортирует замеры по table_number и вычисляет суммарное время и число ошибок."""
    ordered = sorted(measurements, key=lambda item: item.table_number)
    items = [
        TableMeasurement(
            table_number=item.table_number,
            duration_ms=item.duration_ms,
            errors_count=item.errors_count,
        )
        for item in ordered
    ]
    total_duration_ms = sum(item.duration_ms for item in items)
    total_errors = sum(item.errors_count for item in items)
    return items, total_duration_ms, total_errors


def compute_indices(measurements: list[TableMeasurement]) -> IndicesBlock:
    """Рассчитывает классические индексы Шульте ЭР, ВР и ПУ по завершённой серии из 5 таблиц."""
    by_table = {item.table_number: item for item in measurements}
    if len(measurements) != 5 or set(by_table.keys()) != {1, 2, 3, 4, 5}:
        return IndicesBlock(
            available=False,
            er=None,
            vr=None,
            pu=None,
            reason=INCOMPLETE_SERIES_INDICES_REASON,
        )

    total_duration_ms = sum(by_table[table_num].duration_ms for table_num in range(1, 6))
    if total_duration_ms <= 0:
        return IndicesBlock(
            available=False,
            er=None,
            vr=None,
            pu=None,
            reason=ZERO_DURATION_INDICES_REASON,
        )

    t_sec = [by_table[table_num].duration_ms / 1000.0 for table_num in range(1, 6)]
    er_raw = sum(t_sec) / 5.0
    return IndicesBlock(
        available=True,
        er=round(er_raw, 2),
        vr=round(t_sec[0] / er_raw, 2),
        pu=round(t_sec[3] / er_raw, 2),
        reason=None,
    )


def _load_session(
    db: Session,
    session_code: str,
    *,
    for_update: bool = False,
) -> TestSession | None:
    stmt = (
        select(TestSession)
        .options(
            joinedload(TestSession.subject),
            joinedload(TestSession.measurements),
            joinedload(TestSession.saved_protocol),
        )
        .where(TestSession.session_code == session_code)
    )
    if for_update:
        stmt = stmt.with_for_update(of=TestSession)
    return db.execute(stmt).unique().scalar_one_or_none()


def _load_protocol(db: Session, session_code: str) -> SavedProtocol | None:
    stmt = (
        select(SavedProtocol)
        .options(joinedload(SavedProtocol.subject))
        .where(SavedProtocol.session_code == session_code)
    )
    return db.execute(stmt).scalar_one_or_none()


def _ensure_session_owner(session: TestSession, subject: Subject) -> None:
    if session.subject_id != subject.id:
        raise AppError(403, "FORBIDDEN", "Нет доступа к чужому сеансу или протоколу.")


def create_test_session(db: Session, subject: Subject) -> TestSession:
    """Создаёт новую активную сессию тестирования Шульте для активного испытуемого."""
    if subject.is_archived:
        raise AppError(
            409,
            "SUBJECT_ARCHIVED",
            f"Невозможно начать тест: испытуемый '{subject.subject_code}' архивирован.",
        )

    conditions = TestConditions()
    session = TestSession(
        session_code=f"SCH-{uuid4().hex[:12]}",
        subject_id=subject.id,
        status="in_progress",
        mode=conditions.mode,
        conditions=conditions.model_dump(),
        started_at=utcnow(),
        finished_at=None,
    )
    db.add(session)
    db.commit()

    loaded = _load_session(db, session.session_code)
    assert loaded is not None
    return loaded


def _build_saved_protocol(session: TestSession, *, now: datetime) -> SavedProtocol:
    """Формирует снимок протокола (completed или aborted) из состояния сессии и её замеров."""
    ordered_items, total_duration_ms, total_errors = compute_measurements_summary(
        session.measurements
    )
    measurements_snapshot = [item.model_dump() for item in ordered_items]
    indices = compute_indices(ordered_items if session.status == "completed" else [])
    return SavedProtocol(
        protocol_code=f"PRT-{uuid4().hex[:12]}",
        session_id=session.id,
        session_code=session.session_code,
        subject_id=session.subject_id,
        status=session.status,
        conditions=TestConditions.model_validate(session.conditions).model_dump(),
        measurements=measurements_snapshot,
        total_duration_ms=total_duration_ms,
        total_errors=total_errors,
        indices=indices.model_dump(),
        tested_at=ensure_utc(session.finished_at) or now,
        saved_at=now,
    )


def record_session_table(
    db: Session,
    session_code: str,
    subject: Subject,
    payload: RecordTableRequest,
) -> TestSession:
    """Записывает замер одной завершённой таблицы и завершает сессию (с автосохранением) после 5-й таблицы."""
    session = _load_session(db, session_code, for_update=True)
    if session is None:
        raise AppError(
            404,
            "SESSION_NOT_FOUND",
            f"Сеанс '{session_code}' не найден.",
        )
    _ensure_session_owner(session, subject)

    # Перечитываем замеры после захвата блокировки сессии, чтобы увидеть параллельные коммиты.
    db.expire(session, ["measurements"])
    measurements = session.measurements
    latest = measurements[-1] if measurements else None
    if (
        session.status in ("in_progress", "completed")
        and latest is not None
        and latest.table_number == payload.table_number
        and latest.duration_ms == payload.duration_ms
        and latest.errors_count == payload.errors_count
    ):
        return session

    if session.status != "in_progress":
        raise AppError(
            409,
            "SESSION_NOT_IN_PROGRESS",
            "Нельзя зафиксировать таблицу: сеанс уже завершён или прерван.",
        )

    expected_table_number = len(measurements) + 1
    if expected_table_number > 5 or payload.table_number != expected_table_number:
        raise AppError(
            409,
            "INVALID_TABLE_SEQUENCE",
            f"Нарушена последовательность таблиц: ожидается таблица № {expected_table_number}, получена № {payload.table_number}.",
        )

    if (
        sum(item.duration_ms for item in measurements) + payload.duration_ms > MAX_DB_INTEGER
        or sum(item.errors_count for item in measurements) + payload.errors_count > MAX_DB_INTEGER
    ):
        raise AppError(
            422,
            "VALIDATION_ERROR",
            "Суммарное время или число ошибок превышает допустимый диапазон.",
        )

    now = utcnow()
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
        db.flush()
        db.expire(session, ["measurements"])
        if session.saved_protocol is None:
            db.add(_build_saved_protocol(session, now=now))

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
    return loaded


def abort_test_session(
    db: Session,
    session_code: str,
    subject: Subject,
    payload: AbortSessionRequest | None = None,
) -> TestSession:
    """Прерывает активную сессию тестирования."""
    session = _load_session(db, session_code, for_update=True)
    if session is None:
        raise AppError(
            404,
            "SESSION_NOT_FOUND",
            f"Сеанс '{session_code}' не найден.",
        )
    _ensure_session_owner(session, subject)
    requested_table = payload.current_table_number if payload is not None else None
    if (
        session.status == "aborted"
        and requested_table is not None
        and requested_table == session.aborted_at_table_number
    ):
        return session

    if session.status != "in_progress":
        raise AppError(
            409,
            "SESSION_NOT_IN_PROGRESS",
            "Нельзя прервать сеанс: он уже завершён или прерван.",
        )

    db.expire(session, ["measurements"])
    expected_table = len(session.measurements) + 1
    if expected_table > 5 or (requested_table is not None and requested_table != expected_table):
        raise AppError(
            409,
            "INVALID_TABLE_SEQUENCE",
            f"Прерывание доступно на таблице № {expected_table}.",
        )

    now = utcnow()
    session.status = "aborted"
    session.finished_at = now
    session.aborted_at_table_number = expected_table
    db.flush()
    db.expire(session, ["measurements"])
    if session.saved_protocol is None:
        db.add(_build_saved_protocol(session, now=now))
    db.commit()

    db.expire_all()
    loaded = _load_session(db, session_code)
    assert loaded is not None
    return loaded


def get_test_session(db: Session, session_code: str, subject: Subject) -> TestSession:
    """Возвращает существующую сессию тестирования испытуемого или выбрасывает SESSION_NOT_FOUND/FORBIDDEN."""
    session = _load_session(db, session_code)
    if session is None:
        raise AppError(
            404,
            "SESSION_NOT_FOUND",
            f"Сеанс '{session_code}' не найден.",
        )
    _ensure_session_owner(session, subject)
    return session


def save_session_protocol(
    db: Session,
    session_code: str,
    subject: Subject,
) -> tuple[bool, SavedProtocol]:
    """Идемпотентно сохраняет завершённую или прерванную сессию в таблицу saved_protocols."""
    session = _load_session(db, session_code)
    if session is None:
        raise AppError(
            404,
            "SESSION_NOT_FOUND",
            f"Сеанс '{session_code}' не найден.",
        )
    _ensure_session_owner(session, subject)
    if session.status not in ("completed", "aborted"):
        raise AppError(
            409,
            "SESSION_NOT_COMPLETED",
            "Сохранение доступно только для завершённого или прерванного сеанса.",
        )

    existing = _load_protocol(db, session.session_code)
    if existing is not None:
        return False, existing

    protocol = _build_saved_protocol(session, now=utcnow())
    db.add(protocol)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing_after_race = _load_protocol(db, session.session_code)
        if existing_after_race is None:
            raise
        return False, existing_after_race

    loaded_protocol = _load_protocol(db, session.session_code)
    assert loaded_protocol is not None
    return True, loaded_protocol


def query_subject_protocols(
    db: Session,
    subject_id: int,
    *,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[SavedProtocol], int]:
    """Возвращает страницу сохранённых протоколов и их общее количество для subject_id (сначала новые)."""
    # Подсчёт общего числа и выборка страницы должны выполняться в одном снимке, включая пустую страницу.
    total = (
        select(func.count(SavedProtocol.id).label("total"))
        .where(SavedProtocol.subject_id == subject_id)
        .subquery()
    )
    page = aliased(
        SavedProtocol,
        select(SavedProtocol)
        .where(SavedProtocol.subject_id == subject_id)
        .order_by(SavedProtocol.saved_at.desc(), SavedProtocol.id.desc())
        .limit(limit)
        .offset(offset)
        .subquery(),
    )
    rows = db.execute(
        select(page, total.c.total)
        .select_from(total)
        .outerjoin(page, true())
        .order_by(page.saved_at.desc(), page.id.desc())
    ).all()
    return [protocol for protocol, _ in rows if protocol is not None], rows[0][1]


def list_subject_protocols(
    db: Session,
    subject: Subject,
    *,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[SavedProtocol], int]:
    """Возвращает страницу сохранённых протоколов и их общее количество для авторизованного пациента."""
    return query_subject_protocols(db, subject.id, limit=limit, offset=offset)


def get_saved_protocol(db: Session, session_code: str, subject: Subject) -> SavedProtocol:
    """Возвращает сохранённый протокол испытуемого или выбрасывает PROTOCOL_NOT_FOUND/FORBIDDEN."""
    protocol = _load_protocol(db, session_code)
    if protocol is None:
        raise AppError(
            404,
            "PROTOCOL_NOT_FOUND",
            f"Сохранённый протокол для сеанса '{session_code}' не найден.",
        )
    if protocol.subject_id != subject.id:
        raise AppError(403, "FORBIDDEN", "Нет доступа к чужому сеансу или протоколу.")
    return protocol


def generate_protocol_report(protocol: SavedProtocol, subject: Subject) -> bytes:
    """Формирует PDF-отчёт для сохранённого протокола и возвращает его в виде байтов."""
    buf = io.BytesIO()
    c = pdf_canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    margin = 20 * mm
    y = height - margin

    def line(text: str, dy: float = 7 * mm, size: float = 9, bold: bool = False) -> None:
        nonlocal y
        c.setFont(_FONT_BOLD if bold else _FONT, size)
        c.drawString(margin, y, text)
        y -= dy

    def section(title: str) -> None:
        nonlocal y
        c.setFont(_FONT_BOLD, 11)
        c.drawString(margin, y, title)
        y -= 6 * mm
        c.setStrokeColorRGB(0.8, 0.8, 0.8)
        c.line(margin, y, width - margin, y)
        y -= 5 * mm

    # Заголовок
    c.setFont(_FONT_BOLD, 16)
    c.drawString(margin, y, "Отчёт по тестированию «Таблицы Шульте»")
    y -= 10 * mm

    # Метаданные
    tested_at = ensure_utc(protocol.tested_at)
    saved_at = ensure_utc(protocol.saved_at)
    tested_at_str = f"{tested_at.strftime('%d.%m.%Y %H:%M')} UTC" if tested_at is not None else "—"
    saved_at_str = f"{saved_at.strftime('%d.%m.%Y %H:%M')} UTC" if saved_at is not None else "—"

    section("Пациент и сессия")
    line(f"Испытуемый: {subject.display_name}")
    line(f"Код испытуемого: {subject.subject_code}")
    line(f"Код сессии: {protocol.session_code}")
    line(f"Код протокола: {protocol.protocol_code}")
    line(f"Статус: {STATUS_LABELS.get(protocol.status, protocol.status)}")
    finished_label = "Прерван" if protocol.status == "aborted" else "Завершён"
    line(f"{finished_label}: {tested_at_str}")
    line(f"Сохранён: {saved_at_str}")
    y -= 3 * mm

    # Условия прохождения
    section("Условия прохождения")
    cond = protocol.conditions or {}
    line(f"Режим: {cond.get('mode', '—')}")
    line(f"Количество таблиц: {cond.get('table_count', '—')}")
    line(f"Размер сетки: {cond.get('grid_size', '—')}")
    line(f"Размер шрифта: {cond.get('font_size', '—')}")
    line(f"Контраст: {cond.get('contrast', '—')}")
    line(f"Таймер: {'Включён' if cond.get('show_timer') else 'Скрыт'}")
    line(f"Звук ошибки: {'Включён' if cond.get('sound_on_error') else 'Выключён'}")
    y -= 3 * mm

    # Таблица измерений
    section("Измерения по таблицам")
    sorted_measurements = sorted(
        protocol.measurements or [],
        key=lambda item: item.get("table_number", 0),
    )
    c.setFont(_FONT_BOLD, 9)
    c.drawString(margin, y, "Таблица")
    c.drawString(margin + 30 * mm, y, "Время (с)")
    c.drawString(margin + 70 * mm, y, "Ошибки")
    y -= 5 * mm
    c.setStrokeColorRGB(0.8, 0.8, 0.8)
    c.line(margin, y, width - margin, y)
    y -= 4 * mm
    c.setFont(_FONT, 9)
    for m in sorted_measurements:
        duration_ms = m.get("duration_ms")
        duration_s = f"{duration_ms / 1000.0:.2f}" if duration_ms is not None else "—"
        c.drawString(margin, y, str(m.get("table_number", "—")))
        c.drawString(margin + 30 * mm, y, duration_s)
        c.drawString(margin + 70 * mm, y, str(m.get("errors_count", "—")))
        y -= 5 * mm
    total_s = f"{protocol.total_duration_ms / 1000.0:.2f}"
    line(f"Итого время: {total_s} с", dy=5 * mm)
    line(f"Итого ошибок: {protocol.total_errors}", dy=5 * mm)
    y -= 3 * mm

    # Индексы
    section("Психофизиологические индексы (ЭР, ВР, ПУ)")
    indices = compute_indices(
        [TableMeasurement.model_validate(item) for item in sorted_measurements]
        if protocol.status == "completed"
        else []
    )
    if indices.available:
        line(f"ЭР (Эффективность работы): {indices.er} с")
        line(f"ВР (Врабатываемость): {indices.vr}")
        line(f"ПУ (Психическая устойчивость): {indices.pu}")
    else:
        line(f"Индексы недоступны: {indices.reason or 'недостаточно данных'}")
    y -= 5 * mm

    # График (удерживаем заголовок раздела и график вместе; защищаемся от выхода за нижнее поле)
    if sorted_measurements and y < margin + 66 * mm:
        c.showPage()
        y = height - margin
    section("График времени по таблицам")
    if sorted_measurements:
        table_nums = [m.get("table_number", i + 1) for i, m in enumerate(sorted_measurements)]
        durations = [m.get("duration_ms", 0) for m in sorted_measurements]
        fig_buf = io.BytesIO()
        fig = Figure(figsize=(6.5, 2.5))
        FigureCanvasAgg(fig)
        ax = fig.add_subplot(111)
        ax.bar([str(t) for t in table_nums], [d / 1000.0 for d in durations], color="#4a90e2")
        ax.set_xlabel("Таблица")
        ax.set_ylabel("Время (с)")
        ax.set_title("Время прохождения по таблицам")
        fig.tight_layout()
        fig.savefig(fig_buf, format="png", dpi=150)
        fig_buf.seek(0)
        img = ImageReader(fig_buf)
        c.drawImage(img, margin, y - 45 * mm, width=170 * mm, height=45 * mm)
        y -= 55 * mm

    c.showPage()
    c.save()
    buf.seek(0)
    return buf.read()


_EPOCH_UTC = datetime(1970, 1, 1, tzinfo=timezone.utc)


def order_protocols_chronologically(
    protocol_a: SavedProtocol,
    protocol_b: SavedProtocol,
) -> tuple[SavedProtocol, SavedProtocol]:
    """Сортирует пару протоколов хронологически аналогично ProtocolCompare.vue."""

    def _sort_key(protocol: SavedProtocol) -> tuple[datetime, datetime, str]:
        return (
            ensure_utc(protocol.tested_at) or _EPOCH_UTC,
            ensure_utc(protocol.saved_at) or _EPOCH_UTC,
            str(protocol.session_code or ""),
        )

    ordered = sorted([protocol_a, protocol_b], key=_sort_key)
    return ordered[0], ordered[1]


def _format_utc(dt: datetime | None) -> str:
    utc_dt = ensure_utc(dt)
    return f"{utc_dt.strftime('%d.%m.%Y %H:%M')} UTC" if utc_dt is not None else "—"


def _as_finite_number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    num = float(value)
    return num if math.isfinite(num) else None


def _better_side_lower(val_a: float | None, val_b: float | None) -> str | None:
    if val_a is None or val_b is None or val_a == val_b:
        return None
    return "a" if val_a < val_b else "b"


def _format_seconds_metric(value_ms: float | None) -> str:
    return f"{value_ms / 1000.0:.2f} с" if value_ms is not None else "—"


def _format_index_metric(value: float | None, unit: str = "") -> str:
    if value is None:
        return "—"
    return f"{value:.2f} {unit}" if unit else f"{value:.2f}"


def generate_compare_protocol_report(
    protocol_a: SavedProtocol,
    protocol_b: SavedProtocol,
) -> bytes:
    """Формирует единый сравнительный PDF-отчёт для двух сохранённых протоколов."""
    ordered_a, ordered_b = order_protocols_chronologically(protocol_a, protocol_b)

    buf = io.BytesIO()
    c = pdf_canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    margin = 20 * mm
    usable_width = width - 2 * margin
    y = height - margin

    def line(
        text: str,
        dy: float = 5.5 * mm,
        size: float = 9,
        bold: bool = False,
        x: float = margin,
        color: tuple[float, float, float] = (0.0, 0.0, 0.0),
    ) -> None:
        nonlocal y
        c.setFont(_FONT_BOLD if bold else _FONT, size)
        c.setFillColorRGB(*color)
        c.drawString(x, y, text)
        c.setFillColorRGB(0.0, 0.0, 0.0)
        y -= dy

    def wrapped_line(
        text: str,
        max_width: float = usable_width,
        dy: float = 5.0 * mm,
        size: float = 9,
        bold: bool = False,
    ) -> None:
        nonlocal y
        font_name = _FONT_BOLD if bold else _FONT
        c.setFont(font_name, size)
        c.setFillColorRGB(0.0, 0.0, 0.0)
        parts: list[str] = []
        for raw_line in simpleSplit(text, font_name, size, max_width) or [text]:
            if pdfmetrics.stringWidth(raw_line, font_name, size) <= max_width:
                parts.append(raw_line)
                continue
            chunk = ""
            for ch in raw_line:
                candidate = chunk + ch
                if chunk and pdfmetrics.stringWidth(candidate, font_name, size) > max_width:
                    parts.append(chunk)
                    chunk = ch
                else:
                    chunk = candidate
            if chunk:
                parts.append(chunk)
        if not parts:
            parts = [text]
        for part in parts:
            if y < margin + 10 * mm:
                c.showPage()
                y = height - margin
                c.setFont(font_name, size)
            c.drawString(margin, y, part)
            y -= dy

    def section(title: str) -> None:
        nonlocal y
        c.setFont(_FONT_BOLD, 11)
        c.setFillColorRGB(0.0, 0.0, 0.0)
        c.drawString(margin, y, title)
        y -= 5.5 * mm
        c.setStrokeColorRGB(0.8, 0.8, 0.8)
        c.line(margin, y, width - margin, y)
        y -= 5 * mm

    def protocol_block(label: str, protocol: SavedProtocol, accent: tuple[float, float, float]) -> None:
        nonlocal y
        subject = protocol.subject
        display_name = subject.display_name if subject is not None else "—"
        subject_code = subject.subject_code if subject is not None else "—"
        status_label = STATUS_LABELS.get(protocol.status, protocol.status)
        line(label, dy=5.2 * mm, size=9.5, bold=True, color=accent)
        wrapped_line(f"Испытуемый: {display_name}", dy=4.8 * mm, size=9)
        line(f"Код испытуемого: {subject_code}", dy=4.8 * mm, size=8.5)
        line(
            f"Код сессии: {protocol.session_code} | Код протокола: {protocol.protocol_code}",
            dy=4.8 * mm,
            size=8.5,
        )
        finished_label = "Прерван" if protocol.status == "aborted" else "Завершён"
        line(
            f"Статус: {status_label} | {finished_label}: {_format_utc(protocol.tested_at)}",
            dy=4.8 * mm,
            size=8.5,
        )
        y -= 2.5 * mm

    # Заголовок
    c.setFont(_FONT_BOLD, 16)
    c.setFillColorRGB(0.0, 0.0, 0.0)
    c.drawString(margin, y, "Сравнительный отчёт «Таблицы Шульте»")
    y -= 10 * mm

    # Метаданные сравниваемых протоколов
    section("Сравниваемые протоколы")
    protocol_block("Протокол A (ранний)", ordered_a, (0.11, 0.31, 0.85))
    protocol_block("Протокол B (поздний)", ordered_b, (0.02, 0.47, 0.34))

    cond_a = ordered_a.conditions or {}
    cond_b = ordered_b.conditions or {}
    if cond_a != cond_b:
        line(
            "Примечание: условия прохождения протоколов различаются.",
            dy=6 * mm,
            size=9,
            bold=True,
            color=(0.57, 0.25, 0.05),
        )
    y -= 2 * mm

    # Сортируем замеры и пересчитываем индексы для каждого протокола
    sorted_a = sorted(ordered_a.measurements or [], key=lambda item: item.get("table_number", 0))
    sorted_b = sorted(ordered_b.measurements or [], key=lambda item: item.get("table_number", 0))
    indices_a = compute_indices(
        [TableMeasurement.model_validate(item) for item in sorted_a]
        if ordered_a.status == "completed"
        else []
    )
    indices_b = compute_indices(
        [TableMeasurement.model_validate(item) for item in sorted_b]
        if ordered_b.status == "completed"
        else []
    )

    by_table_a = {
        item.get("table_number"): item for item in sorted_a if item.get("table_number") is not None
    }
    by_table_b = {
        item.get("table_number"): item for item in sorted_b if item.get("table_number") is not None
    }

    total_a = _as_finite_number(ordered_a.total_duration_ms)
    total_b = _as_finite_number(ordered_b.total_duration_ms)
    err_a = _as_finite_number(ordered_a.total_errors)
    err_b = _as_finite_number(ordered_b.total_errors)
    er_a = _as_finite_number(indices_a.er) if indices_a.available else None
    er_b = _as_finite_number(indices_b.er) if indices_b.available else None
    vr_a = _as_finite_number(indices_a.vr) if indices_a.available else None
    vr_b = _as_finite_number(indices_b.vr) if indices_b.available else None
    pu_a = _as_finite_number(indices_a.pu) if indices_a.available else None
    pu_b = _as_finite_number(indices_b.pu) if indices_b.available else None

    both_completed = ordered_a.status == "completed" and ordered_b.status == "completed"
    rows: list[tuple[str, str, str, str | None]] = [
        (
            "Общее время",
            _format_seconds_metric(total_a),
            _format_seconds_metric(total_b),
            _better_side_lower(total_a, total_b) if both_completed else None,
        ),
        (
            "Ошибки",
            str(int(err_a)) if err_a is not None else "—",
            str(int(err_b)) if err_b is not None else "—",
            _better_side_lower(err_a, err_b) if both_completed else None,
        ),
        (
            "ЭР (эффективность работы)",
            _format_index_metric(er_a, "с"),
            _format_index_metric(er_b, "с"),
            _better_side_lower(er_a, er_b),
        ),
        (
            "ВР (врабатываемость)",
            _format_index_metric(vr_a),
            _format_index_metric(vr_b),
            _better_side_lower(vr_a, vr_b),
        ),
        (
            "ПУ (псих. устойчивость)",
            _format_index_metric(pu_a),
            _format_index_metric(pu_b),
            _better_side_lower(pu_a, pu_b),
        ),
    ]

    for table_num in range(1, 6):
        d_a = _as_finite_number(by_table_a.get(table_num, {}).get("duration_ms"))
        d_b = _as_finite_number(by_table_b.get(table_num, {}).get("duration_ms"))
        rows.append(
            (
                f"Таблица {table_num}",
                _format_seconds_metric(d_a),
                _format_seconds_metric(d_b),
                _better_side_lower(d_a, d_b),
            )
        )

    # Таблица сравнения показателей
    if y < margin + 80 * mm:
        c.showPage()
        y = height - margin
    section("Сравнительная таблица показателей")
    col_a_x = margin + 72 * mm
    col_b_x = margin + 122 * mm
    c.setFont(_FONT_BOLD, 9)
    c.drawString(margin, y, "Показатель")
    c.drawString(col_a_x, y, "Протокол A")
    c.drawString(col_b_x, y, "Протокол B")
    y -= 4.5 * mm
    c.setStrokeColorRGB(0.8, 0.8, 0.8)
    c.line(margin, y, width - margin, y)
    y -= 4.5 * mm

    for label, val_a, val_b, better in rows:
        c.setFont(_FONT, 9)
        c.setFillColorRGB(0.0, 0.0, 0.0)
        c.drawString(margin, y, label)

        text_a = f"{val_a} [лучше]" if better == "a" else val_a
        c.setFont(_FONT_BOLD if better == "a" else _FONT, 9)
        c.setFillColorRGB(*(0.09, 0.40, 0.20) if better == "a" else (0.0, 0.0, 0.0))
        c.drawString(col_a_x, y, text_a)

        text_b = f"{val_b} [лучше]" if better == "b" else val_b
        c.setFont(_FONT_BOLD if better == "b" else _FONT, 9)
        c.setFillColorRGB(*(0.09, 0.40, 0.20) if better == "b" else (0.0, 0.0, 0.0))
        c.drawString(col_b_x, y, text_b)

        c.setFillColorRGB(0.0, 0.0, 0.0)
        y -= 5.8 * mm

    y -= 4 * mm

    # Парный график (удерживаем заголовок и график вместе; защищаемся от выхода за нижнее поле)
    tables = [1, 2, 3, 4, 5]
    raw_a = [_as_finite_number(by_table_a.get(t, {}).get("duration_ms")) for t in tables]
    raw_b = [_as_finite_number(by_table_b.get(t, {}).get("duration_ms")) for t in tables]
    has_chart_data = any(v is not None for v in raw_a) or any(v is not None for v in raw_b)

    if has_chart_data and y < margin + 66 * mm:
        c.showPage()
        y = height - margin
    elif not has_chart_data and y < margin + 20 * mm:
        c.showPage()
        y = height - margin

    section("График времени по таблицам (A vs B)")
    if has_chart_data:
        durations_a = [(v / 1000.0) if v is not None else 0.0 for v in raw_a]
        durations_b = [(v / 1000.0) if v is not None else 0.0 for v in raw_b]
        positions = list(range(len(tables)))
        bar_width = 0.36

        fig_buf = io.BytesIO()
        fig = Figure(figsize=(6.5, 2.6))
        FigureCanvasAgg(fig)
        ax = fig.add_subplot(111)
        ax.bar(
            [p - bar_width / 2 for p in positions],
            durations_a,
            width=bar_width,
            label="Протокол A",
            color="#3b82f6",
        )
        ax.bar(
            [p + bar_width / 2 for p in positions],
            durations_b,
            width=bar_width,
            label="Протокол B",
            color="#10b981",
        )
        ax.set_xticks(positions)
        ax.set_xticklabels([str(t) for t in tables])
        ax.set_xlabel("Таблица")
        ax.set_ylabel("Время (с)")
        ax.set_title("Время прохождения по таблицам (A vs B)")
        ax.legend()
        fig.tight_layout()
        fig.savefig(fig_buf, format="png", dpi=150)
        fig_buf.seek(0)
        img = ImageReader(fig_buf)
        c.drawImage(img, margin, y - 50 * mm, width=170 * mm, height=50 * mm)
        y -= 56 * mm
    else:
        line("Данные по таблицам отсутствуют.", dy=5.5 * mm, size=9)

    c.showPage()
    c.save()
    buf.seek(0)
    return buf.read()
