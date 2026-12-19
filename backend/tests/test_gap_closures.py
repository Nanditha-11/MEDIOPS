import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

_TEST_DB = Path(__file__).resolve().parent.parent / "test_gaps.db"
if _TEST_DB.exists():
    _TEST_DB.unlink()
os.environ["DATABASE_URL"] = "sqlite:///./test_gaps.db"
os.environ["SQLITE_DEV_PATH"] = "./test_gaps.db"

from fastapi.testclient import TestClient
import pytest

from app.config import get_settings
from app.database.connection import Base, SessionLocal, engine
from app.database.seed import ensure_extended_operations_seed, ensure_patient_portal_seed, seed_database
from app.main import app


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


def test_supervisor_monitor_triage_integration_and_full_execution(client: TestClient):
    mgr = hdr(client, "manager.nair")
    adm = hdr(client, "admin")

    # Emergency workflow includes Triage Support Agent inside LangGraph timeline
    wf = client.post(
        "/api/supervisor/emergency-bed-workflow",
        headers=mgr,
        json={"patient_id": 1, "visit_id": 1, "preferred_ward_type": "ICU", "required_specialty": "Cardiology", "urgency_note": "Gap verification"},
    )
    assert wf.status_code == 200, wf.text
    steps = [s["step"] for s in wf.json()["timeline"]]
    assert "Triage Support Agent" in steps
    assert "Bed Allocation Agent" in steps
    assert "Doctor Assignment Agent" in steps
    assert "Staff Scheduling Agent" in steps

    # Continuous monitor manual sweep & status
    mon = client.post("/api/supervisor/monitor/run-once", headers=adm)
    assert mon.status_code == 200
    assert mon.json()["cycles_run"] >= 1
    assert client.get("/api/supervisor/monitor/status", headers=mgr).status_code == 200

    # Approve emergency workflow executes bed + doctor + supporting nursing task
    ov = client.get("/api/supervisor/overview", headers=mgr).json()
    pending_id = next(a["id"] for a in ov["approvals"] if a["status"] == "pending" and a["action_type"] == "allocate_emergency_bed")
    app_res = client.post(f"/api/supervisor/approvals/{pending_id}/approve", headers=mgr, json={"reviewer_notes": "Execute full plan"})
    assert app_res.status_code == 200
    assert any("nurse support" in act.lower() for act in app_res.json()["executed"])


def test_staff_replacement_workload_doctor_eligibility_and_triage_routing(client: TestClient):
    adm = hdr(client, "admin")
    nurse = hdr(client, "nurse.patel")
    kulkarni = hdr(client, "dr.kulkarni")

    # Mark a shift absent -> AI suggestions provide replacement candidate -> apply replacement
    staff_data = client.get("/api/staff", headers=adm).json()
    shift = staff_data["shifts"][0]
    shift_id = shift["id"]
    orig_staff_id = shift["staff_id"]
    assert client.patch(f"/api/staff/shifts/{shift_id}", headers=adm, json={"attendance_status": "absent"}).status_code == 200

    sug = client.get("/api/staff/suggestions", headers=adm).json()
    assert "workload" in sug

    busy_ids = {
        sh["staff_id"]
        for sh in staff_data["shifts"]
        if sh["shift_date"] == shift["shift_date"] and sh["attendance_status"] != "absent"
    }
    rep_staff = next(s for s in staff_data["staff"] if s["id"] not in busy_ids)
    rep_res = client.post(
        f"/api/staff/shifts/{shift_id}/replace",
        headers=adm,
        json={"replacement_staff_id": rep_staff["id"], "reason": "Coverage fill"},
    )
    assert rep_res.status_code == 200
    # Restore original staff availability after replacement test
    assert client.patch(f"/api/staff/{orig_staff_id}/availability", headers=adm, json={"availability_status": "on_duty"}).status_code == 200

    # Workload redistribution across eligible Nurses
    nurses_list = client.get("/api/nursing/nurses", headers=nurse).json()
    from_nurse = nurses_list[0]
    to_nurse = nurses_list[1]
    t1 = client.post("/api/nursing", headers=nurse, json={"patient_id": 1, "assigned_nurse_id": from_nurse["id"], "task_title": "Vitals Q2H"})
    assert t1.status_code == 200
    tid = t1.json()["id"]
    assert client.patch(
        f"/api/nursing/{tid}",
        headers=nurse,
        json={"status": "in_progress", "vital_bp": "122/78", "vital_hr": 76, "vital_spo2": 98, "intake_output_ml": "500/420"},
    ).status_code == 200
    red = client.post("/api/staff/workload/redistribute", headers=adm, json={"from_staff_id": from_nurse["id"], "to_staff_id": to_nurse["id"], "max_tasks": 2})
    assert red.status_code == 200
    assert red.json()["reassigned_count"] >= 1

    # Doctor eligibility validation: off_duty rejected, duplicate rejected
    assert client.patch("/api/doctors/4/availability", headers=adm, json={"availability_status": "off_duty"}).status_code == 200
    assert (
        client.post("/api/doctors/assignments", headers=adm, json={"visit_id": 1, "doctor_id": 4, "assignment_reason": "Test off duty"}).status_code
        == 400
    )
    assert client.patch("/api/doctors/4/availability", headers=adm, json={"availability_status": "available"}).status_code == 200
    # Duplicate active DOC-101 on visit 1 rejected with 409
    assert (
        client.post("/api/doctors/assignments", headers=adm, json={"visit_id": 1, "doctor_id": 1, "assignment_reason": "Duplicate"}).status_code
        == 409
    )

    # Confirming triage automatically creates DepartmentRouting suggestion (visit 3 has pending triage id=2, assigned to dr.kulkarni)
    conf = client.post("/api/triage/2/confirm", headers=kulkarni, json={"staff_priority": "urgent"})
    assert conf.status_code == 200
    assert conf.json()["recommended_department"] is not None


