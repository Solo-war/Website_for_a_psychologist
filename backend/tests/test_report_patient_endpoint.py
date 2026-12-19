from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient

import app.db as db_module
from app.models import SavedProtocol, Subject, TestSession, User
from app.security import hash_password


def _create_patient_in_db(username: str, display_name: str = "Пациент") -> Subject:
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


def _login(client: TestClient, username: str, password: str = "Pass1234") -> None:
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200


def _create_saved_protocol_for_subject(subject: Subject, session_code: str = "SCH-report1") -> str:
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
            ],
            total_duration_ms=46450,
            total_errors=1,
            indices={"available": False, "er": None, "vr": None, "pu": None, "reason": "N/A"},
            tested_at=datetime.now(timezone.utc),
        )
        db.add(protocol)
        db.commit()
        return session_code


def test_patient_report_endpoint_returns_pdf(client: TestClient) -> None:
    subject = _create_patient_in_db("report_patient_ep")
    session_code = _create_saved_protocol_for_subject(subject)
    _login(client, "report_patient_ep")

    resp = client.get(f"/api/protocols/{session_code}/report")

    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert "attachment" in resp.headers["content-disposition"]
    assert "report_" in resp.headers["content-disposition"]
    assert resp.headers["cache-control"] == "no-store"
    assert resp.content.startswith(b"%PDF")


def test_patient_report_endpoint_unauthenticated(client: TestClient) -> None:
    resp = client.get("/api/protocols/SCH-report1/report")

    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "UNAUTHENTICATED"


def test_patient_report_endpoint_forbidden_for_other_patient(client: TestClient) -> None:
    owner = _create_patient_in_db("report_owner_ep")
    _create_patient_in_db("report_other_ep")
    session_code = _create_saved_protocol_for_subject(owner, session_code="SCH-report2")
    _login(client, "report_other_ep")

    resp = client.get(f"/api/protocols/{session_code}/report")

    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"


def test_patient_report_endpoint_not_found(client: TestClient) -> None:
    _create_patient_in_db("report_patient_nf")
    _login(client, "report_patient_nf")

    resp = client.get("/api/protocols/SCH-nonexistent/report")

    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "PROTOCOL_NOT_FOUND"
