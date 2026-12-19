from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import app.db as db_module
import app.services as services_module
from app.models import SavedProtocol, Subject, TestSession, User
from app.schemas import (
    INCOMPLETE_SERIES_INDICES_REASON,
    STATUS_LABELS,
    ZERO_DURATION_INDICES_REASON,
)
from app.security import hash_password
from app.services import generate_protocol_report

DEFAULT_CONDITIONS = {
    "mode": "standard_5x5",
    "table_count": 5,
    "grid_size": 5,
    "font_size": "medium",
    "contrast": "standard",
    "show_timer": True,
    "sound_on_error": False,
}

COMPLETE_MEASUREMENTS = [
    {"table_number": 1, "duration_ms": 24350, "errors_count": 1},
    {"table_number": 2, "duration_ms": 22100, "errors_count": 0},
    {"table_number": 3, "duration_ms": 25800, "errors_count": 2},
    {"table_number": 4, "duration_ms": 23400, "errors_count": 0},
    {"table_number": 5, "duration_ms": 21950, "errors_count": 1},
]


def _make_subject(
    subject_code: str = "SUBJ-report_patient",
    display_name: str = "Пациент",
) -> Subject:
    return Subject(
        subject_code=subject_code,
        display_name=display_name,
        is_demo=False,
        is_archived=False,
    )


def _make_protocol(
    *,
    session_code: str = "SCH-test123",
    measurements: list[dict] | None = None,
    total_duration_ms: int = 117600,
    total_errors: int = 4,
    indices: dict | None = None,
    tested_at: datetime | None = None,
    saved_at: datetime | None = None,
) -> SavedProtocol:
    now = datetime(2026, 12, 5, 13, 12, 0, tzinfo=timezone.utc)
    return SavedProtocol(
        protocol_code=f"PRT-{session_code[4:]}",
        session_id=1,
        session_code=session_code,
        subject_id=1,
        status="completed",
        conditions=dict(DEFAULT_CONDITIONS),
        measurements=COMPLETE_MEASUREMENTS if measurements is None else measurements,
        total_duration_ms=total_duration_ms,
        total_errors=total_errors,
        indices=(
            {"available": True, "er": 23.52, "vr": 1.04, "pu": 0.99, "reason": None}
            if indices is None
            else indices
        ),
        tested_at=tested_at or now,
        saved_at=saved_at or now,
    )


def _create_subject_in_db(username: str, display_name: str = "Пациент") -> Subject:
    with db_module.SessionLocal() as db:
        user = User(
            username=username,
            password_hash=hash_password(password="Pass1234"),
            role="patient",
            display_name=display_name,
            is_active=True,
        )
        db.add(user)
        db.flush()
        subject = Subject(
            subject_code=f"SUBJ-{username}",
            display_name=display_name,
            user_id=user.id,
            is_demo=False,
            is_archived=False,
        )
        db.add(subject)
        db.commit()
        db.refresh(subject)
        return subject


def _create_saved_protocol_in_db(subject: Subject, session_code: str = "SCH-test123") -> SavedProtocol:
    now = datetime.now(timezone.utc)
    with db_module.SessionLocal() as db:
        session = TestSession(
            session_code=session_code,
            subject_id=subject.id,
            status="completed",
            mode="standard_5x5",
            conditions=dict(DEFAULT_CONDITIONS),
            started_at=now,
            finished_at=now,
        )
        db.add(session)
        db.flush()
        protocol = SavedProtocol(
            protocol_code=f"PRT-{session_code[4:]}",
            session_id=session.id,
            session_code=session_code,
            subject_id=subject.id,
            status="completed",
            conditions=dict(DEFAULT_CONDITIONS),
            measurements=COMPLETE_MEASUREMENTS,
            total_duration_ms=117600,
            total_errors=4,
            indices={"available": True, "er": 23.52, "vr": 1.04, "pu": 0.99, "reason": None},
            tested_at=now,
            saved_at=now,
        )
        db.add(protocol)
        db.commit()
        db.refresh(protocol)
        return protocol


def _render_with_spies(protocol: SavedProtocol, subject: Subject):
    drawn_strings: list[str] = []
    chart_calls: list[tuple[list[str], list[float]]] = []
    show_page_count = 0

    real_canvas_cls = services_module.pdf_canvas.Canvas
    real_figure_cls = services_module.Figure

    class SpyCanvas(real_canvas_cls):
        def drawString(self, x, y, text, *args, **kwargs):
            drawn_strings.append(str(text))
            return super().drawString(x, y, text, *args, **kwargs)

        def showPage(self):
            nonlocal show_page_count
            show_page_count += 1
            return super().showPage()

    class SpyFigure(real_figure_cls):
        def add_subplot(self, *args, **kwargs):
            ax = super().add_subplot(*args, **kwargs)
            real_bar = ax.bar

            def spy_bar(x_vals, heights, *bar_args, **bar_kwargs):
                chart_calls.append((list(x_vals), list(heights)))
                return real_bar(x_vals, heights, *bar_args, **bar_kwargs)

            ax.bar = spy_bar
            return ax

    with (
        patch.object(services_module.pdf_canvas, "Canvas", SpyCanvas),
        patch.object(services_module, "Figure", SpyFigure),
    ):
        pdf_bytes = generate_protocol_report(protocol, subject)

    return pdf_bytes, drawn_strings, chart_calls, show_page_count


