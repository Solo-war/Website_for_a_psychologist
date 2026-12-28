from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient

import app.db as db_module
import app.services as services_module
from app.config import settings
from app.models import SavedProtocol, Subject, TestSession, User
from app.security import hash_password
from app.services import generate_compare_protocol_report

DEFAULT_CONDITIONS = {
    "mode": "standard_5x5",
    "table_count": 5,
    "grid_size": 5,
    "font_size": "medium",
    "contrast": "standard",
    "show_timer": True,
    "sound_on_error": False,
}

ALT_CONDITIONS = {
    **DEFAULT_CONDITIONS,
    "contrast": "high",
    "show_timer": False,
}

MEASUREMENTS_A = [
    {"table_number": 1, "duration_ms": 25000, "errors_count": 2},
    {"table_number": 2, "duration_ms": 24000, "errors_count": 1},
    {"table_number": 3, "duration_ms": 26000, "errors_count": 0},
    {"table_number": 4, "duration_ms": 25000, "errors_count": 1},
    {"table_number": 5, "duration_ms": 25000, "errors_count": 0},
]

MEASUREMENTS_B = [
    {"table_number": 1, "duration_ms": 20000, "errors_count": 0},
    {"table_number": 2, "duration_ms": 22000, "errors_count": 1},
    {"table_number": 3, "duration_ms": 21000, "errors_count": 0},
    {"table_number": 4, "duration_ms": 19000, "errors_count": 0},
    {"table_number": 5, "duration_ms": 23000, "errors_count": 1},
]


def _make_subject(subject_code: str, display_name: str, *, is_demo: bool = False) -> Subject:
    return Subject(
        subject_code=subject_code,
        display_name=display_name,
        is_demo=is_demo,
        is_archived=False,
    )


def _make_protocol(
    *,
    session_code: str,
    subject: Subject,
    measurements: list[dict],
    total_duration_ms: int,
    total_errors: int,
    tested_at: datetime,
    saved_at: datetime | None = None,
    conditions: dict | None = None,
    indices: dict | None = None,
) -> SavedProtocol:
    protocol = SavedProtocol(
        protocol_code=f"PRT-{session_code[4:]}",
        session_id=1,
        session_code=session_code,
        subject_id=1,
        status="completed",
        conditions=dict(DEFAULT_CONDITIONS if conditions is None else conditions),
        measurements=measurements,
        total_duration_ms=total_duration_ms,
        total_errors=total_errors,
        indices=(
            {"available": True, "er": 99.99, "vr": 9.99, "pu": 9.99, "reason": None}
            if indices is None
            else indices
        ),
        tested_at=tested_at,
        saved_at=saved_at or tested_at,
    )
    protocol.subject = subject
    return protocol


def _render_compare_with_spies(protocol_a: SavedProtocol, protocol_b: SavedProtocol):
    drawn_strings: list[str] = []
    chart_calls: list[tuple[list[float], list[float], str | None]] = []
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
                chart_calls.append((list(x_vals), list(heights), bar_kwargs.get("label")))
                return real_bar(x_vals, heights, *bar_args, **bar_kwargs)

            ax.bar = spy_bar
            return ax

    with (
        patch.object(services_module.pdf_canvas, "Canvas", SpyCanvas),
        patch.object(services_module, "Figure", SpyFigure),
    ):
        pdf_bytes = generate_compare_protocol_report(protocol_a, protocol_b)

    return pdf_bytes, drawn_strings, chart_calls, show_page_count


def _create_patient_in_db(username: str, display_name: str, *, is_demo: bool = False) -> Subject:
    with db_module.SessionLocal() as db:
        user_id = None
        if not is_demo:
            user = User(
                username=username,
                password_hash=hash_password(password="Pass1234"),
                role="patient",
                display_name=display_name,
                is_active=True,
            )
            db.add(user)
            db.flush()
            user_id = user.id
        subject = Subject(
            subject_code=f"SUBJ-{username}",
            display_name=display_name,
            user_id=user_id,
            is_demo=is_demo,
            is_archived=False,
        )
        db.add(subject)
        db.commit()
        db.refresh(subject)
        return subject