def test_intake_documents_bed_cleaning_lab_scheduling_pharmacy_and_support_modules(client: TestClient):
    adm = hdr(client, "admin")
    nurse = hdr(client, "nurse.patel")
    lab = hdr(client, "lab.verma")
    pharma = hdr(client, "pharma.iyer")
    rec = hdr(client, "reception.rao")
    kulkarni = hdr(client, "dr.kulkarni")

    # 1. Patient Intake Document upload + versioning + access restriction
    up1 = client.post(
        "/api/patients/1/documents",
        headers=adm,
        data={"title": "ECG Summary", "category": "Lab Report", "visit_id": "1"},
        files={"file": ("ecg.txt", b"Sample ECG waveform report v1", "text/plain")},
    )
    assert up1.status_code == 200
    assert up1.json()["version"] == 1
    up2 = client.post(
        "/api/patients/1/documents",
        headers=adm,
        data={"title": "ECG Summary", "category": "Lab Report", "visit_id": "1"},
        files={"file": ("ecg2.txt", b"Updated ECG report v2", "text/plain")},
    )
    assert up2.status_code == 200
    assert up2.json()["version"] == 2
    assert client.get("/api/patients/1/documents", headers=kulkarni).status_code == 403
    doc_id = up2.json()["id"]
    dl = client.get(f"/api/patients/documents/{doc_id}/download", headers=adm)
    assert dl.status_code == 200
    assert b"Updated ECG report v2" in dl.content

    # 2. Bed cleaning & clearance mandatory verification
    beds = client.get("/api/beds", headers=adm).json()
    occ_bed = next(b for b in beds if b["bed_number"] == "EMG-01")
    rel = client.post(f"/api/beds/{occ_bed['id']}/release", headers=nurse)
    assert rel.status_code == 200
    assert rel.json()["cleaning_status"] == "cleaning_required"
    # Allocation blocked until cleaning cleared
    assert client.post("/api/beds/allocate", headers=nurse, json={"bed_id": occ_bed["id"], "patient_id": 1}).status_code == 400
    assert client.post(f"/api/beds/{occ_bed['id']}/clear-cleaning", headers=nurse).status_code == 200
    assert client.post("/api/beds/allocate", headers=nurse, json={"bed_id": occ_bed["id"], "patient_id": 1}).status_code == 200

    # 3. Diagnostic technician + equipment scheduling + conflict + verification
    lo = client.post("/api/laboratory", headers=adm, json={"patient_id": 1, "test_name": "CBC", "test_category": "Hematology"})
    oid = lo.json()["id"]
    lo2 = client.post("/api/laboratory", headers=adm, json={"patient_id": 1, "test_name": "Electrolytes", "test_category": "Biochemistry"})
    oid2 = lo2.json()["id"]
    staff_id = client.get("/api/laboratory/eligible-staff", headers=adm).json()[0]["id"]
    eq_id = client.get("/api/equipment", headers=adm).json()["equipment"][0]["id"]
    slot = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    assert client.post(f"/api/laboratory/{oid}/assign", headers=lab, json={"technician_id": staff_id, "equipment_id": eq_id, "scheduled_slot": slot}).status_code == 200
    assert client.post(f"/api/laboratory/{oid2}/assign", headers=lab, json={"technician_id": staff_id, "equipment_id": eq_id, "scheduled_slot": slot}).status_code == 409
    res_rec = client.post(f"/api/laboratory/{oid}/results", headers=lab, json={"result_summary": "WBC normal"})
    assert res_rec.status_code == 200
    assert client.post(f"/api/laboratory/results/{res_rec.json()['id']}/verify", headers=adm).status_code == 200

    # 4. Pharmacy batch reconciliation
    batch_id = client.get("/api/pharmacy", headers=pharma).json()["medicines"][0]["batches"][0]["id"]
    rec_res = client.post("/api/pharmacy/reconcile", headers=pharma, json={"batch_id": batch_id, "physical_quantity": 25, "reason": "Cycle count"})
    assert rec_res.status_code == 200
    assert rec_res.json()["physical_quantity"] == 25

    # 5. Blood bank donation + cross-match, Equipment maintenance resolve, Procurement, Complaint escalate, Ambulance telemetry, Billing claim, Reminders, Reports, Audit
    bd = client.post("/api/blood-bank/donations", headers=lab, json={"blood_group": "O+", "donor_name": "Donor One", "donor_phone": "9876543210", "units": 2})
    assert bd.status_code == 200
    assert client.post(f"/api/blood-bank/donations/{bd.json()['id']}/cross-match", headers=lab, json={"patient_id": 1}).status_code == 200

    assert client.patch(f"/api/equipment/{eq_id}/status", headers=adm, json={"status": "faulty", "issue_description": "Sensor error"}).status_code == 200
    maint_id = client.get("/api/equipment", headers=adm).json()["maintenance_records"][0]["id"]
    assert client.patch(f"/api/equipment/maintenance/{maint_id}", headers=adm, json={"status": "resolved", "resolution_notes": "Sensor replaced"}).status_code == 200

    po = client.post("/api/procurement", headers=adm, json={"supplier_name": "MedTech", "vendor_phone": "9811122233", "item_category": "Equipment", "item_summary": "Syringes", "estimated_cost": 1500})
    assert po.status_code == 200
    assert client.patch(f"/api/procurement/{po.json()['id']}", headers=adm, json={"status": "received", "received_quantity": 100}).status_code == 200

    cmp_res = client.post("/api/complaints", headers=rec, json={"subject": "Ward AC", "description": "Cooling slow in ward", "severity": "urgent"})
    assert cmp_res.status_code == 200
    assert client.post(f"/api/complaints/{cmp_res.json()['id']}/escalate", headers=adm).status_code == 200

    amb_id = client.get("/api/ambulance", headers=adm).json()["fleet"][0]["id"]
    assert client.patch(f"/api/ambulance/fleet/{amb_id}/telemetry", headers=adm, json={"current_location": "NH-48 Highway", "latitude": "18.5204", "longitude": "73.8567", "eta_minutes": 12}).status_code == 200

    bill = client.post("/api/billing", headers=rec, json={"patient_id": 1, "line_items": [{"description": "ICU Bed", "quantity": 1, "unit_price": 2000}], "insurance_covered": 500, "insurance_provider": "Star Health"})
    assert bill.status_code == 200
    assert client.patch(f"/api/billing/{bill.json()['id']}/insurance-claim", headers=rec, json={"insurance_claim_status": "approved", "insurance_claim_id": "CLM-101"}).status_code == 200

    assert client.post("/api/follow-ups/send-due-reminders", headers=adm).status_code == 200
    assert client.get("/api/reports/export/diagnostics", headers=adm).status_code == 200
    assert client.get("/api/reports/export/staff", headers=adm).status_code == 200
    assert client.get("/api/system/audit-logs", headers=adm, params={"action": "PHARMACY_RECONCILED"}).status_code == 200


