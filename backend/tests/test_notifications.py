import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

_TEST_DB = Path(__file__).resolve().parent.parent / "test_notifications.db"
if _TEST_DB.exists():
    _TEST_DB.unlink()
os.environ["DATABASE_URL"] = "sqlite:///./test_notifications.db"
os.environ["SQLITE_DEV_PATH"] = "./test_notifications.db"

from fastapi.testclient import TestClient
import pytest

from app.config import get_settings
from app.database.connection import Base, SessionLocal, engine
from app.database.seed import ensure_patient_portal_seed, seed_database
from app.main import app
from app.models import Notification
from app.services.notification_service import create_patient_notification, sync_due_appointment_reminders


@pytest.fixture(scope="module")
def client():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db, get_settings().resolved_upload_dir)
        ensure_patient_portal_seed(db)
    finally:
        db.close()
    with TestClient(app) as c:
        yield c
    engine.dispose()
    if _TEST_DB.exists():
        _TEST_DB.unlink()


def login_token(client: TestClient, username: str, password: str = "Password@123") -> str:
    res = client.post("/api/auth/login", json={"identifier": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def auth_headers(client: TestClient, username: str) -> dict:
    return {"Authorization": f"Bearer {login_token(client, username)}"}


def test_admin_single_bulk_announcement_and_filters(client: TestClient):
    admin_hdr = auth_headers(client, "admin")

    # Search patients by Patient ID, name, or 10-digit mobile
    by_code = client.get("/api/notifications/admin/patients", headers=admin_hdr, params={"search": "PAT-2026-001"})
    assert by_code.status_code == 200
    assert len(by_code.json()) == 1
    assert by_code.json()[0]["patient_code"] == "PAT-2026-001"

    by_phone = client.get("/api/notifications/admin/patients", headers=admin_hdr, params={"search": "9820010002"})
    assert by_phone.status_code == 200
    assert by_phone.json()[0]["patient_code"] == "PAT-2026-002"

    # 1. Admin sends notification to one patient (PAT-2026-001, id=1)
    s1 = client.post(
        "/api/notifications/send",
        headers=admin_hdr,
        json={
            "patient_id": 1,
            "title": "Cardiology Review Desk",
            "message": "Please bring your ECG printout to Room 204 at 11:00 AM.",
            "notification_type": "Appointment",
            "severity": "normal",
        },
    )
    assert s1.status_code == 200, s1.text
    assert s1.json()["count"] == 1
    n1_id = s1.json()["notification"]["id"]

    # Missing patient returns 404
    missing = client.post(
        "/api/notifications/send",
        headers=admin_hdr,
        json={
            "patient_id": 99999,
            "title": "Missing Patient",
            "message": "Should fail cleanly",
            "notification_type": "General Announcement",
        },
    )
    assert missing.status_code == 404

    # 2. Selected patients receive their respective notifications
    bulk = client.post(
        "/api/notifications/send-bulk",
        headers=admin_hdr,
        json={
            "patient_ids": [1, 2],
            "send_to_all": False,
            "title": "Outpatient Desk Update",
            "message": "OPD wing B registration counters open from 8:00 AM tomorrow.",
            "notification_type": "General Announcement",
            "severity": "normal",
        },
    )
    assert bulk.status_code == 200, bulk.text
    assert bulk.json()["count"] == 2

    # 3. General announcement to ALL patients
    ann = client.post(
        "/api/notifications/send-bulk",
        headers=admin_hdr,
        json={
            "patient_ids": [],
            "send_to_all": True,
            "title": "Hospital Emergency Drill Notice",
            "message": "Routine safety check today 4:00 PM - 4:15 PM. No action needed.",
            "notification_type": "Hospital Emergency",
            "severity": "warning",
        },
    )
    assert ann.status_code == 200, ann.text
    assert ann.json()["count"] >= 5

    # Admin history & category filter + archive & delete
    hist = client.get("/api/notifications/admin", headers=admin_hdr, params={"category": "Hospital Emergency"})
    assert hist.status_code == 200
    assert all(item["notification_type"] == "Hospital Emergency" for item in hist.json())

    assert client.patch(f"/api/notifications/{n1_id}/archive", headers=admin_hdr).status_code == 200
    assert client.delete(f"/api/notifications/{n1_id}", headers=admin_hdr).status_code == 200


def test_patient_inbox_read_unread_isolation_and_rbac(client: TestClient):
    admin_hdr = auth_headers(client, "admin")
    ramesh_hdr = auth_headers(client, "patient.ramesh")
    meenakshi_hdr = auth_headers(client, "patient.meenakshi")

    # Send targeted notifications so each patient has distinct rows
    r_res = client.post(
        "/api/notifications/send",
        headers=admin_hdr,
        json={
            "patient_id": 1,
            "title": "Ramesh Billing Update",
            "message": "Your Star Health claim reference is ready.",
            "notification_type": "Billing",
        },
    )
    assert r_res.status_code == 200
    r_notif_id = r_res.json()["notification"]["id"]

    m_res = client.post(
        "/api/notifications/send",
        headers=admin_hdr,
        json={
            "patient_id": 2,
            "title": "Meenakshi Private Lab Notice",
            "message": "Your private diagnostic summary has been posted.",
            "notification_type": "Diagnostic Report",
        },
    )
    assert m_res.status_code == 200
    m_notif_id = m_res.json()["notification"]["id"]

    # 4 & 5. Patient sees own notifications and accurate unread count after login
    r_list = client.get("/api/notifications/my", headers=ramesh_hdr)
    assert r_list.status_code == 200
    r_items = r_list.json()
    assert any(i["id"] == r_notif_id for i in r_items)
    assert all(i["recipient_patient_id"] == 1 for i in r_items)
    assert all(i["id"] != m_notif_id for i in r_items)

    unread_before = client.get("/api/notifications/unread-count", headers=ramesh_hdr).json()["unread_count"]
    assert unread_before >= 1

    # 6. Patient marks notification as read, then unread, then mark-all-read
    mk_read = client.patch(f"/api/notifications/{r_notif_id}/read", headers=ramesh_hdr)
    assert mk_read.status_code == 200
    assert mk_read.json()["notification"]["is_read"] is True
    assert mk_read.json()["notification"]["read_at"] is not None

    unread_after = client.get("/api/notifications/unread-count", headers=ramesh_hdr).json()["unread_count"]
    assert unread_after == unread_before - 1

    mk_unread = client.patch(f"/api/notifications/{r_notif_id}/unread", headers=ramesh_hdr)
    assert mk_unread.status_code == 200
    assert mk_unread.json()["notification"]["is_read"] is False

    mk_all = client.patch("/api/notifications/mark-all-read", headers=ramesh_hdr)
    assert mk_all.status_code == 200
    assert client.get("/api/notifications/unread-count", headers=ramesh_hdr).json()["unread_count"] == 0

    # 7. Patient CANNOT access, mark read/unread, or delete another patient's notification
    assert client.patch(f"/api/notifications/{m_notif_id}/read", headers=ramesh_hdr).status_code == 403
    assert client.patch(f"/api/notifications/{m_notif_id}/unread", headers=ramesh_hdr).status_code == 403
    assert client.delete(f"/api/notifications/{m_notif_id}", headers=ramesh_hdr).status_code == 403

    # Verify Meenakshi still sees her own unread notification untouched
    m_list = client.get("/api/notifications/my", headers=meenakshi_hdr).json()
    m_item = next(i for i in m_list if i["id"] == m_notif_id)
    assert m_item["is_read"] is False

    # 8. Unauthorized staff & patients CANNOT send notifications or view admin outbox
    for unauth_user in ["patient.ramesh", "lab.verma", "pharma.iyer", "dr.sharma", "nurse.patel", "reception.rao"]:
        hdr = auth_headers(client, unauth_user)
        assert (
            client.post(
                "/api/notifications/send",
                headers=hdr,
                json={"patient_id": 1, "title": "Forbidden", "message": "No permission", "notification_type": "Billing"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/notifications/send-bulk",
                headers=hdr,
                json={"send_to_all": True, "title": "Forbidden", "message": "No permission", "notification_type": "General Announcement"},
            ).status_code
            == 403
        )
        assert client.get("/api/notifications/admin", headers=hdr).status_code == 403


def test_automatic_workflow_notifications_dedup_and_websocket(client: TestClient):
    admin_hdr = auth_headers(client, "admin")
    rec_hdr = auth_headers(client, "reception.rao")
    lab_hdr = auth_headers(client, "lab.verma")
    sharma_hdr = auth_headers(client, "dr.sharma")
    ramesh_hdr = auth_headers(client, "patient.ramesh")

    # Self-registration creates welcome internal notification
    reg = client.post(
        "/api/auth/register-patient",
        json={
            "full_name": "Ananya Iyer Demo",
            "username": "patient.ananya",
            "email": "ananya.p@mediops.local",
            "password": "Password@123",
            "confirm_password": "Password@123",
            "age": 31,
            "gender": "Female",
            "blood_group": "O+",
            "contact_number": "9876511223",
            "address": "14 Residency Rd, Bengaluru",
        },
    )
    assert reg.status_code == 200, reg.text
    new_pat_hdr = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    new_pat_notifs = client.get("/api/notifications/my", headers=new_pat_hdr).json()
    assert any(n["source_module"] == "patient_registration" for n in new_pat_notifs)

    # 9. Automatic Appointment, Reminder, Lab Report, Bed Allocation, Billing Payment, Discharge & Follow-up
    soon_slot = datetime.now(timezone.utc) + timedelta(hours=3)
    appt = client.post(
        "/api/appointments",
        headers=rec_hdr,
        json={
            "patient_id": 1,
            "doctor_id": 1,
            "scheduled_at": soon_slot.isoformat(),
            "duration_minutes": 30,
            "reason": "Cardiac ECG Review",
        },
    )
    assert appt.status_code == 200, appt.text
    appt_code = appt.json()["appointment_code"]

    # Lab result available -> patient notification
    lo = client.post(
        "/api/laboratory",
        headers=admin_hdr,
        json={"patient_id": 1, "test_name": "Troponin-I", "test_category": "Biochemistry", "priority": "urgent"},
    )
    assert lo.status_code == 200
    oid = lo.json()["id"]
    assert client.post(f"/api/laboratory/{oid}/results", headers=lab_hdr, json={"result_summary": "Negative"}).status_code == 200

    # Bed allocation -> patient notification (use SUR-01 id=12 or find an available bed)
    beds = client.get("/api/beds", headers=admin_hdr).json()
    free_bed = next(b for b in beds if b["status"] == "available")
    assert (
        client.post(
            "/api/beds/allocate",
            headers=admin_hdr,
            json={"bed_id": free_bed["id"], "patient_id": 1, "notes": "Auto notification test"},
        ).status_code
        == 200
    )

    # Billing created + paid -> patient notification
    bill = client.post(
        "/api/billing",
        headers=rec_hdr,
        json={
            "patient_id": 1,
            "line_items": [{"description": "Cardiology Consultation", "quantity": 1, "unit_price": 800.0}],
            "tax_rate_percent": 0,
            "insurance_covered": 0,
        },
    )
    assert bill.status_code == 200
    bill_id = bill.json()["id"]
    assert (
        client.patch(
            f"/api/billing/{bill_id}/payment",
            headers=rec_hdr,
            json={"payment_status": "paid"},
        ).status_code
        == 200
    )

    # Discharge + follow-up -> patient notifications (visit_id=4 assigned to Dr. Sharma -> patient_id=4 Fatima)
    assert (
        client.post(
            "/api/discharge",
            headers=sharma_hdr,
            json={"visit_id": 4, "discharge_summary": "BP stabilized for home monitoring", "follow_up_days": 5},
        ).status_code
        == 200
    )

    # Check Ramesh's feed triggers appointment reminder for the 3-hour slot + includes all automated events
    r_feed = client.get("/api/notifications/my", headers=ramesh_hdr).json()
    modules = {n["source_module"] for n in r_feed}
    assert "appointment" in modules
    assert "appointment_reminder" in modules
    assert "laboratory" in modules
    assert "bed_allocation" in modules
    assert "billing" in modules

    # 10. Duplicate notifications are prevented
    db = SessionLocal()
    try:
        before_rem = (
            db.query(Notification)
            .filter(
                Notification.recipient_patient_id == 1,
                Notification.source_module == "appointment_reminder",
                Notification.reference_id == appt_code,
            )
            .count()
        )
        sync_due_appointment_reminders(db, patient_id=1)
        after_rem = (
            db.query(Notification)
            .filter(
                Notification.recipient_patient_id == 1,
                Notification.source_module == "appointment_reminder",
                Notification.reference_id == appt_code,
            )
            .count()
        )
        assert before_rem == 1 and after_rem == 1

        create_patient_notification(
            db,
            patient_id=1,
            notification_type="Billing",
            title="Duplicate Guard Check",
            message="First message",
            source_module="billing_dedup_test",
            reference_id="DEDUP-001",
            deduplicate=True,
        )
        create_patient_notification(
            db,
            patient_id=1,
            notification_type="Billing",
            title="Duplicate Guard Check",
            message="Second duplicate message",
            source_module="billing_dedup_test",
            reference_id="DEDUP-001",
            deduplicate=True,
        )
        db.commit()
        dedup_cnt = (
            db.query(Notification)
            .filter(
                Notification.recipient_patient_id == 1,
                Notification.source_module == "billing_dedup_test",
                Notification.reference_id == "DEDUP-001",
            )
            .count()
        )
        assert dedup_cnt == 1
    finally:
        db.close()

    # Real-time WebSocket connection check
    ramesh_tok = login_token(client, "patient.ramesh")
    with client.websocket_connect(f"/api/ws/notifications?token={ramesh_tok}") as ws:
        hello = ws.receive_json()
        assert hello["event"] == "connected"
        ws.send_text("ping")
        pong = ws.receive_json()
        assert pong["event"] == "pong"