def _create_saved_protocol_in_db(
    subject: Subject,
    session_code: str,
    *,
    tested_at: datetime,
    measurements: list[dict] | None = None,
) -> SavedProtocol:
    data = MEASUREMENTS_A if measurements is None else measurements
    with db_module.SessionLocal() as db:
        session = TestSession(
            session_code=session_code,
            subject_id=subject.id,
            status="completed",
            mode="standard_5x5",
            conditions=dict(DEFAULT_CONDITIONS),
            started_at=tested_at,
            finished_at=tested_at,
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
            measurements=data,
            total_duration_ms=sum(item["duration_ms"] for item in data),
            total_errors=sum(item["errors_count"] for item in data),
            indices={"available": False, "er": None, "vr": None, "pu": None, "reason": "N/A"},
            tested_at=tested_at,
            saved_at=tested_at,
        )
        db.add(protocol)
        db.commit()
        db.refresh(protocol)
        return protocol


def _login(client: TestClient, username: str, password: str = "Pass1234") -> None:
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200


def test_generate_compare_protocol_report_orders_chronologically_and_handles_missing_indices() -> None:
    subject_ivanov = _make_subject("SUBJ-ivanov", "Иванов Иван")
    subject_petrov = _make_subject("SUBJ-petrov", "Петров Пётр")

    earlier = _make_protocol(
        session_code="SCH-early01",
        subject=subject_ivanov,
        measurements=list(reversed(MEASUREMENTS_A)),
        total_duration_ms=125000,
        total_errors=4,
        tested_at=datetime(2026, 12, 1, 13, 0, 0, tzinfo=timezone(timedelta(hours=3))),
        saved_at=datetime(2026, 12, 1, 10, 5, 0, tzinfo=timezone.utc),
    )
    later = _make_protocol(
        session_code="SCH-later02",
        subject=subject_petrov,
        measurements=MEASUREMENTS_B,
        total_duration_ms=105000,
        total_errors=2,
        tested_at=datetime(2026, 12, 2, 12, 30, 0, tzinfo=timezone.utc),
        saved_at=datetime(2026, 12, 2, 12, 35, 0, tzinfo=timezone.utc),
    )

    # Передаём поздний протокол первым — отчёт должен сам отсортировать пару хронологически.
    pdf_bytes, drawn, chart_calls, _pages = _render_compare_with_spies(later, earlier)

    assert pdf_bytes.startswith(b"%PDF")
    assert "Сравнительный отчёт «Таблицы Шульте»" in drawn
    assert "Сравниваемые протоколы" in drawn
    assert "Сравнительная таблица показателей" in drawn
    assert "Примечание: условия прохождения протоколов различаются." not in drawn

    idx_a = drawn.index("Протокол A (ранний)")
    idx_b = drawn.index("Протокол B (поздний)")
    assert idx_a < drawn.index("Испытуемый: Иванов Иван") < idx_b
    assert idx_b < drawn.index("Испытуемый: Петров Пётр")
    assert "Статус: Завершён | Завершён: 01.12.2026 10:00 UTC" in drawn
    assert "Статус: Завершён | Завершён: 02.12.2026 12:30 UTC" in drawn

    # Индексы должны пересчитываться из measurements, а не браться из protocol.indices (99.99).
    assert not any("99.99" in text for text in drawn)
    assert "25.00 с" in drawn
    assert "21.00 с [лучше]" in drawn
    assert "105.00 с [лучше]" in drawn
    assert len(chart_calls) == 2
    assert chart_calls[0][1] == [25.0, 24.0, 26.0, 25.0, 25.0]
    assert chart_calls[1][1] == [20.0, 22.0, 21.0, 19.0, 23.0]

    # Неполная серия, отсутствующие таблицы, различающиеся условия и 2 разных субъекта.
    incomplete = _make_protocol(
        session_code="SCH-inc01",
        subject=subject_ivanov,
        measurements=[MEASUREMENTS_A[0], MEASUREMENTS_A[2]],
        total_duration_ms=51000,
        total_errors=2,
        tested_at=datetime(2026, 12, 3, 9, 0, 0, tzinfo=timezone.utc),
        conditions=ALT_CONDITIONS,
    )
    empty = _make_protocol(
        session_code="SCH-emp02",
        subject=subject_petrov,
        measurements=[],
        total_duration_ms=0,
        total_errors=0,
        tested_at=datetime(2026, 12, 4, 9, 0, 0, tzinfo=timezone.utc),
    )

    inc_pdf, inc_drawn, inc_charts, _inc_pages = _render_compare_with_spies(incomplete, empty)
    assert inc_pdf.startswith(b"%PDF")
    assert "Примечание: условия прохождения протоколов различаются." in inc_drawn
    assert "—" in inc_drawn
    assert not any("nan" in text.lower() for text in inc_drawn)
    assert not any("99.99" in text for text in inc_drawn)
    assert len(inc_charts) == 2

    # Оба протокола пустые: график не строится.
    empty_pdf, empty_drawn, empty_charts, empty_pages = _render_compare_with_spies(empty, empty)
    assert empty_pdf.startswith(b"%PDF")
    assert "Данные по таблицам отсутствуют." in empty_drawn
    assert empty_charts == []
    assert empty_pages == 1

    # 10 параллельных потоков должны безопасно рендерить PDF с Figure + FigureCanvasAgg.
    with ThreadPoolExecutor(max_workers=10) as executor:
        results = list(
            executor.map(
                lambda i: generate_compare_protocol_report(
                    _make_protocol(
                        session_code=f"SCH-thA{i:02d}",
                        subject=subject_ivanov,
                        measurements=MEASUREMENTS_A,
                        total_duration_ms=125000,
                        total_errors=4,
                        tested_at=datetime(2026, 12, 1, 10, i, 0, tzinfo=timezone.utc),
                    ),
                    _make_protocol(
                        session_code=f"SCH-thB{i:02d}",
                        subject=subject_petrov,
                        measurements=MEASUREMENTS_B,
                        total_duration_ms=105000,
                        total_errors=2,
                        tested_at=datetime(2026, 12, 2, 10, i, 0, tzinfo=timezone.utc),
                    ),
                ),
                range(10),
            )
        )

    assert len(results) == 10
    for item in results:
        assert isinstance(item, bytes)
        assert item.startswith(b"%PDF")


