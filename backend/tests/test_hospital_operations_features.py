import os
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

_TEST_DB = Path(__file__).resolve().parent.parent / "test_ops_features.db"
if _TEST_DB.exists():
    _TEST_DB.unlink()
os.environ["DATABASE_URL"] = "sqlite:///./test_ops_features.db"
os.environ["SQLITE_DEV_PATH"] = "./test_ops_features.db"

from fastapi.testclient import TestClient
import pytest

from app.config import get_settings
from app.database.connection import Base, SessionLocal, engine
from app.database.seed import ensure_extended_operations_seed, ensure_patient_portal_seed, seed_database
from app.main import app
from app.services.staff_availability import get_hospital_tz


@pytest.fixture(scope="module")
def client():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db, get_settings().resolved_upload_dir)
        ensure_patient_portal_seed(db)
        ensure_extended_operations_seed(db)
    finally:
        db.close()
    with TestClient(app) as c:
        yield c
    engine.dispose()
    if _TEST_DB.exists():
        _TEST_DB.unlink()


def hdr(client: TestClient, username: str) -> dict:
    res = client.post("/api/auth/login", json={"identifier": username, "password": "Password@123"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_1_and_5_lab_staff_filtering_report_upload_secure_access_and_doctor_release(client: TestClient):
    adm = hdr(client, "admin")
    doc = hdr(client, "dr.sharma")
    other_doc = hdr(client, "dr.kulkarni")
    lab = hdr(client, "lab.verma")
    nurse = hdr(client, "nurse.patel")
    pat = hdr(client, "patient.ramesh")

    # Feature 5: Eligible lab staff list excludes Nurses/Doctors/Admins
    elig = client.get("/api/laboratory/eligible-staff", headers=doc)
    assert elig.status_code == 200
    elig_list = elig.json()
    assert len(elig_list) >= 1
    assert any(s["staff_code"] == "STF-007" for s in elig_list)
    assert all("nurse" not in s["designation"].lower() and "cardiologist" not in s["designation"].lower() for s in elig_list)

    # Assigning a Nurse (STF-004) to a lab order must be rejected by backend
    all_staff = client.get("/api/staff", headers=adm).json()["staff"]
    nurse_staff = next(s for s in all_staff if s["staff_code"] == "STF-004")
    bad_order = client.post(
        "/api/laboratory",
        headers=doc,
        json={"patient_id": 1, "test_name": "Cardiac Biomarkers", "test_category": "Biochemistry", "assigned_technician_id": nurse_staff["id"]},
    )
    assert bad_order.status_code == 400

    # Doctor creates lab order assigned to eligible lab technician
    lab_staff_id = elig_list[0]["id"]
    order_res = client.post(
        "/api/laboratory",
        headers=doc,
        json={"patient_id": 1, "visit_id": 1, "test_name": "HS-Troponin I", "test_category": "Biochemistry", "priority": "urgent", "assigned_technician_id": lab_staff_id},
    )
    assert order_res.status_code == 200, order_res.text
    oid = order_res.json()["id"]
    ocode = order_res.json()["order_code"]

    # Lab technician received notification on assignment
    lab_notifs = client.get("/api/notifications", headers=lab).json()
    assert any(ocode in n["title"] for n in lab_notifs)

    # Reject unsupported file extension / invalid magic bytes
    bad_upload = client.post(
        f"/api/laboratory/{oid}/upload-report",
        headers=lab,
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
    )
    assert bad_upload.status_code == 400

    # Doctor/Nurse/Patient cannot upload reports
    assert client.post(
        f"/api/laboratory/{oid}/upload-report",
        headers=doc,
        files={"file": ("r.pdf", b"%PDF-1.4 sample", "application/pdf")},
    ).status_code == 403

    # Feature 1: Lab Technician uploads valid PDF report
    up = client.post(
        f"/api/laboratory/{oid}/upload-report",
        headers=lab,
        data={"result_summary": "Troponin normal", "findings": "Within reference limits"},
        files={"file": ("hs_troponin.pdf", b"%PDF-1.4 valid report bytes", "application/pdf")},
    )
    assert up.status_code == 200, up.text
    rid = up.json()["id"]
    assert up.json()["report_status"] == "report_uploaded"

    # Doctor was notified, Patient was NOT notified yet and CANNOT download yet
    doc_notifs = client.get("/api/notifications", headers=doc).json()
    assert any(ocode in n["title"] and "Uploaded" in n["title"] for n in doc_notifs)
    pat_notifs_before = client.get("/api/notifications/my", headers=pat).json()
    assert all(ocode not in n["title"] for n in pat_notifs_before)
    assert client.get(f"/api/laboratory/results/{rid}/report-file", headers=pat).status_code == 403

    # Unrelated doctor & nurse blocked from viewing report file
    assert client.get(f"/api/laboratory/results/{rid}/report-file", headers=other_doc).status_code == 403
    assert client.get(f"/api/laboratory/results/{rid}/report-file", headers=nurse).status_code == 403

    # Doctor moves to Under Doctor Review -> Verifies -> Releases to Patient
    assert client.post(f"/api/laboratory/results/{rid}/review", headers=doc).status_code == 200
    assert client.post(f"/api/laboratory/results/{rid}/verify", headers=doc).status_code == 200
    # Lab staff / Admin cannot release patient reports (Doctor-only release!)
    assert client.post(f"/api/laboratory/results/{rid}/release", headers=lab).status_code == 403
    assert client.post(f"/api/laboratory/results/{rid}/release", headers=adm).status_code == 403

    rel = client.post(f"/api/laboratory/results/{rid}/release", headers=doc)
    assert rel.status_code == 200
    assert rel.json()["report_status"] == "released"

    # Now Patient IS notified and CAN securely download the PDF report
    pat_notifs_after = client.get("/api/notifications/my", headers=pat).json()
    assert any(ocode in n["title"] and "Released" in n["title"] for n in pat_notifs_after)
    dl = client.get(f"/api/laboratory/results/{rid}/report-file", headers=pat)
    assert dl.status_code == 200
    assert dl.content.startswith(b"%PDF-1.4")


def test_2_discharge_doctor_approval_only_and_bed_release_after_completion(client: TestClient):
    adm = hdr(client, "admin")
    doc = hdr(client, "dr.sharma")
    nurse = hdr(client, "nurse.patel")

    # Ensure Visit 1 (Ramesh, occupied bed ICU-01) has no open blockers from earlier test besides doctor approval
    cands_before = client.get("/api/discharge/candidates", headers=adm).json()["candidates"]
    v1 = next(c for c in cands_before if c["visit_id"] == 1)
    assert v1["ready_for_discharge"] is False
    assert v1["doctor_approved"] is False

    # Nurse/Admin cannot approve clinical discharge
    assert client.post("/api/discharge/1/approve", headers=adm, json={}).status_code == 403
    assert client.post("/api/discharge/1/approve", headers=nurse, json={}).status_code == 403
    # Admin/Nurse cannot finalize discharge before Doctor approves
    assert client.post("/api/discharge", headers=adm, json={"visit_id": 1, "discharge_summary": "Premature discharge"}).status_code == 403

    # Nurse requests doctor approval -> Discharge Approval Pending
    req = client.post("/api/discharge/1/request-approval", headers=nurse)
    assert req.status_code == 200
    assert req.json()["discharge_status"] == "discharge_approval_pending"

    # Authorized Doctor approves -> Ready for Discharge (bed MUST still be occupied!)
    app_res = client.post("/api/discharge/1/approve", headers=doc, json={"notes": "Cardiac markers stable"})
    assert app_res.status_code == 200
    assert app_res.json()["discharge_status"] == "ready_for_discharge"
    beds_mid = client.get("/api/beds", headers=adm).json()
    icu01_mid = next(b for b in beds_mid if b["bed_number"] == "ICU-01")
    assert icu01_mid["status"] == "occupied"

    # Process -> Discharge Processing -> Complete Discharge (releases bed only now)
    proc = client.post("/api/discharge/1/process", headers=nurse)
    assert proc.status_code == 200
    assert proc.json()["discharge_status"] == "discharge_processing"

    fin = client.post(
        "/api/discharge",
        headers=adm,
        json={"visit_id": 1, "discharge_summary": "Completed cardiac care & cleared.", "follow_up_days": 7, "cleaning_cleared": True},
    )
    assert fin.status_code == 200
    beds_after = client.get("/api/beds", headers=adm).json()
    icu01_after = next(b for b in beds_after if b["bed_number"] == "ICU-01")
    assert icu01_after["status"] == "available"


def test_3_and_4_shift_availability_overlaps_and_nurse_only_tasks(client: TestClient):
    adm = hdr(client, "admin")
    nurse = hdr(client, "nurse.patel")
    tz = get_hospital_tz()

    # Add a fresh dedicated Nurse (STF-new) with zero shifts/tasks to cleanly test 11:00 -> 14:30 -> 16:30
    st = client.post(
        "/api/staff",
        headers=adm,
        json={"full_name": "Shift Test Nurse", "designation": "Staff Nurse", "role_name": "Nurse", "phone": "9810099111"},
    )
    assert st.status_code == 200, st.text
    nurse_id = st.json()["id"]
    target_day = date.today() + timedelta(days=3)

    # Schedule 14:00 - 16:00 shift
    sh = client.post(
        "/api/staff/shifts",
        headers=adm,
        json={"staff_id": nurse_id, "shift_date": str(target_day), "shift_type": "custom", "start_time": "14:00", "end_time": "16:00"},
    )
    assert sh.status_code == 200, sh.text

    # Overlapping shift (15:00 - 17:00) on same date MUST be rejected (409)
    overlap = client.post(
        "/api/staff/shifts",
        headers=adm,
        json={"staff_id": nurse_id, "shift_date": str(target_day), "shift_type": "custom", "start_time": "15:00", "end_time": "17:00"},
    )
    assert overlap.status_code == 409

    # Before shift (11:00 AM) -> Scheduled / Upcoming
    t_1100 = datetime.combine(target_day, datetime.min.time(), tzinfo=tz).replace(hour=11, minute=0).isoformat()
    s_1100 = next(x for x in client.get("/api/staff/availability", headers=adm, params={"reference_time": t_1100}).json()["staff"] if x["id"] == nurse_id)
    assert s_1100["effective_status"] == "scheduled_upcoming"

    # During shift (14:30 PM) -> On Shift (conflicting_shift=True)
    t_1430 = datetime.combine(target_day, datetime.min.time(), tzinfo=tz).replace(hour=14, minute=30).isoformat()
    s_1430 = next(x for x in client.get("/api/staff/availability", headers=adm, params={"reference_time": t_1430}).json()["staff"] if x["id"] == nurse_id)
    assert s_1430["effective_status"] == "on_shift"
    assert s_1430["conflicting_shift"] is True

    # After shift (16:30 PM) with no active tasks -> Available
    t_1630 = datetime.combine(target_day, datetime.min.time(), tzinfo=tz).replace(hour=16, minute=30).isoformat()
    s_1630 = next(x for x in client.get("/api/staff/availability", headers=adm, params={"reference_time": t_1630}).json()["staff"] if x["id"] == nurse_id)
    assert s_1630["effective_status"] == "available"

    # Feature 4: Nursing Nurses endpoint excludes Lab Staff/Doctors; assigning Lab Staff rejected
    nurses_only = client.get("/api/nursing/nurses", headers=nurse).json()
    assert any(n["id"] == nurse_id for n in nurses_only)
    assert all("lab" not in n["designation"].lower() and "cardiologist" not in n["designation"].lower() for n in nurses_only)

    lab_staff = next(x for x in client.get("/api/laboratory/eligible-staff", headers=adm).json())
    assert client.post("/api/nursing", headers=nurse, json={"patient_id": 2, "assigned_nurse_id": lab_staff["id"], "task_title": "Invalid assign"}).status_code == 400

    # Assign open task to Shift Test Nurse -> even after 16:30 shift ends, stays Unavailable due to open assignment!
    nt = client.post(
        "/api/nursing",
        headers=nurse,
        json={"patient_id": 2, "assigned_nurse_id": nurse_id, "task_title": "Post-op BP Check", "priority": "urgent"},
    )
    assert nt.status_code == 200
    s_1630_busy = next(x for x in client.get("/api/staff/availability", headers=adm, params={"reference_time": t_1630}).json()["staff"] if x["id"] == nurse_id)
    assert s_1630_busy["effective_status"] == "unavailable"


def test_6_confirm_priority_notifies_patient_dedup_and_failure_resilience(client: TestClient):
    adm = hdr(client, "admin")
    nurse = hdr(client, "nurse.patel")
    pat = hdr(client, "patient.ramesh")

    # Record a fresh triage for Patient 1 / Visit 1
    tr = client.post(
        "/api/triage",
        headers=nurse,
        json={"visit_id": 1, "blood_pressure": "150/92", "heart_rate": 98, "spo2": 95, "observations": "Confidential clinical observation note", "staff_priority": "urgent"},
    )
    assert tr.status_code == 200
    tid = tr.json()["id"]

    # Simulate notification delivery exception -> Priority confirmation MUST still persist cleanly!
    with patch("app.api.routes.triage.create_patient_notification", side_effect=RuntimeError("Simulated notification failure")):
        conf = client.post(f"/api/triage/{tid}/confirm", headers=adm, json={"staff_priority": "urgent"})
        assert conf.status_code == 200
        assert conf.json()["patient_notified"] is False

    # Safe idempotent retry succeeds now & patient gets notification without clinical observations leaked
    retry = client.post(f"/api/triage/{tid}/notify-patient", headers=adm)
    assert retry.status_code == 200
    # Second retry / duplicate does NOT duplicate notification
    assert client.post(f"/api/triage/{tid}/notify-patient", headers=adm).status_code == 200

    pat_feed = client.get("/api/notifications/my", headers=pat).json()
    matching = [n for n in pat_feed if n.get("source_module") == "triage_priority" and f"TRIAGE-{tid}-" in (n.get("reference_id") or "")]
    assert len(matching) == 1
    assert "Urgent" in matching[0]["message"]
    assert "Confidential clinical observation" not in matching[0]["message"]


def test_7_shift_dedup_present_absent_dashboard_sync_and_unique_email_enforcement(client: TestClient):
    adm = hdr(client, "admin")

    # 1. GET /api/staff returns unique staff_id rows in shifts (no duplicate names in Shift Schedule)
    staff_data = client.get("/api/staff", headers=adm).json()
    shift_staff_ids = [sh["staff_id"] for sh in staff_data["shifts"]]
    assert len(shift_staff_ids) == len(set(shift_staff_ids))

    # 2. Marking a Present shift Absent decreases Dashboard available_staff by 1 and flips Staff Directory to Unavailable; marking Present restores both
    target_shift = next(sh for sh in staff_data["shifts"] if sh["attendance_status"] == "present")
    dash_before = client.get("/api/dashboard/summary", headers=adm).json()["summary"]["available_staff"]

    assert client.patch(
        f"/api/staff/shifts/{target_shift['id']}",
        headers=adm,
        json={"attendance_status": "absent"},
    ).status_code == 200
    staff_after_absent = client.get("/api/staff", headers=adm).json()["staff"]
    row_absent = next(s for s in staff_after_absent if s["id"] == target_shift["staff_id"])
    assert row_absent["effective_label"] == "Unavailable"
    dash_absent = client.get("/api/dashboard/summary", headers=adm).json()["summary"]["available_staff"]
    assert dash_absent == dash_before - 1

    assert client.patch(
        f"/api/staff/shifts/{target_shift['id']}",
        headers=adm,
        json={"attendance_status": "present"},
    ).status_code == 200
    staff_after_present = client.get("/api/staff", headers=adm).json()["staff"]
    row_present = next(s for s in staff_after_present if s["id"] == target_shift["staff_id"])
    assert row_present["effective_label"] == "Available"
    dash_present = client.get("/api/dashboard/summary", headers=adm).json()["summary"]["available_staff"]
    assert dash_present == dash_before

    # 3. Duplicate email rejection (case-insensitive) across patient & staff registration
    dup_pat = client.post(
        "/api/auth/register-patient",
        json={
            "full_name": "Duplicate Email Test",
            "username": "patient.dupemail",
            "email": "SHARMA@MEDIOPS.LOCAL",
            "password": "Password@123",
            "confirm_password": "Password@123",
            "age": 30,
            "gender": "Female",
            "blood_group": "O+",
            "contact_number": "9876543299",
            "address": "Pune",
        },
    )
    assert dup_pat.status_code == 400

    # Unique patient email succeeds once, then second registration (patient or staff) with same email fails
    ok_pat = client.post(
        "/api/auth/register-patient",
        json={
            "full_name": "Unique Email Patient",
            "username": "patient.uniqueemail",
            "email": "unique1@mediops.local",
            "password": "Password@123",
            "confirm_password": "Password@123",
            "age": 28,
            "gender": "Male",
            "blood_group": "A+",
            "contact_number": "9876543297",
            "address": "Mumbai",
        },
    )
    assert ok_pat.status_code == 200
    assert client.post(
        "/api/auth/register-patient",
        json={
            "full_name": "Second Same Email",
            "username": "patient.uniqueemail2",
            "email": "UNIQUE1@MEDIOPS.LOCAL",
            "password": "Password@123",
            "confirm_password": "Password@123",
            "age": 29,
            "gender": "Female",
            "blood_group": "B+",
            "contact_number": "9876543296",
            "address": "Delhi",
        },
    ).status_code == 400

    # Staff without user account email (stf-005@mediops.local) also blocked for patient/staff registration
    dup_stf_email = client.post(
        "/api/auth/register-staff",
        json={
            "requested_role": "Nurse",
            "full_name": "Dup Staff Email",
            "username": "nurse.dupemail",
            "email": "STF-005@mediops.local",
            "password": "Password@123",
            "confirm_password": "Password@123",
            "contact_number": "9876543298",
        },
    )
    assert dup_stf_email.status_code == 400

