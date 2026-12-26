from __future__ import annotations

import io
import logging
from datetime import datetime, timezone
from uuid import uuid4

import matplotlib
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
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


def record_session_table(
    db: Session,
    session_code: str,
    subject: Subject,
    payload: RecordTableRequest,
) -> TestSession:
    """Записывает замер одной завершённой таблицы и завершает сессию после 5-й таблицы."""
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

    session.status = "aborted"
    session.finished_at = utcnow()
    session.aborted_at_table_number = expected_table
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
    """Идемпотентно сохраняет завершённую сессию в таблицу saved_protocols."""
    session = _load_session(db, session_code)
    if session is None:
        raise AppError(
            404,
            "SESSION_NOT_FOUND",
            f"Сеанс '{session_code}' не найден.",
        )
    _ensure_session_owner(session, subject)
    if session.status != "completed":
        raise AppError(
            409,
            "SESSION_NOT_COMPLETED",
            "Сохранение доступно только для завершённого сеанса: показатели полной серии отсутствуют.",
        )

    existing = _load_protocol(db, session.session_code)
    if existing is not None:
        return False, existing

    ordered_items, total_duration_ms, total_errors = compute_measurements_summary(
        session.measurements
    )
    measurements_snapshot = [item.model_dump() for item in ordered_items]
    now = utcnow()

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
        indices=compute_indices(ordered_items).model_dump(),
        tested_at=ensure_utc(session.finished_at) or now,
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
    line(f"Завершён: {tested_at_str}")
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