def test_generate_compare_protocol_report_tiebreak_by_saved_at_and_session_code() -> None:
    subject_a = _make_subject("SUBJ-a", "Алиса")
    subject_b = _make_subject("SUBJ-b", "Борис")
    same_time = datetime(2026, 12, 5, 10, 0, 0, tzinfo=timezone.utc)

    first_saved = _make_protocol(
        session_code="SCH-zzz",
        subject=subject_a,
        measurements=MEASUREMENTS_A,
        total_duration_ms=125000,
        total_errors=4,
        tested_at=same_time,
        saved_at=same_time,
    )
    second_saved = _make_protocol(
        session_code="SCH-aaa",
        subject=subject_b,
        measurements=MEASUREMENTS_B,
        total_duration_ms=105000,
        total_errors=2,
        tested_at=same_time,
        saved_at=same_time + timedelta(minutes=5),
    )

    _pdf, drawn, _charts, _pages = _render_compare_with_spies(second_saved, first_saved)
    assert drawn.index("Протокол A (ранний)") < drawn.index("Испытуемый: Алиса") < drawn.index("Протокол B (поздний)")

    # При равных tested_at и saved_at порядок определяется по session_code.
    code_first = _make_protocol(
        session_code="SCH-001",
        subject=subject_b,
        measurements=MEASUREMENTS_B,
        total_duration_ms=105000,
        total_errors=2,
        tested_at=same_time,
        saved_at=same_time,
    )
    _pdf2, drawn2, _charts2, _pages2 = _render_compare_with_spies(first_saved, code_first)
    assert drawn2.index("Протокол A (ранний)") < drawn2.index("Испытуемый: Борис") < drawn2.index("Протокол B (поздний)")