def test_generate_protocol_report_returns_pdf_bytes_from_detached_db_models(client) -> None:
    subject = _create_subject_in_db("report_patient")
    protocol = _create_saved_protocol_in_db(subject)

    result = generate_protocol_report(protocol, subject)

    assert isinstance(result, bytes)
    assert result.startswith(b"%PDF")


def test_generate_protocol_report_formats_status_utc_and_recomputes_indices() -> None:
    subject = _make_subject()
    protocol = _make_protocol(
        indices={"available": True, "er": 99.99, "vr": 9.99, "pu": 9.99, "reason": None},
        tested_at=datetime(2026, 12, 5, 16, 12, 0, tzinfo=timezone(timedelta(hours=3))),
        saved_at=datetime(2026, 12, 5, 18, 15, 0, tzinfo=timezone(timedelta(hours=5))),
    )

    pdf_bytes, drawn_strings, _chart_calls, show_page_count = _render_with_spies(protocol, subject)

    assert pdf_bytes.startswith(b"%PDF")
    assert f"Статус: {STATUS_LABELS['completed']}" in drawn_strings
    assert "Завершён: 05.12.2026 13:12 UTC" in drawn_strings
    assert "Сохранён: 05.12.2026 13:15 UTC" in drawn_strings
    assert "ЭР (Эффективность работы): 23.52 с" in drawn_strings
    assert "ВР (Врабатываемость): 1.04" in drawn_strings
    assert "ПУ (Психическая устойчивость): 0.99" in drawn_strings
    assert not any("99.99" in text for text in drawn_strings)
    assert show_page_count >= 2


def test_generate_protocol_report_sorts_unsorted_measurements_for_table_and_chart() -> None:
    subject = _make_subject()
    unsorted = [
        COMPLETE_MEASUREMENTS[4],
        COMPLETE_MEASUREMENTS[1],
        COMPLETE_MEASUREMENTS[3],
        COMPLETE_MEASUREMENTS[0],
        COMPLETE_MEASUREMENTS[2],
    ]
    protocol = _make_protocol(measurements=unsorted)

    pdf_bytes, drawn_strings, chart_calls, _show_page_count = _render_with_spies(protocol, subject)

    assert pdf_bytes.startswith(b"%PDF")
    header_idx = drawn_strings.index("Ошибки")
    table_numbers = [
        drawn_strings[header_idx + 1 + offset]
        for offset in range(0, 15, 3)
    ]
    assert table_numbers == ["1", "2", "3", "4", "5"]
    assert len(chart_calls) == 1
    assert chart_calls[0][0] == ["1", "2", "3", "4", "5"]
    assert chart_calls[0][1] == [24.35, 22.1, 25.8, 23.4, 21.95]


def test_generate_protocol_report_handles_unavailable_indices() -> None:
    subject = _make_subject()
    incomplete_protocol = _make_protocol(
        measurements=COMPLETE_MEASUREMENTS[:2],
        total_duration_ms=46450,
        total_errors=1,
        indices={"available": True, "er": 99.99, "vr": 9.99, "pu": 9.99, "reason": None},
    )
    zero_duration_protocol = _make_protocol(
        measurements=[{"table_number": n, "duration_ms": 0, "errors_count": 0} for n in range(1, 6)],
        total_duration_ms=0,
        total_errors=0,
        indices={"available": True, "er": 1.0, "vr": 1.0, "pu": 1.0, "reason": None},
    )

    incomplete_pdf, incomplete_text, _charts, _pages = _render_with_spies(incomplete_protocol, subject)
    zero_pdf, zero_text, _charts2, _pages2 = _render_with_spies(zero_duration_protocol, subject)

    assert incomplete_pdf.startswith(b"%PDF")
    assert f"Индексы недоступны: {INCOMPLETE_SERIES_INDICES_REASON}" in incomplete_text
    assert zero_pdf.startswith(b"%PDF")
    assert f"Индексы недоступны: {ZERO_DURATION_INDICES_REASON}" in zero_text


def test_generate_protocol_report_handles_empty_measurements() -> None:
    subject = _make_subject()
    protocol = _make_protocol(
        measurements=[],
        total_duration_ms=0,
        total_errors=0,
        indices={"available": False, "er": None, "vr": None, "pu": None, "reason": None},
    )

    pdf_bytes, drawn_strings, chart_calls, show_page_count = _render_with_spies(protocol, subject)

    assert pdf_bytes.startswith(b"%PDF")
    assert f"Индексы недоступны: {INCOMPLETE_SERIES_INDICES_REASON}" in drawn_strings
    assert chart_calls == []
    assert show_page_count == 1


def test_generate_protocol_report_concurrent_threads() -> None:
    subject = _make_subject()
    protocols = [
        _make_protocol(
            session_code=f"SCH-conc{i:02d}",
            measurements=[
                {"table_number": n, "duration_ms": 18000 + i * 500 + n * 100, "errors_count": i % 3}
                for n in range(1, 6)
            ],
            total_duration_ms=sum(18000 + i * 500 + n * 100 for n in range(1, 6)),
            total_errors=(i % 3) * 5,
        )
        for i in range(10)
    ]

    with ThreadPoolExecutor(max_workers=10) as executor:
        results = list(executor.map(lambda p: generate_protocol_report(p, subject), protocols))

    assert len(results) == 10
    for pdf_bytes in results:
        assert isinstance(pdf_bytes, bytes)
        assert pdf_bytes.startswith(b"%PDF")