def test_department_patient_registration_auto_assigns_doctor_and_updates_lists(client: TestClient):
    adm = hdr(client, "admin")
    sharma = hdr(client, "dr.sharma")
    kulkarni = hdr(client, "dr.kulkarni")

    depts = client.get("/api/system/departments", headers=adm).json()
    cardio = next(d for d in depts if d["name"] == "Cardiology")

    # Register patient with Cardiology (heart issue) -> auto-assigns Cardiology doctor (Dr. Ananya Sharma)
    reg = client.post(
        "/api/patients",
        headers=adm,
        json={
            "full_name": "Cardiac Test Patient",
            "age": 54,
            "gender": "Male",
            "contact_number": "9876501234",
            "address": "22 Heart Care Avenue",
            "department_id": cardio["id"],
            "visit_type": "outpatient",
            "chief_complaint": "Chest discomfort and palpitations",
        },
    )
    assert reg.status_code == 200, reg.text
    body = reg.json()
    assert body["department_name"] == "Cardiology"
    assert body["assigned_doctor_name"] == "Dr. Ananya Sharma"
    pid = body["id"]

    # Immediately appears in Cardiology doctor's Patients list, Doctors list, Assignments list, and Routing
    sharma_patients = client.get("/api/patients", headers=sharma).json()
    assert any(p["id"] == pid and p["latest_department"] == "Cardiology" for p in sharma_patients)

    sharma_doc_row = client.get("/api/doctors", headers=sharma).json()[0]
    assert any(ap["patient_id"] == pid for ap in sharma_doc_row["assigned_patients"])

    sharma_assignments = client.get("/api/doctors/assignments", headers=sharma).json()
    assert any(a["patient_id"] == pid for a in sharma_assignments)

    # Strict isolation: Emergency doctor (Dr. Kulkarni) still does NOT see Cardiology patient
    kulkarni_patients = client.get("/api/patients", headers=kulkarni).json()
    assert all(p["id"] != pid for p in kulkarni_patients)

    # Register another Cardiology patient WITHOUT typing chief_complaint -> Visit + DoctorAssignment still created
    reg2 = client.post(
        "/api/patients",
        headers=adm,
        json={
            "full_name": "Silent Complaint Cardiac Patient",
            "age": 49,
            "gender": "Female",
            "contact_number": "9876504321",
            "address": "45 Lake View",
            "department_id": cardio["id"],
            "visit_type": "outpatient",
        },
    )
    assert reg2.status_code == 200, reg2.text
    assert reg2.json()["assigned_doctor_name"] == "Dr. Ananya Sharma"
    pid2 = reg2.json()["id"]
    sharma_patients_2 = client.get("/api/patients", headers=sharma).json()
    assert any(p["id"] == pid2 for p in sharma_patients_2)