def test_generate_compare_protocol_report_wraps_long_names_and_page_breaks_before_chart() -> None:
    subject_a = _make_subject("SUBJ-longa", "А" * 255)
    subject_b = _make_subject("SUBJ-longb", "Б" * 255)
    proto_a = _make_protocol(
        session_code="SCH-longa",
        subject=subject_a,
        measurements=MEASUREMENTS_A,
        total_duration_ms=125000,
        total_errors=4,
        tested_at=datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc),
    )
    proto_b = _make_protocol(
        session_code="SCH-longb",
        subject=subject_b,
        measurements=MEASUREMENTS_B,
        total_duration_ms=105000,
        total_errors=2,
        tested_at=datetime(2026, 12, 2, 10, 0, 0, tzinfo=timezone.utc),
        conditions=ALT_CONDITIONS,
    )

    pdf_bytes, drawn, chart_calls, _show_page_count = _render_compare_with_spies(proto_a, proto_b)
    assert pdf_bytes.startswith(b"%PDF")
    assert len(chart_calls) == 2
    assert len([s for s in drawn if "А" * 10 in s]) >= 2
    assert len([s for s in drawn if "Б" * 10 in s]) >= 2

    # Синтетически длинные имена выталкивают позицию y ниже порога margin + 66 мм и включают перенос страницы перед графиком.
    overflow_a = _make_protocol(
        session_code="SCH-ovfa",
        subject=_make_subject("SUBJ-ovfa", "А" * 600),
        measurements=MEASUREMENTS_A,
        total_duration_ms=125000,
        total_errors=4,
        tested_at=datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc),
    )
    overflow_b = _make_protocol(
        session_code="SCH-ovfb",
        subject=_make_subject("SUBJ-ovfb", "Б" * 600),
        measurements=MEASUREMENTS_B,
        total_duration_ms=105000,
        total_errors=2,
        tested_at=datetime(2026, 12, 2, 10, 0, 0, tzinfo=timezone.utc),
        conditions=ALT_CONDITIONS,
    )

    ovf_pdf, _ovf_drawn, ovf_charts, ovf_pages = _render_compare_with_spies(overflow_a, overflow_b)
    assert ovf_pdf.startswith(b"%PDF")
    assert len(ovf_charts) == 2
    assert ovf_pages >= 2


def test_admin_compare_report_endpoint_returns_pdf_for_two_patients(client: TestClient) -> None:
    patient_a = _create_patient_in_db("cmp_patient_a", "Иванов Иван")
    patient_b = _create_patient_in_db("cmp_patient_b", "Петров Пётр")
    earlier = _create_saved_protocol_in_db(
        patient_a,
        "SCH-cmp-early",
        tested_at=datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc),
        measurements=MEASUREMENTS_A,
    )
    later = _create_saved_protocol_in_db(
        patient_b,
        "SCH-cmp-later",
        tested_at=datetime(2026, 12, 2, 10, 0, 0, tzinfo=timezone.utc),
        measurements=MEASUREMENTS_B,
    )
    _login(client, settings.ADMIN_USERNAME, settings.ADMIN_PASSWORD)

    resp = client.get(
        "/api/admin/protocols/compare/report",
        params={"session_a": later.session_code, "session_b": earlier.session_code},
    )

    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    disposition = resp.headers["content-disposition"]
    assert "attachment" in disposition
    assert f'filename="compare_{earlier.protocol_code}_{later.protocol_code}.pdf"' in disposition
    assert "filename*=UTF-8''" in disposition
    assert resp.headers["cache-control"] == "no-store"
    assert resp.content.startswith(b"%PDF")


def test_admin_compare_report_rejects_same_session_with_422(client: TestClient) -> None:
    patient = _create_patient_in_db("cmp_same", "Пациент")
    protocol = _create_saved_protocol_in_db(
        patient,
        "SCH-cmp-same",
        tested_at=datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc),
    )
    _login(client, settings.ADMIN_USERNAME, settings.ADMIN_PASSWORD)

    resp = client.get(
        "/api/admin/protocols/compare/report",
        params={"session_a": protocol.session_code, "session_b": f" {protocol.session_code} "},
    )

    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_admin_compare_report_endpoint_unauthenticated(client: TestClient) -> None:
    resp = client.get(
        "/api/admin/protocols/compare/report",
        params={"session_a": "SCH-a", "session_b": "SCH-b"},
    )

    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "UNAUTHENTICATED"


