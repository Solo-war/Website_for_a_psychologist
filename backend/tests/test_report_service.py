from __future__ import annotations

from datetime import datetime, timezone

import pytest

import app.db as db_module
from app.models import SavedProtocol, Subject, TestSession, User
from app.security import hash_password
from app.services import generate_protocol_report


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
    with db_module.SessionLocal() as db:
        session = TestSession(
            session_code=session_code,
            subject_id=subject.id,
            status="completed",
            mode="standard_5x5",
            conditions={
                "mode": "standard_5x5",
                "table_count": 5,
                "grid_size": 5,
                "font_size": "medium",
                "contrast": "standard",
                "show_timer": True,
                "sound_on_error": False,
            },
            started_at=datetime.now(timezone.utc),
            finished_at=datetime.now(timezone.utc),
        )
        db.add(session)
        db.flush()
        protocol = SavedProtocol(
            protocol_code=f"PRT-{session_code[4:]}",
            session_id=session.id,
            session_code=session_code,
            subject_id=subject.id,
            status="completed",
            conditions={
                "mode": "standard_5x5",
                "table_count": 5,
                "grid_size": 5,
                "font_size": "medium",
                "contrast": "standard",
                "show_timer": True,
                "sound_on_error": False,
            },
            measurements=[
                {"table_number": 1, "duration_ms": 24350, "errors_count": 1},
                {"table_number": 2, "duration_ms": 22100, "errors_count": 0},
                {"table_number": 3, "duration_ms": 25800, "errors_count": 2},
                {"table_number": 4, "duration_ms": 23400, "errors_count": 0},
                {"table_number": 5, "duration_ms": 21950, "errors_count": 1},
            ],
            total_duration_ms=117650,
            total_errors=4,
            indices={"available": True, "er": 23.53, "vr": 1.03, "pu": 1.10, "reason": None},
            tested_at=datetime.now(timezone.utc),
        )
        db.add(protocol)
        db.commit()
        db.refresh(protocol)
        return protocol


def test_generate_protocol_report_returns_pdf_bytes(client):
    subject = _create_subject_in_db("report_patient")
    protocol = _create_saved_protocol_in_db(subject)

    result = generate_protocol_report(db_module.SessionLocal(), protocol.session_code, subject)

    assert isinstance(result, bytes)
    assert result.startswith(b"%PDF")


def test_generate_protocol_report_wrong_subject_raises(client):
    subject = _create_subject_in_db("report_patient_owner")
    other = _create_subject_in_db("report_patient_other")
    protocol = _create_saved_protocol_in_db(subject, session_code="SCH-owner")

    with pytest.raises(Exception) as exc_info:
        generate_protocol_report(db_module.SessionLocal(), protocol.session_code, other)

    assert exc_info.value.status_code == 403
