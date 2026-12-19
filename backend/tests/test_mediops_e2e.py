import os
from pathlib import Path
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

_TEST_DB = Path(__file__).resolve().parent.parent / "test_mediops.db"
if _TEST_DB.exists():
    _TEST_DB.unlink()
os.environ["DATABASE_URL"] = "sqlite:///./test_mediops.db"
os.environ["SQLITE_DEV_PATH"] = "./test_mediops.db"

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import inspect

from app.main import app
from app.database.connection import Base, engine, SessionLocal
from app.database.seed import seed_database
from app.config import get_settings


@pytest.fixture(scope="module")
def client():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db, get_settings().resolved_upload_dir)
    finally:
        db.close()
    with TestClient(app) as c:
        yield c
    engine.dispose()
    if _TEST_DB.exists():
        _TEST_DB.unlink()


def login_as(client: TestClient, username: str, password: str = "Password@123") -> dict:
    res = client.post("/api/auth/login", json={"identifier": username, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_all_31_tables_created(client: TestClient):
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    expected = {
        "users", "roles", "patients", "visits", "patient_intake", "triage_records",
        "departments", "staff", "doctors", "staff_shifts", "doctor_assignments",
        "appointments", "wards", "beds", "bed_allocations", "diagnostic_orders",
        "diagnostic_results", "medicines", "medicine_batches", "pharmacy_transactions",
        "ambulances", "ambulance_requests", "discharge_records", "billing_records",
        "knowledge_documents", "document_chunks", "ai_generated_documents",
        "human_approvals", "agent_runs", "notifications", "audit_logs",
    }
    missing = expected - tables
    assert not missing, f"Missing tables: {missing}"


def test_health_and_rbac_enforcement(client: TestClient):
    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    # Unauthenticated blocked
    assert client.get("/api/patients").status_code == 401

    # Pharmacist cannot access patients or AI Supervisor
    pharma_hdr = login_as(client, "pharma.iyer")
    assert client.get("/api/patients", headers=pharma_hdr).status_code == 403
    assert client.get("/api/supervisor/overview", headers=pharma_hdr).status_code == 403
    assert client.get("/api/pharmacy", headers=pharma_hdr).status_code == 200

    # Receptionist cannot access triage or lab orders
    rec_hdr = login_as(client, "reception.rao")
    assert client.get("/api/triage", headers=rec_hdr).status_code == 403
    assert client.get("/api/patients", headers=rec_hdr).status_code == 200


def test_patient_triage_doctor_bed_appointment_workflow(client: TestClient):
    rec_hdr = login_as(client, "reception.rao")
    nurse_hdr = login_as(client, "nurse.patel")
    doc_hdr = login_as(client, "dr.sharma")

    # 1. Register patient + initial visit
    p_res = client.post(
        "/api/patients",
        headers=rec_hdr,
        json={
            "full_name": "Test Patient Demo",
            "age": 45,
            "gender": "Female",
            "blood_group": "A+",
            "contact_number": "9900011111",
            "address": "101 Test Street",
            "visit_type": "emergency",
            "chief_complaint": "Severe dizziness",
        },
    )
    assert p_res.status_code == 200, p_res.text
    pid = p_res.json()["id"]
    vid = p_res.json()["visit_id"]

    # 2. Record triage & confirm by doctor
    t_res = client.post(
        "/api/triage",
        headers=nurse_hdr,
        json={
            "visit_id": vid,
            "blood_pressure": "140/90",
            "heart_rate": 102,
            "spo2": 96,
            "observations": "Patient reports acute dizziness",
            "staff_priority": "urgent",
        },
    )
    assert t_res.status_code == 200
    tid = t_res.json()["id"]
    # Assign visit to Dr. Sharma (DOC-101) so strict doctor-wise triage access is authorized
    assign_res = client.post(
        "/api/doctors/assignments",
        headers=nurse_hdr,
        json={"visit_id": vid, "doctor_id": 1, "assignment_reason": "Acute dizziness triage"},
    )
    assert assign_res.status_code == 200
    assert client.post(f"/api/triage/{tid}/confirm", headers=doc_hdr, json={}).status_code == 200

    # 3. Appointment conflict detection
    slot = (datetime.now(timezone.utc) + timedelta(days=2)).replace(hour=10, minute=0, second=0, microsecond=0)
    a1 = client.post(
        "/api/appointments",
        headers=rec_hdr,
        json={"patient_id": pid, "doctor_id": 1, "scheduled_at": slot.isoformat(), "duration_minutes": 30, "reason": "Follow-up"},
    )
    assert a1.status_code == 200
    a2 = client.post(
        "/api/appointments",
        headers=rec_hdr,
        json={"patient_id": pid, "doctor_id": 1, "scheduled_at": slot.isoformat(), "duration_minutes": 30, "reason": "Conflict test"},
    )
    assert a2.status_code == 409
    assert len(a2.json()["detail"]["suggested_slots"]) > 0


def test_lab_pharmacy_ambulance_staff_billing(client: TestClient):
    admin_hdr = login_as(client, "admin")
    lab_hdr = login_as(client, "lab.verma")
    pharma_hdr = login_as(client, "pharma.iyer")
    rec_hdr = login_as(client, "reception.rao")

    # Lab order + result
    lo = client.post(
        "/api/laboratory",
        headers=admin_hdr,
        json={"patient_id": 1, "test_name": "Lipid Profile", "test_category": "Biochemistry", "priority": "normal"},
    )
    assert lo.status_code == 200
    oid = lo.json()["id"]
    lr = client.post(
        f"/api/laboratory/{oid}/results",
        headers=lab_hdr,
        json={"result_summary": "Normal range"},
    )
    assert lr.status_code == 200

    # Pharmacy transaction
    inv = client.get("/api/pharmacy", headers=pharma_hdr).json()
    first_batch_id = inv["medicines"][0]["batches"][0]["id"]
    tx = client.post(
        "/api/pharmacy/transactions",
        headers=pharma_hdr,
        json={"batch_id": first_batch_id, "transaction_type": "stock_out", "quantity": 2, "reference_note": "Unit test"},
    )
    assert tx.status_code == 200

    # Billing validation
    bill = client.post(
        "/api/billing",
        headers=rec_hdr,
        json={
            "patient_id": 1,
            "line_items": [{"description": "Consultation", "quantity": 1, "unit_price": 1000}],
            "tax_rate_percent": 5,
            "insurance_covered": 500,
        },
    )
    assert bill.status_code == 200
    assert bill.json()["total_amount"] == 550.0


def test_rag_knowledge_search_and_ai_docs(client: TestClient):
    doc_hdr = login_as(client, "dr.sharma")
    rag = client.post(
        "/api/knowledge/search",
        headers=doc_hdr,
        json={"query": "emergency bed overflow protocol"},
    )
    assert rag.status_code == 200, rag.text
    assert len(rag.json()["sources"]) > 0

    ai_doc = client.post(
        "/api/ai-docs/generate",
        headers=doc_hdr,
        json={"doc_type": "operational_summary"},
    )
    assert ai_doc.status_code == 200
    doc_id = ai_doc.json()["id"]
    rev = client.post(f"/api/ai-docs/{doc_id}/review", headers=doc_hdr, json={"approval_status": "approved"})
    assert rev.status_code == 200


def test_langgraph_supervisor_emergency_bed_and_human_approval(client: TestClient):
    doc_hdr = login_as(client, "dr.sharma")
    mgr_hdr = login_as(client, "manager.nair")

    # Check available beds count before workflow
    beds_before = client.get("/api/beds", headers=mgr_hdr).json()
    avail_before = sum(1 for b in beds_before if b["status"] == "available")

    # Trigger LangGraph Supervisor Emergency Bed Workflow
    wf = client.post(
        "/api/supervisor/emergency-bed-workflow",
        headers=doc_hdr,
        json={
            "patient_id": 5,
            "preferred_ward_type": "ICU",
            "required_specialty": "Cardiology",
            "urgency_note": "Emergency cardiac observation required",
        },
    )
    assert wf.status_code == 200, wf.text
    wf_data = wf.json()
    assert wf_data["status"] == "awaiting_approval"
    assert len(wf_data["timeline"]) >= 5

    # Verify bed has NOT been mutated before human approval!
    beds_mid = client.get("/api/beds", headers=mgr_hdr).json()
    assert sum(1 for b in beds_mid if b["status"] == "available") == avail_before

    # Approve plan
    ov = client.get("/api/supervisor/overview", headers=mgr_hdr).json()
    pending = [a for a in ov["approvals"] if a["status"] == "pending"]
    assert len(pending) > 0
    approval_id = pending[0]["id"]

    app_res = client.post(
        f"/api/supervisor/approvals/{approval_id}/approve",
        headers=mgr_hdr,
        json={"reviewer_notes": "Approved for ICU bed placement"},
    )
    assert app_res.status_code == 200, app_res.text

    # Verify bed IS now occupied after approval
    beds_after = client.get("/api/beds", headers=mgr_hdr).json()
    avail_after = sum(1 for b in beds_after if b["status"] == "available")
    assert avail_after == avail_before - 1

    # Also test full operational scan and reports
    scan = client.post("/api/supervisor/operational-scan", headers=mgr_hdr)
    assert scan.status_code == 200
    assert scan.json()["status"] == "completed"

    rep = client.get("/api/reports/summary", headers=mgr_hdr)
    assert rep.status_code == 200


def test_all_7_role_logins_staff_shifts_ambulance_and_reject_flow(client: TestClient):
    for uname in [
        "admin", "dr.sharma", "nurse.patel", "reception.rao",
        "pharma.iyer", "lab.verma", "manager.nair",
    ]:
        hdr = login_as(client, uname)
        me = client.get("/api/auth/me", headers=hdr)
        assert me.status_code == 200

    mgr_hdr = login_as(client, "manager.nair")
    admin_hdr = login_as(client, "admin")

    # Staff shift scheduling + duplicate conflict detection
    future_day = str(date.today() + timedelta(days=5))
    sh1 = client.post(
        "/api/staff/shifts",
        headers=mgr_hdr,
        json={"staff_id": 1, "shift_date": future_day, "shift_type": "night"},
    )
    assert sh1.status_code == 200
    sh2 = client.post(
        "/api/staff/shifts",
        headers=mgr_hdr,
        json={"staff_id": 1, "shift_date": future_day, "shift_type": "night"},
    )
    assert sh2.status_code == 409

    # Ambulance request + completion
    amb_req = client.post(
        "/api/ambulance/requests",
        headers=admin_hdr,
        json={"pickup_location": "Sector 9 Highway", "priority": "emergency"},
    )
    assert amb_req.status_code == 200
    req_id = amb_req.json()["id"]
    assert client.patch(f"/api/ambulance/requests/{req_id}", headers=admin_hdr, json={"status": "completed"}).status_code == 200

    # Reject AI Supervisor workflow -> ensure zero bed count change
    beds_before = sum(1 for b in client.get("/api/beds", headers=mgr_hdr).json() if b["status"] == "available")
    wf = client.post(
        "/api/supervisor/emergency-bed-workflow",
        headers=mgr_hdr,
        json={"patient_id": 2, "preferred_ward_type": "ICU", "required_specialty": "General Medicine"},
    )
    assert wf.status_code == 200
    ov = client.get("/api/supervisor/overview", headers=mgr_hdr).json()
    pending_id = next(a["id"] for a in ov["approvals"] if a["status"] == "pending")
    rej = client.post(
        f"/api/supervisor/approvals/{pending_id}/reject",
        headers=mgr_hdr,
        json={"reviewer_notes": "Patient stabilized in current ward"},
    )
    assert rej.status_code == 200
    beds_after = sum(1 for b in client.get("/api/beds", headers=mgr_hdr).json() if b["status"] == "available")
    assert beds_after == beds_before


def test_patient_portal_login_and_isolation(client: TestClient):
    pat_hdr = login_as(client, "patient.ramesh")
    me = client.get("/api/auth/me", headers=pat_hdr)
    assert me.status_code == 200
    assert me.json()["role"] == "Patient"

    # Patient can read their own complete record
    rec = client.get("/api/patient-portal/my-record", headers=pat_hdr)
    assert rec.status_code == 200, rec.text
    data = rec.json()
    assert data["patient"]["patient_code"] == "PAT-2026-001"
    assert len(data["visits"]) >= 1
    assert len(data["visits"][0]["consulted_doctors"]) >= 1
    assert data["visits"][0]["bed_allocation"]["bed_number"] == "ICU-01"
    assert len(data["tests"]) >= 1
    assert len(data["medicines"]) >= 1
    assert len(data["bills"]) >= 1

    # Patient CANNOT access staff/admin/other patient endpoints
    assert client.get("/api/patients", headers=pat_hdr).status_code == 403
    assert client.get("/api/supervisor/overview", headers=pat_hdr).status_code == 403
    assert client.get("/api/billing", headers=pat_hdr).status_code == 403
    assert client.get("/api/pharmacy", headers=pat_hdr).status_code == 403


def test_patient_self_registration(client: TestClient):
    reg = client.post(
        "/api/auth/register-patient",
        json={
            "full_name": "Kavya Menon Demo",
            "username": "patient.kavya",
            "email": "kavya@mediops.local",
            "password": "Password@123",
            "confirm_password": "Password@123",
            "age": 29,
            "gender": "Female",
            "blood_group": "B+",
            "contact_number": "9876543210",
            "address": "42 Park Avenue, Chennai",
        },
    )
    assert reg.status_code == 200, reg.text
    token = reg.json()["access_token"]
    assert reg.json()["user"]["role"] == "Patient"

    rec = client.get("/api/patient-portal/my-record", headers={"Authorization": f"Bearer {token}"})
    assert rec.status_code == 200
    assert rec.json()["patient"]["full_name"] == "Kavya Menon Demo"


def test_doctor_wise_restriction_emergency_access_and_extended_modules(client: TestClient):
    sharma_hdr = login_as(client, "dr.sharma")
    kulkarni_hdr = login_as(client, "dr.kulkarni")
    admin_hdr = login_as(client, "admin")
    mgr_hdr = login_as(client, "manager.nair")

    # Strict Doctor-Wise Isolation: Dr. Sharma is assigned to PAT-2026-001 (id=1); Dr. Kulkarni is NOT.
    assert client.get("/api/v1/patients/1", headers=sharma_hdr).status_code == 200
    assert client.get("/api/v1/patients/1", headers=kulkarni_hdr).status_code == 403

    # Controlled Emergency Break-Glass Access with Justification
    emg = client.post(
        "/api/v1/patients/1/emergency-access",
        headers=kulkarni_hdr,
        json={"justification": "Emergency cardiac cover while Dr. Sharma in OT"},
    )
    assert emg.status_code == 200
    assert emg.json()["audit_logged"] is True

    # Department Routing Suggest & Confirm
    rt = client.post("/api/v1/department-routing/suggest", headers=admin_hdr, json={"visit_id": 1})
    assert rt.status_code == 200
    rt_id = rt.json()["id"]
    assert client.post(f"/api/v1/department-routing/{rt_id}/confirm", headers=admin_hdr, json={"confirmed_department_id": 2}).status_code == 200

    # Dynamic Re-Planning + Approval + Neo4j Graph Sync
    rp = client.post(
        "/api/v1/supervisor/replan",
        headers=mgr_hdr,
        json={"event_type": "icu_full", "description": "ICU capacity full during cardiac intake"},
    )
    assert rp.status_code == 200
    assert rp.json()["status"] == "awaiting_approval"
    ov = client.get("/api/v1/supervisor/overview", headers=mgr_hdr).json()
    pending_replan = next(a["id"] for a in ov["approvals"] if a["status"] == "pending" and a["action_type"] == "dynamic_replan")
    assert client.post(f"/api/v1/supervisor/approvals/{pending_replan}/approve", headers=mgr_hdr, json={}).status_code == 200

    graph = client.get("/api/v1/supervisor/graph", headers=mgr_hdr)
    assert graph.status_code == 200
    assert graph.json()["summary"]["total_nodes"] > 0

    # Supporting Operations APIs: OPD Queue, Nursing, Consents, Blood Bank, Equipment, OT, Procurement, Complaints
    assert client.post("/api/v1/opd-queue", headers=admin_hdr, json={"patient_id": 1, "priority": "routine"}).status_code == 200
    assert client.post("/api/v1/nursing", headers=admin_hdr, json={"patient_id": 1, "task_title": "Check vitals"}).status_code == 200
    assert client.post("/api/v1/consents", headers=admin_hdr, json={"patient_id": 1, "consent_type": "Treatment", "scope_details": "Standard inpatient care", "signed_by": "Patient"}).status_code == 200
    assert client.get("/api/v1/blood-bank", headers=admin_hdr).status_code == 200
    assert client.get("/api/v1/equipment", headers=admin_hdr).status_code == 200
    assert client.get("/api/v1/operation-theatre", headers=admin_hdr).status_code == 200
    assert client.post("/api/v1/procurement", headers=admin_hdr, json={"supplier_name": "MedSupply Co", "item_category": "Medicine", "item_summary": "Saline 500mL", "estimated_cost": 5000}).status_code == 200
    assert client.post("/api/v1/complaints", headers=admin_hdr, json={"subject": "Delay", "description": "Lab delay feedback", "severity": "normal"}).status_code == 200

    # Discharge + Follow-up + Patient Feedback
    # Dr. Sharma cannot discharge Dr. Menon's patient (visit_id=2), only her own assigned patient (visit_id=4)
    assert client.post(
        "/api/v1/discharge",
        headers=sharma_hdr,
        json={"visit_id": 2, "discharge_summary": "Unauthorized cross-doctor attempt", "follow_up_days": 7},
    ).status_code == 403
    d_res = client.post(
        "/api/v1/discharge",
        headers=sharma_hdr,
        json={"visit_id": 4, "discharge_summary": "Recovered and stable for home care", "follow_up_days": 7},
    )
    assert d_res.status_code == 200
    pat_hdr = login_as(client, "patient.ramesh")
    assert client.post("/api/v1/patient-feedback", headers=pat_hdr, json={"rating": 5, "comments": "Excellent doctors and staff"}).status_code == 200


def test_phone_number_ten_digit_validation(client: TestClient):
    rec_hdr = login_as(client, "reception.rao")
    mgr_hdr = login_as(client, "manager.nair")

    # 1. Self-registration rejects non-10-digit phones
    for bad_phone in ["12345", "98765abcde", "99988877766", "+91-98765-43210"]:
        bad_reg = client.post(
            "/api/auth/register-patient",
            json={
                "full_name": "Invalid Phone User",
                "username": "bad.phone.user",
                "email": "badphone@mediops.local",
                "password": "Password@123",
                "confirm_password": "Password@123",
                "age": 30,
                "gender": "Male",
                "contact_number": bad_phone,
                "address": "10 Main Rd",
            },
        )
        assert bad_reg.status_code == 422, f"Expected 422 for {bad_phone}, got {bad_reg.status_code}"

    # 2. Patient create rejects bad primary or emergency phone and accepts clean 10-digit phone
    bad_pat = client.post(
        "/api/patients",
        headers=rec_hdr,
        json={
            "full_name": "Bad Phone Patient",
            "age": 40,
            "gender": "Female",
            "contact_number": "98765",
            "address": "12 Oak St",
        },
    )
    assert bad_pat.status_code == 422

    bad_emg_pat = client.post(
        "/api/patients",
        headers=rec_hdr,
        json={
            "full_name": "Bad Emg Phone Patient",
            "age": 40,
            "gender": "Female",
            "contact_number": "9876501234",
            "emergency_contact_phone": "12345",
            "address": "12 Oak St",
        },
    )
    assert bad_emg_pat.status_code == 422

    ok_pat = client.post(
        "/api/patients",
        headers=rec_hdr,
        json={
            "full_name": "Valid Phone Patient",
            "age": 40,
            "gender": "Female",
            "contact_number": "9876501234",
            "emergency_contact_phone": "9876505678",
            "address": "12 Oak St",
        },
    )
    assert ok_pat.status_code == 200

    # 3. Staff & Ambulance reject non-10-digit phones and accept 10-digit phones
    assert (
        client.post(
            "/api/staff",
            headers=mgr_hdr,
            json={"full_name": "Staff Bad Phone", "designation": "Nurse", "phone": "1234"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/staff",
            headers=mgr_hdr,
            json={"full_name": "Staff Good Phone", "designation": "Nurse", "phone": "9810099887"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/ambulance/fleet",
            headers=mgr_hdr,
            json={"vehicle_number": "MH-12-9999", "ambulance_type": "ALS", "driver_name": "Driver X", "driver_phone": "9999"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/ambulance/fleet",
            headers=mgr_hdr,
            json={"vehicle_number": "MH-12-9999", "ambulance_type": "ALS", "driver_name": "Driver X", "driver_phone": "9850099887"},
        ).status_code
        == 200
    )


def test_strict_single_doctor_isolation_across_modules(client: TestClient):
    sharma_hdr = login_as(client, "dr.sharma")
    admin_hdr = login_as(client, "admin")

    # 1. Doctors directory exposes ONLY self (Dr. Ananya Sharma) to Dr. Sharma
    docs = client.get("/api/doctors", headers=sharma_hdr)
    assert docs.status_code == 200
    doc_list = docs.json()
    assert len(doc_list) == 1
    assert doc_list[0]["doctor_code"] == "DOC-101"
    assert "Ananya Sharma" in doc_list[0]["full_name"]

    # 2. Cannot mutate another doctor's availability; can mutate own
    assert (
        client.patch(
            "/api/doctors/2/availability",
            headers=sharma_hdr,
            json={"availability_status": "off_duty"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            "/api/doctors/1/availability",
            headers=sharma_hdr,
            json={"availability_status": "busy"},
        ).status_code
        == 200
    )
    client.patch("/api/doctors/1/availability", headers=sharma_hdr, json={"availability_status": "available"})

    # 3. Assignments & suggestions never leak other doctors' names
    assigns = client.get("/api/doctors/assignments", headers=sharma_hdr).json()
    assert len(assigns) >= 1
    assert all(a["doctor_id"] == 1 for a in assigns)

    suggestions = client.get("/api/doctors/suggestions", headers=sharma_hdr).json()
    assert all(c["doctor_id"] == 1 for c in suggestions.get("candidates", []))
    if suggestions.get("recommended_doctor"):
        assert suggestions["recommended_doctor"]["doctor_id"] == 1
    assert all("Kulkarni" not in cf and "Menon" not in cf for cf in suggestions.get("conflicts", []))

    # 4. Appointments are strictly scoped to own doctor_id
    slot = (datetime.now(timezone.utc) + timedelta(days=5)).replace(hour=14, minute=0, second=0, microsecond=0)
    assert (
        client.post(
            "/api/appointments",
            headers=sharma_hdr,
            json={"patient_id": 1, "doctor_id": 2, "scheduled_at": slot.isoformat(), "duration_minutes": 30, "reason": "Unauthorized booking"},
        ).status_code
        == 403
    )
    appts = client.get("/api/appointments", headers=sharma_hdr).json()
    assert all(a["doctor_id"] == 1 for a in appts)

    # 5. Lab orders & beds do not expose other doctors' patients or names
    assert (
        client.post(
            "/api/laboratory",
            headers=sharma_hdr,
            json={"patient_id": 1, "ordered_by_doctor_id": 2, "test_name": "ECG", "test_category": "Cardiology"},
        ).status_code
        == 403
    )
    # Place an admin lab order on patient 2 (Dr. Menon's patient) and verify Dr. Sharma cannot see it
    client.post(
        "/api/laboratory",
        headers=admin_hdr,
        json={"patient_id": 2, "ordered_by_doctor_id": 3, "test_name": "Blood Culture", "test_category": "Microbiology"},
    )
    sharma_labs = client.get("/api/laboratory", headers=sharma_hdr).json()
    assert all(o["patient_id"] != 2 for o in sharma_labs)

    beds = client.get("/api/beds", headers=sharma_hdr).json()
    gen_01 = next(b for b in beds if b["bed_number"] == "GEN-01")
    assert gen_01["current_patient_name"] == "Occupied (Restricted)"

    # 6. Dashboard summary is scoped to Dr. Sharma
    dash = client.get("/api/dashboard/summary", headers=sharma_hdr).json()
    assert dash["summary"]["available_doctors"] <= 1
    assert all(act["username"] == "dr.sharma" for act in dash["recent_activities"])


def test_all_doctors_have_isolated_logins_and_new_doctor_gets_login(client: TestClient):
    # All 5 seeded doctors can sign in and see only their own profile
    expected = {
        "dr.sharma": "DOC-101",
        "dr.kulkarni": "DOC-102",
        "dr.menon": "DOC-103",
        "dr.reddy": "DOC-104",
        "dr.gupta": "DOC-105",
    }
    for uname, dcode in expected.items():
        hdr = login_as(client, uname)
        docs = client.get("/api/doctors", headers=hdr).json()
        assert len(docs) == 1, f"{uname} should see only own profile, got {docs}"
        assert docs[0]["doctor_code"] == dcode

    # Newly added doctor automatically gets a Doctor User login
    admin_hdr = login_as(client, "admin")
    created = client.post(
        "/api/doctors",
        headers=admin_hdr,
        json={
            "full_name": "Dr.Vikram Nair",
            "specialization": "Neurology",
            "department_id": 3,
            "qualification": "DM (Neurology)",
            "experience_years": 10,
            "max_active_patients": 8,
            "consultation_fee": 950.0,
        },
    )
    assert created.status_code == 200, created.text
    new_uname = created.json()["username"]
    new_doc_code = created.json()["doctor_code"]
    new_doc_hdr = login_as(client, new_uname)
    own_docs = client.get("/api/doctors", headers=new_doc_hdr).json()
    assert len(own_docs) == 1
    assert own_docs[0]["doctor_code"] == new_doc_code