def test_flagged_lab_report_notifies_and_logs_in_patient_complaints(client: TestClient):
    adm = hdr(client, "admin")
    lab = hdr(client, "lab.verma")
    pat = hdr(client, "patient.ramesh")

    lo = client.post("/api/laboratory", headers=adm, json={"patient_id": 1, "test_name": "Echocardiogram", "test_category": "Cardiology", "priority": "urgent"})
    assert lo.status_code == 200
    oid = lo.json()["id"]
    ocode = lo.json()["order_code"]

    # Flag Delay -> creates Admin/Manager/Patient notifications + open PatientComplaint
    flag_res = client.patch(f"/api/laboratory/{oid}/status", headers=lab, json={"status": "delayed"})
    assert flag_res.status_code == 200, flag_res.text
    cmp_code = flag_res.json()["complaint_code"]
    assert cmp_code is not None

    complaints = client.get("/api/complaints", headers=adm).json()
    target_cmp = next(c for c in complaints if c["complaint_code"] == cmp_code)
    assert target_cmp["status"] == "open"
    assert ocode in target_cmp["subject"]

    adm_notifs = client.get("/api/notifications", headers=adm).json()
    assert any(ocode in n["title"] for n in adm_notifs)

    pat_notifs = client.get("/api/notifications/my", headers=pat).json()
    assert any(ocode in n["title"] for n in pat_notifs)

    # Admin resolves complaint -> notifies patient
    res = client.patch(f"/api/complaints/{target_cmp['id']}", headers=adm, json={"status": "resolved", "resolution_notes": "Report prioritized & completed"})
    assert res.status_code == 200
    pat_notifs_after = client.get("/api/notifications/my", headers=pat).json()
    assert any(cmp_code in n["title"] and "Resolved" in n["title"] for n in pat_notifs_after)

    # Patient flags report directly -> Admin notification & complaint created
    pat_cmp = client.post("/api/complaints", headers=pat, json={"subject": "Report Query: Troponin-I", "description": "Need clarification on reference range.", "severity": "urgent"})
    assert pat_cmp.status_code == 200
    pat_cmp_code = pat_cmp.json()["complaint_code"]
    adm_notifs_after = client.get("/api/notifications", headers=adm).json()
    assert any(pat_cmp_code in n["title"] for n in adm_notifs_after)