def test_admin_compare_report_endpoint_forbidden_for_patient(client: TestClient) -> None:
    patient = _create_patient_in_db("cmp_forbidden", "Пациент")
    proto_a = _create_saved_protocol_in_db(
        patient,
        "SCH-cmp-f1",
        tested_at=datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc),
    )
    proto_b = _create_saved_protocol_in_db(
        patient,
        "SCH-cmp-f2",
        tested_at=datetime(2026, 12, 2, 10, 0, 0, tzinfo=timezone.utc),
    )
    _login(client, "cmp_forbidden")

    resp = client.get(
        "/api/admin/protocols/compare/report",
        params={"session_a": proto_a.session_code, "session_b": proto_b.session_code},
    )

    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"


def test_admin_compare_report_endpoint_not_found_and_rejects_demo(client: TestClient) -> None:
    patient = _create_patient_in_db("cmp_real", "Реальный пациент")
    demo_subject = _create_patient_in_db("cmp_demo", "Демо пациент", is_demo=True)
    real_proto = _create_saved_protocol_in_db(
        patient,
        "SCH-cmp-real",
        tested_at=datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc),
    )
    demo_proto = _create_saved_protocol_in_db(
        demo_subject,
        "SCH-cmp-demo",
        tested_at=datetime(2026, 12, 2, 10, 0, 0, tzinfo=timezone.utc),
    )
    _login(client, settings.ADMIN_USERNAME, settings.ADMIN_PASSWORD)

    missing_resp = client.get(
        "/api/admin/protocols/compare/report",
        params={"session_a": real_proto.session_code, "session_b": "SCH-nonexistent"},
    )
    assert missing_resp.status_code == 404
    assert missing_resp.json()["error"]["code"] == "PROTOCOL_NOT_FOUND"

    demo_resp = client.get(
        "/api/admin/protocols/compare/report",
        params={"session_a": real_proto.session_code, "session_b": demo_proto.session_code},
    )
    assert demo_resp.status_code == 404
    assert demo_resp.json()["error"]["code"] == "PROTOCOL_NOT_FOUND"


def test_compare_report_aborted_vs_completed_does_not_mark_totals_better(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    aborted = _make_protocol(
        session_code="SCH-abort-cmp",
        subject=Subject(
            subject_code="SUBJ-ab",
            display_name="Прерванный пациент",
            is_demo=False,
            is_archived=False,
        ),
        tested_at=datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc),
        measurements=[],
        total_duration_ms=0,
        total_errors=0,
        indices={"available": False, "er": None, "vr": None, "pu": None, "reason": "Прерван"},
    )
    aborted.status = "aborted"
    completed = _make_protocol(
        session_code="SCH-done-cmp",
        subject=Subject(
            subject_code="SUBJ-ok",
            display_name="Завершённый пациент",
            is_demo=False,
            is_archived=False,
        ),
        tested_at=datetime(2026, 12, 2, 10, 0, 0, tzinfo=timezone.utc),
        measurements=MEASUREMENTS_A,
        total_duration_ms=117600,
        total_errors=4,
    )

    drawn_strings: list[str] = []
    original_draw = services_module.pdf_canvas.Canvas.drawString

    def spy_draw(self, x, y, text, *args, **kwargs):
        drawn_strings.append(str(text))
        return original_draw(self, x, y, text, *args, **kwargs)

    monkeypatch.setattr(services_module.pdf_canvas.Canvas, "drawString", spy_draw)

    pdf = services_module.generate_compare_protocol_report(aborted, completed)
    assert pdf.startswith(b"%PDF")
    assert any("Статус: Прерван | Прерван:" in s for s in drawn_strings)
    assert not any("0.00 с [лучше]" in s for s in drawn_strings)
    assert not any("0 [лучше]" in s for s in drawn_strings)
