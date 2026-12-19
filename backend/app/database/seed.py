from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.core.permissions import ALL_ROLES, RoleName
from app.models import (
    Role, User, Department, Staff, Doctor, StaffShift, Patient, Visit,
    PatientIntake, TriageRecord, DoctorAssignment, Appointment, Ward, Bed,
    BedAllocation, DiagnosticOrder, DiagnosticResult, Medicine, MedicineBatch,
    PharmacyTransaction, Ambulance, AmbulanceRequest, BillingRecord,
    Notification, AuditLog, KnowledgeDocument, DocumentChunk, AIGeneratedDocument,
)

ROLE_DESCRIPTIONS = {
    RoleName.ADMIN: "Full system administration, configuration, audit logs, and user governance.",
    RoleName.DOCTOR: "Assigned patient records, clinical triage review, diagnostics, and AI documentation.",
    RoleName.NURSE: "Patient observations, triage support, bed allocation, and nursing handover notes.",
    RoleName.RECEPTIONIST: "Patient registration, intake, appointments, ambulance requests, and billing.",
    RoleName.PHARMACIST: "Medicine catalogue, batch stock-in/stock-out transactions, and expiry alerts.",
    RoleName.LAB_STAFF: "Diagnostic order processing and test result recording.",
    RoleName.HOSPITAL_MANAGER: "Operational reports, resource utilization, shift scheduling, and AI Supervisor oversight.",
    RoleName.PATIENT: "Patient self-service portal for admission status, consulted doctors, tests, medicines, and bills.",
}


def _ensure_sample_pdfs(upload_dir: Path) -> list[dict]:
    """Generate clean synthetic hospital SOP PDFs if missing so PyPDF + RAG works immediately."""
    docs_spec = [
        {
            "filename": "SOP_Emergency_Bed_Triage_Protocol.pdf",
            "title": "Emergency Bed Allocation & Triage Escalation SOP",
            "category": "Emergency Protocol",
            "allowed_roles": ALL_ROLES,
            "pages": [
                (
                    "MEDIOPS HOSPITAL OPERATIONS MANUAL - SOP-EMG-001\n"
                    "Section 1: Emergency Bed Allocation Protocol\n"
                    "1.1 Purpose: Define the standardized workflow when an emergency patient requires immediate inpatient or ICU bed placement.\n"
                    "1.2 Clinical Guardrail: AI operational agents may check ward capacity, doctor workload, and nursing shift coverage, "
                    "but MUST NOT independently assign clinical triage priority or commit bed allocations without authorized human approval.\n"
                    "1.3 Priority Levels: Critical (Level 1 - Immediate ICU/Resuscitation), Urgent (Level 2 - Emergency/Monitored Bed within 15 min), "
                    "Standard (Level 3 - General Ward within 60 min), Non-Urgent (Level 4 - Outpatient follow-up).\n"
                ),
                (
                    "Section 2: Conflict Resolution & Overflow Plan\n"
                    "2.1 When primary Emergency or ICU beds are at 100% capacity, the Supervisor Agent shall inspect adjacent Surgical Step-Down "
                    "or Monitored General Wards for convertible beds and verify on-duty nursing coverage.\n"
                    "2.2 All proposed overflow bed allocations must be presented to an authorized Doctor, Nurse, or Hospital Manager for explicit approval.\n"
                    "2.3 Audit Trail: Every approval or rejection must record the reviewer identity, timestamp, and operational rationale.\n"
                ),
            ],
        },
        {
            "filename": "SOP_Pharmacy_Inventory_Safety.pdf",
            "title": "Pharmacy Cold-Chain, Low-Stock & Expiry Control Policy",
            "category": "Pharmacy Policy",
            "allowed_roles": [RoleName.ADMIN, RoleName.PHARMACIST, RoleName.HOSPITAL_MANAGER, RoleName.DOCTOR, RoleName.NURSE],
            "pages": [
                (
                    "MEDIOPS PHARMACY GOVERNANCE - SOP-PHM-014\n"
                    "Section 1: Reorder & Expiry Thresholds\n"
                    "1.1 Low-Stock Alert: Any medicine whose aggregate usable batch quantity falls at or below its configured reorder level "
                    "triggers an automated Pharmacy Monitoring alert.\n"
                    "1.2 Near-Expiry Rule: Batches expiring within 45 days must be flagged as near-expiry and prioritized using FEFO (First Expired, First Out) unless expired.\n"
                    "1.3 Expired stock must be quarantined immediately and never dispensed.\n"
                ),
                (
                    "Section 2: Stock Transactions & Audit\n"
                    "2.1 Every stock-in and stock-out movement requires a batch reference, quantity verification, and authenticated Pharmacist or Admin session.\n"
                    "2.2 Emergency department crash-cart replenishments are logged with reference notes for shift handover audits.\n"
                ),
            ],
        },
    ]

    created_docs = []
    for spec in docs_spec:
        fpath = upload_dir / spec["filename"]
        if not fpath.exists():
            try:
                from reportlab.lib.pagesizes import letter
                from reportlab.pdfgen import canvas

                c = canvas.Canvas(str(fpath), pagesize=letter)
                for page_text in spec["pages"]:
                    y = 740
                    for line in page_text.strip().split("\n"):
                        # wrap long lines cleanly
                        while len(line) > 88:
                            c.drawString(50, y, line[:88])
                            line = line[88:]
                            y -= 18
                        c.drawString(50, y, line)
                        y -= 20
                    c.showPage()
                c.save()
            except Exception:
                # Fallback plain PDF bytes if reportlab unavailable
                fpath.write_text("\n\n".join(spec["pages"]), encoding="utf-8")

        created_docs.append({**spec, "file_path": str(fpath)})
    return created_docs


def seed_database(db: Session, upload_dir: Path) -> None:
    if db.query(Role).count() > 0:
        return

    now = datetime.now(timezone.utc)
    today = date.today()

    # 1. Roles
    role_map = {}
    for rname in ALL_ROLES:
        role = Role(name=rname, description=ROLE_DESCRIPTIONS[rname])
        db.add(role)
        db.flush()
        role_map[rname] = role

    # 2. Departments
    departments_data = [
        ("EMG", "Emergency Medicine", "24/7 Trauma & Emergency Resuscitation", "Ground Floor"),
        ("CRD", "Cardiology", "Cardiac Care & Interventional Cardiology", "2nd Floor"),
        ("GEN", "General Medicine", "Internal Medicine & Acute Care", "3rd Floor"),
        ("ORT", "Orthopedics", "Bone, Joint & Trauma Surgery", "4th Floor"),
        ("PED", "Pediatrics", "Pediatric & Neonatal Care", "5th Floor"),
        ("LAB", "Pathology & Diagnostics", "Central Laboratory & Imaging", "1st Floor"),
        ("PHM", "Central Pharmacy", "Inpatient & Outpatient Dispensing", "Ground Floor"),
    ]
    dept_map = {}
    for code, name, desc, floor in departments_data:
        d = Department(code=code, name=name, description=desc, floor=floor)
        db.add(d)
        db.flush()
        dept_map[code] = d

    # 3. Users (all 7 demo roles, default password: Password@123)
    default_pw_hash = hash_password("Password@123")
    users_spec = [
        ("admin", "admin@mediops.local", "Dr. Vikram Mehta (Admin)", RoleName.ADMIN, "GEN"),
        ("dr.sharma", "sharma@mediops.local", "Dr. Ananya Sharma", RoleName.DOCTOR, "CRD"),
        ("dr.kulkarni", "kulkarni@mediops.local", "Dr. Rohan Kulkarni", RoleName.DOCTOR, "EMG"),
        ("dr.menon", "menon@mediops.local", "Dr. Priya Menon", RoleName.DOCTOR, "GEN"),
        ("dr.reddy", "reddy@mediops.local", "Dr. Karthik Reddy", RoleName.DOCTOR, "ORT"),
        ("dr.gupta", "gupta@mediops.local", "Dr. Sneha Gupta", RoleName.DOCTOR, "PED"),
        ("nurse.patel", "patel@mediops.local", "Kavita Patel, RN", RoleName.NURSE, "EMG"),
        ("reception.rao", "rao@mediops.local", "Suresh Rao", RoleName.RECEPTIONIST, "GEN"),
        ("pharma.iyer", "iyer@mediops.local", "Meera Iyer, PharmD", RoleName.PHARMACIST, "PHM"),
        ("lab.verma", "verma@mediops.local", "Arjun Verma", RoleName.LAB_STAFF, "LAB"),
        ("manager.nair", "nair@mediops.local", "Lakshmi Nair", RoleName.HOSPITAL_MANAGER, "GEN"),
    ]
    user_map = {}
    for uname, email, full_name, rname, dcode in users_spec:
        u = User(
            username=uname,
            email=email,
            full_name=full_name,
            hashed_password=default_pw_hash,
            role_id=role_map[rname].id,
            department_id=dept_map[dcode].id,
            is_active=True,
        )
        db.add(u)
        db.flush()
        user_map[uname] = u

    # 4. Staff & Doctors
    staff_specs = [
        ("STF-001", "dr.sharma", "Dr. Ananya Sharma", "Senior Cardiologist", "CRD", "9810011001", "on_duty"),
        ("STF-002", "dr.kulkarni", "Dr. Rohan Kulkarni", "Emergency Physician", "EMG", "9810011002", "on_duty"),
        ("STF-003", "dr.menon", "Dr. Priya Menon", "Consultant Internal Medicine", "GEN", "9810011003", "on_duty"),
        ("STF-004", "nurse.patel", "Kavita Patel, RN", "Charge Nurse - Emergency", "EMG", "9810011004", "on_duty"),
        ("STF-005", None, "Deepak Joshi, RN", "ICU Senior Nurse", "CRD", "9810011005", "on_duty"),
        ("STF-006", "pharma.iyer", "Meera Iyer, PharmD", "Chief Pharmacist", "PHM", "9810011006", "on_duty"),
        ("STF-007", "lab.verma", "Arjun Verma", "Senior Lab Technologist", "LAB", "9810011007", "on_duty"),
        ("STF-008", "reception.rao", "Suresh Rao", "Front Desk Coordinator", "GEN", "9810011008", "on_duty"),
    ]
    staff_map = {}
    for code, uname, fname, desig, dcode, phone, avail in staff_specs:
        s = Staff(
            staff_code=code,
            user_id=user_map[uname].id if uname else None,
            full_name=fname,
            designation=desig,
            department_id=dept_map[dcode].id,
            phone=phone,
            email=user_map[uname].email if uname else f"{code.lower()}@mediops.local",
            availability_status=avail,
        )
        db.add(s)
        db.flush()
        staff_map[code] = s

    doctors_specs = [
        ("DOC-101", "STF-001", "dr.sharma", "Dr. Ananya Sharma", "Cardiology", "CRD", "MD, DM (Cardiology)", 12, "available", 8, 900.00),
        ("DOC-102", "STF-002", "dr.kulkarni", "Dr. Rohan Kulkarni", "Emergency Medicine", "EMG", "MD (Emergency Med)", 9, "available", 10, 750.00),
        ("DOC-103", "STF-003", "dr.menon", "Dr. Priya Menon", "General Medicine", "GEN", "MD (Internal Medicine)", 11, "available", 10, 600.00),
        ("DOC-104", None, "dr.reddy", "Dr. Karthik Reddy", "Orthopedics", "ORT", "MS (Ortho)", 8, "busy", 6, 800.00),
        ("DOC-105", None, "dr.gupta", "Dr. Sneha Gupta", "Pediatrics", "PED", "MD (Pediatrics)", 7, "available", 8, 650.00),
    ]
    doc_map = {}
    for dcode, scode, uname, fname, spec, depcode, qual, exp, avail, max_p, fee in doctors_specs:
        doc = Doctor(
            doctor_code=dcode,
            staff_id=staff_map[scode].id if scode else None,
            user_id=user_map[uname].id if uname else None,
            full_name=fname,
            specialization=spec,
            department_id=dept_map[depcode].id,
            qualification=qual,
            experience_years=exp,
            availability_status=avail,
            max_active_patients=max_p,
            consultation_fee=fee,
        )
        db.add(doc)
        db.flush()
        doc_map[dcode] = doc

    # 5. Staff Shifts
    shifts_spec = [
        ("STF-002", "EMG", today, "morning", "08:00", "16:00", "present"),
        ("STF-004", "EMG", today, "morning", "08:00", "16:00", "present"),
        ("STF-005", "CRD", today, "morning", "08:00", "16:00", "present"),
        ("STF-001", "CRD", today, "morning", "09:00", "17:00", "present"),
        ("STF-003", "GEN", today, "evening", "14:00", "22:00", "scheduled"),
        ("STF-006", "PHM", today, "morning", "08:00", "16:00", "present"),
        ("STF-007", "LAB", today, "morning", "08:00", "16:00", "present"),
    ]
    for scode, dcode, sdate, stype, stime, etime, att in shifts_spec:
        db.add(
            StaffShift(
                staff_id=staff_map[scode].id,
                department_id=dept_map[dcode].id,
                shift_date=sdate,
                shift_type=stype,
                start_time=stime,
                end_time=etime,
                attendance_status=att,
            )
        )

    # 6. Wards & Beds
    wards_spec = [
        ("WRD-ICU", "Intensive Care Unit (ICU)", "ICU", "CRD", "2nd Floor", 4),
        ("WRD-EMG", "Emergency Observation Bay", "Emergency", "EMG", "Ground Floor", 4),
        ("WRD-GEN", "General Medical Ward A", "General", "GEN", "3rd Floor", 6),
        ("WRD-SUR", "Surgical Step-Down Ward", "Surgical", "ORT", "4th Floor", 4),
    ]
    ward_map = {}
    for wcode, wname, wtype, dcode, floor, cap in wards_spec:
        w = Ward(
            code=wcode,
            name=wname,
            ward_type=wtype,
            department_id=dept_map[dcode].id,
            floor=floor,
            total_capacity=cap,
        )
        db.add(w)
        db.flush()
        ward_map[wcode] = w

    beds_spec = [
        ("ICU-01", "WRD-ICU", "occupied", "icu_monitored"),
        ("ICU-02", "WRD-ICU", "occupied", "icu_monitored"),
        ("ICU-03", "WRD-ICU", "available", "icu_monitored"),
        ("ICU-04", "WRD-ICU", "maintenance", "icu_monitored"),
        ("EMG-01", "WRD-EMG", "occupied", "icu_monitored"),
        ("EMG-02", "WRD-EMG", "available", "standard"),
        ("EMG-03", "WRD-EMG", "available", "standard"),
        ("GEN-01", "WRD-GEN", "occupied", "standard"),
        ("GEN-02", "WRD-GEN", "available", "standard"),
        ("GEN-03", "WRD-GEN", "available", "standard"),
        ("GEN-04", "WRD-GEN", "available", "standard"),
        ("SUR-01", "WRD-SUR", "available", "standard"),
        ("SUR-02", "WRD-SUR", "available", "isolation"),
    ]
    bed_map = {}
    for bnum, wcode, bstatus, btype in beds_spec:
        b = Bed(
            bed_number=bnum,
            ward_id=ward_map[wcode].id,
            status=bstatus,
            bed_type=btype,
        )
        db.add(b)
        db.flush()
        bed_map[bnum] = b

    # 7. Synthetic Patients
    patients_spec = [
        ("PAT-2026-001", "Ramesh Deshmukh", 62, "Male", "O+", "9820010001", "12 MG Road, Pune", "Sunita Deshmukh", "9820010099", "Star Health", "SH-889120"),
        ("PAT-2026-002", "Meenakshi Iyer", 48, "Female", "A+", "9820010002", "44 Indiranagar, Bengaluru", "Raghav Iyer", "9820010098", "HDFC ERGO", "HE-445210"),
        ("PAT-2026-003", "Aravind Nair", 34, "Male", "B+", "9820010003", "8 Marine Drive, Kochi", "Divya Nair", "9820010097", "ICICI Lombard", "IL-331900"),
        ("PAT-2026-004", "Fatima Khan", 71, "Female", "AB+", "9820010004", "19 Banjara Hills, Hyderabad", "Imran Khan", "9820010096", "New India Assurance", "NI-772134"),
        ("PAT-2026-005", "Siddharth Bose", 27, "Male", "O-", "9820010005", "5 Park Street, Kolkata", "Anjali Bose", "9820010095", None, None),
    ]
    patient_map = {}
    for pcode, fname, age, gender, bg, phone, addr, ename, ephone, ins_p, ins_no in patients_spec:
        p = Patient(
            patient_code=pcode,
            full_name=fname,
            age=age,
            gender=gender,
            blood_group=bg,
            contact_number=phone,
            address=addr,
            emergency_contact_name=ename,
            emergency_contact_phone=ephone,
            insurance_provider=ins_p,
            insurance_policy_number=ins_no,
            is_synthetic_demo=True,
        )
        db.add(p)
        db.flush()
        patient_map[pcode] = p

    # 8. Visits, Intake, Triage, Doctor Assignments, Bed Allocations
    v1 = Visit(visit_code="VIS-2026-001", patient_id=patient_map["PAT-2026-001"].id, department_id=dept_map["CRD"].id, visit_type="emergency", chief_complaint="Acute chest tightness and shortness of breath", status="admitted", admitted_at=now - timedelta(hours=5), created_by_id=user_map["reception.rao"].id)
    v2 = Visit(visit_code="VIS-2026-002", patient_id=patient_map["PAT-2026-002"].id, department_id=dept_map["GEN"].id, visit_type="inpatient", chief_complaint="Persistent high fever and dehydration", status="admitted", admitted_at=now - timedelta(hours=12), created_by_id=user_map["reception.rao"].id)
    v3 = Visit(visit_code="VIS-2026-003", patient_id=patient_map["PAT-2026-003"].id, department_id=dept_map["EMG"].id, visit_type="emergency", chief_complaint="Minor road accident trauma, right forearm", status="active", admitted_at=now - timedelta(hours=1), created_by_id=user_map["reception.rao"].id)
    v4 = Visit(visit_code="VIS-2026-004", patient_id=patient_map["PAT-2026-004"].id, department_id=dept_map["CRD"].id, visit_type="inpatient", chief_complaint="Uncontrolled hypertension observation", status="admitted", admitted_at=now - timedelta(days=1), created_by_id=user_map["reception.rao"].id)
    db.add_all([v1, v2, v3, v4])
    db.flush()

    db.add_all([
        PatientIntake(visit_id=v1.id, patient_id=v1.patient_id, arrival_mode="ambulance", allergies="Penicillin", medical_history_notes="Hypertension (synthetic)", current_medications="Amlodipine 5mg", intake_complete=True, recorded_by_id=user_map["nurse.patel"].id),
        PatientIntake(visit_id=v2.id, patient_id=v2.patient_id, arrival_mode="walk_in", allergies="None known", medical_history_notes="Type 2 Diabetes (synthetic)", current_medications="Metformin 500mg", intake_complete=True, recorded_by_id=user_map["reception.rao"].id),
        PatientIntake(visit_id=v3.id, patient_id=v3.patient_id, arrival_mode="walk_in", allergies="", medical_history_notes="", current_medications="", intake_complete=False, recorded_by_id=user_map["reception.rao"].id),
    ])

    db.add_all([
        TriageRecord(visit_id=v1.id, patient_id=v1.patient_id, temperature_c="37.2", blood_pressure="158/96", heart_rate=108, spo2=93, respiratory_rate=22, observations="Diaphoretic, chest discomfort reported on arrival.", staff_priority="critical", assessment_status="confirmed", confirmed_by_id=user_map["dr.sharma"].id, confirmed_at=now - timedelta(hours=4), recorded_by_id=user_map["nurse.patel"].id),
        TriageRecord(visit_id=v3.id, patient_id=v3.patient_id, temperature_c="36.9", blood_pressure="128/82", heart_rate=88, spo2=98, respiratory_rate=18, observations="Swelling on right forearm; vitals stable, awaiting X-ray.", staff_priority="urgent", assessment_status="pending", recorded_by_id=user_map["nurse.patel"].id),
    ])

    db.add_all([
        DoctorAssignment(visit_id=v1.id, patient_id=v1.patient_id, doctor_id=doc_map["DOC-101"].id, assignment_reason="Primary Cardiac ICU Care", status="active", assigned_by_id=user_map["admin"].id),
        DoctorAssignment(visit_id=v2.id, patient_id=v2.patient_id, doctor_id=doc_map["DOC-103"].id, assignment_reason="General Medicine Inpatient Management", status="active", assigned_by_id=user_map["admin"].id),
        DoctorAssignment(visit_id=v3.id, patient_id=v3.patient_id, doctor_id=doc_map["DOC-102"].id, assignment_reason="Emergency Trauma Evaluation", status="active", assigned_by_id=user_map["nurse.patel"].id),
        DoctorAssignment(visit_id=v4.id, patient_id=v4.patient_id, doctor_id=doc_map["DOC-101"].id, assignment_reason="Hypertensive Crisis Monitoring", status="active", assigned_by_id=user_map["admin"].id),
    ])

    db.add_all([
        BedAllocation(bed_id=bed_map["ICU-01"].id, patient_id=v1.patient_id, visit_id=v1.id, status="active", allocated_by_id=user_map["nurse.patel"].id, notes="Cardiac telemetry monitoring"),
        BedAllocation(bed_id=bed_map["ICU-02"].id, patient_id=v4.patient_id, visit_id=v4.id, status="active", allocated_by_id=user_map["nurse.patel"].id, notes="BP monitoring"),
        BedAllocation(bed_id=bed_map["EMG-01"].id, patient_id=v3.patient_id, visit_id=v3.id, status="active", allocated_by_id=user_map["nurse.patel"].id, notes="Emergency observation"),
        BedAllocation(bed_id=bed_map["GEN-01"].id, patient_id=v2.patient_id, visit_id=v2.id, status="active", allocated_by_id=user_map["nurse.patel"].id, notes="IV hydration"),
    ])

    # 9. Appointments
    db.add_all([
        Appointment(appointment_code="APT-2026-001", patient_id=patient_map["PAT-2026-005"].id, doctor_id=doc_map["DOC-101"].id, department_id=dept_map["CRD"].id, scheduled_at=now + timedelta(hours=2), duration_minutes=30, reason="Cardiology Consultation", status="scheduled", created_by_id=user_map["reception.rao"].id),
        Appointment(appointment_code="APT-2026-002", patient_id=patient_map["PAT-2026-002"].id, doctor_id=doc_map["DOC-103"].id, department_id=dept_map["GEN"].id, scheduled_at=now + timedelta(hours=4), duration_minutes=30, reason="Inpatient Review", status="scheduled", created_by_id=user_map["reception.rao"].id),
        Appointment(appointment_code="APT-2026-003", patient_id=patient_map["PAT-2026-001"].id, doctor_id=doc_map["DOC-101"].id, department_id=dept_map["CRD"].id, scheduled_at=now - timedelta(hours=3), duration_minutes=30, reason="Initial Cardiac Assessment", status="completed", created_by_id=user_map["reception.rao"].id),
    ])

    # 10. Diagnostic Orders & Results
    do1 = DiagnosticOrder(order_code="LAB-2026-001", patient_id=v1.patient_id, visit_id=v1.id, ordered_by_doctor_id=doc_map["DOC-101"].id, test_name="Troponin-I & ECG Panel", test_category="Biochemistry", priority="emergency", status="completed", due_at=now - timedelta(hours=3), created_at=now - timedelta(hours=4))
    do2 = DiagnosticOrder(order_code="LAB-2026-002", patient_id=v3.patient_id, visit_id=v3.id, ordered_by_doctor_id=doc_map["DOC-102"].id, test_name="Right Forearm X-Ray (AP/Lateral)", test_category="Radiology", priority="urgent", status="processing", due_at=now + timedelta(minutes=30), created_at=now - timedelta(minutes=45))
    do3 = DiagnosticOrder(order_code="LAB-2026-003", patient_id=v2.patient_id, visit_id=v2.id, ordered_by_doctor_id=doc_map["DOC-103"].id, test_name="Complete Blood Count & Dengue NS1", test_category="Hematology", priority="normal", status="pending", due_at=now - timedelta(minutes=15), created_at=now - timedelta(hours=3))
    db.add_all([do1, do2, do3])
    db.flush()

    db.add(
        DiagnosticResult(
            order_id=do1.id,
            result_summary="Troponin-I slightly elevated (0.12 ng/mL); sinus tachycardia on ECG.",
            findings="Requires continued telemetry monitoring per attending cardiologist.",
            report_reference="REP-2026-001",
            recorded_by_id=user_map["lab.verma"].id,
        )
    )

    # 11. Pharmacy Medicines & Batches
    med_specs = [
        ("MED-001", "Paracetamol 500mg IV", "Analgesic", "vials", 40, 85.00),
        ("MED-002", "Ceftriaxone 1g Injection", "Antibiotic", "vials", 30, 140.00),
        ("MED-003", "Epinephrine 1mg/mL Ampoule", "Emergency", "ampoules", 25, 110.00),
        ("MED-004", "Normal Saline 0.9% 500mL", "IV Fluid", "bottles", 60, 45.00),
    ]
    med_map = {}
    for mcode, mname, mcat, unit, reorder, price in med_specs:
        m = Medicine(medicine_code=mcode, name=mname, category=mcat, unit=unit, reorder_level=reorder, unit_price=price)
        db.add(m)
        db.flush()
        med_map[mcode] = m

    batches_spec = [
        ("MED-001", "BCH-2409A", 120, today + timedelta(days=240), "Cipla Healthcare"),
        ("MED-002", "BCH-2408B", 18, today + timedelta(days=180), "Sun Pharma"),       # Low stock!
        ("MED-003", "BCH-2405E", 14, today + timedelta(days=20), "Dr. Reddy's Labs"),  # Low stock + Near expiry!
        ("MED-004", "BCH-2411N", 200, today + timedelta(days=320), "Baxter India"),
    ]
    for mcode, bnum, qty, exp, sup in batches_spec:
        b = MedicineBatch(medicine_id=med_map[mcode].id, batch_number=bnum, quantity=qty, expiry_date=exp, supplier_name=sup)
        db.add(b)
        db.flush()
        db.add(PharmacyTransaction(batch_id=b.id, transaction_type="stock_in", quantity=qty, reference_note="Initial inventory seed", performed_by_id=user_map["pharma.iyer"].id))

    # 12. Ambulances & Requests
    amb1 = Ambulance(vehicle_number="MH-12-MED-101", ambulance_type="ALS", driver_name="Rajesh Pawar", driver_phone="9850022001", availability_status="available", current_location="Main Emergency Bay")
    amb2 = Ambulance(vehicle_number="MH-12-MED-102", ambulance_type="BLS", driver_name="Vikash Shinde", driver_phone="9850022002", availability_status="dispatched", current_location="Koregaon Park Sector 4")
    amb3 = Ambulance(vehicle_number="MH-12-MED-103", ambulance_type="ALS", driver_name="Mahesh Kale", driver_phone="9850022003", availability_status="available", current_location="North Gate Station")
    db.add_all([amb1, amb2, amb3])
    db.flush()

    db.add(
        AmbulanceRequest(
            request_code="AMB-2026-001",
            patient_id=patient_map["PAT-2026-001"].id,
            ambulance_id=amb2.id,
            pickup_location="12 MG Road, Pune",
            destination="MEDIOPS Emergency Bay",
            priority="emergency",
            status="dispatched",
            requested_by_id=user_map["reception.rao"].id,
            notes="Cardiac chest pain dispatch",
        )
    )

    # 13. Billing Records
    items1 = [
        {"description": "ICU Telemetry Bed (1 Day)", "quantity": 1, "unit_price": 4500.0, "amount": 4500.0},
        {"description": "Cardiology Emergency Consultation", "quantity": 1, "unit_price": 900.0, "amount": 900.0},
        {"description": "Troponin-I & ECG Panel", "quantity": 1, "unit_price": 1200.0, "amount": 1200.0},
    ]
    db.add(
        BillingRecord(
            bill_number="BILL-2026-001",
            patient_id=patient_map["PAT-2026-001"].id,
            visit_id=v1.id,
            line_items_json=json.dumps(items1),
            subtotal=6600.00,
            tax_amount=330.00,
            insurance_covered=5000.00,
            total_amount=1930.00,
            payment_status="partial",
            insurance_provider="Star Health",
            insurance_claim_id="CLM-SH-8891",
            created_by_id=user_map["reception.rao"].id,
        )
    )

    # 14. Notifications & Audit Logs
    db.add_all([
        Notification(target_role=RoleName.PHARMACIST, category="pharmacy", severity="critical", title="Low Stock & Near Expiry: Epinephrine 1mg/mL", message="Batch BCH-2405E has 14 ampoules left and expires within 20 days.", is_read=False),
        Notification(target_role=RoleName.LAB_STAFF, category="laboratory", severity="warning", title="Diagnostic Order Overdue: LAB-2026-003", message="Complete Blood Count & Dengue NS1 has passed its target turnaround time.", is_read=False),
        Notification(target_role=RoleName.DOCTOR, category="triage", severity="warning", title="Triage Confirmation Pending", message="Patient Aravind Nair (Demo) has an urgent triage assessment awaiting doctor confirmation.", is_read=False),
    ])

    db.add_all([
        AuditLog(user_id=user_map["admin"].id, username="admin", user_role=RoleName.ADMIN, action="SYSTEM_SEED", resource_type="Database", details="Initialized MEDIOPS synthetic demonstration dataset."),
        AuditLog(user_id=user_map["nurse.patel"].id, username="nurse.patel", user_role=RoleName.NURSE, action="BED_ALLOCATED", resource_type="Bed", resource_id="ICU-01", details="Allocated ICU-01 to synthetic patient PAT-2026-001."),
    ])

    # 15. Sample AI Draft Document
    db.add(
        AIGeneratedDocument(
            doc_type="operational_summary",
            title="Morning Shift Operational Readiness Summary (Demo)",
            content=(
                "SHIFT HANDOVER SUMMARY (SYNTHETIC DATA)\n"
                "- ICU Occupancy: 2/4 occupied, 1 available (ICU-03), 1 in maintenance (ICU-04).\n"
                "- Emergency Bay: 1/3 occupied (EMG-01), 2 available.\n"
                "- Pharmacy Alerts: Ceftriaxone 1g (18 vials) and Epinephrine 1mg/mL (14 ampoules, near-expiry).\n"
                "- Pending Triage Confirmation: 1 urgent trauma case (VIS-2026-003)."
            ),
            approval_status="draft",
            ai_mode="simulated",
            created_by_id=user_map["nurse.patel"].id,
        )
    )

    # 16. Knowledge Documents (PDF SOPs)
    pdf_specs = _ensure_sample_pdfs(upload_dir)
    for spec in pdf_specs:
        kd = KnowledgeDocument(
            title=spec["title"],
            category=spec["category"],
            filename=spec["filename"],
            file_path=spec["file_path"],
            allowed_roles_json=json.dumps(spec["allowed_roles"]),
            total_pages=len(spec["pages"]),
            is_approved=True,
            uploaded_by_id=user_map["admin"].id,
        )
        db.add(kd)
        db.flush()
        for idx, page_text in enumerate(spec["pages"], start=1):
            db.add(
                DocumentChunk(
                    document_id=kd.id,
                    chunk_index=idx - 1,
                    page_number=idx,
                    content=page_text.strip(),
                    embedding=None,  # Indexed lazily or on first RAG run via SentenceTransformers
                )
            )

    db.commit()
    ensure_patient_portal_seed(db)
    ensure_extended_operations_seed(db)


def ensure_extended_operations_seed(db: Session) -> None:
    """Idempotently seed OPD queue, nursing, consents, equipment, blood bank, OT, procurement, follow-ups & complaints."""
    from app.models import (
        BloodBankUnit, DepartmentRouting, Equipment, FollowUpAppointment, MedicalConsent,
        NursingTask, OPDToken, OperationTheatreBooking, PatientComplaint, PatientFeedback, ProcurementOrder,
    )

    if db.query(BloodBankUnit).count() > 0:
        return

    now = datetime.now(timezone.utc)
    today = date.today()
    patients = db.query(Patient).all()
    doctors = db.query(Doctor).all()
    depts = db.query(Department).all()
    staff = db.query(Staff).all()
    visits = db.query(Visit).all()
    if not patients or not doctors or not depts:
        return

    for bg, units in [("A+", 12), ("A-", 4), ("B+", 15), ("B-", 6), ("O+", 18), ("O-", 3), ("AB+", 8), ("AB-", 4)]:
        db.add(BloodBankUnit(blood_group=bg, units_available=units, reorder_threshold=5))

    db.add_all([
        Equipment(equipment_code="EQP-001", name="GE Vivid Cardiac Ultrasound", category="Radiology", department_id=depts[1].id, status="operational", next_service_date=today + timedelta(days=45)),
        Equipment(equipment_code="EQP-002", name="Sysmex Automated Hematology Analyzer", category="Diagnostic Lab", department_id=depts[5].id, status="operational", next_service_date=today + timedelta(days=20)),
        Equipment(equipment_code="EQP-003", name="Philips Respironics ICU Ventilator #4", category="ICU Support", department_id=depts[1].id, status="maintenance", next_service_date=today + timedelta(days=2)),
        Equipment(equipment_code="EQP-004", name="Siemens 1.5T MRI Scanner", category="Radiology", department_id=depts[5].id, status="operational", next_service_date=today + timedelta(days=60)),
    ])

    db.add_all([
        OPDToken(token_number="OPD-001", patient_id=patients[4].id if len(patients) > 4 else patients[0].id, doctor_id=doctors[0].id, department_id=depts[1].id, priority="routine", status="waiting"),
        OPDToken(token_number="OPD-002", patient_id=patients[2].id if len(patients) > 2 else patients[0].id, doctor_id=doctors[1].id, department_id=depts[0].id, priority="urgent", status="consulting"),
    ])

    nurse_staff = next((s for s in staff if "nurse" in s.designation.lower()), staff[0])
    db.add_all([
        NursingTask(patient_id=patients[0].id, visit_id=visits[0].id if visits else None, assigned_nurse_id=nurse_staff.id, task_title="Hourly Cardiac Telemetry & BP Check", nursing_notes="Monitor ST segment & SpO2", priority="critical", status="in_progress"),
        NursingTask(patient_id=patients[1].id if len(patients) > 1 else patients[0].id, visit_id=visits[1].id if len(visits) > 1 else None, assigned_nurse_id=nurse_staff.id, task_title="IV Hydration & Fever Charting", nursing_notes="Record temp q4h", priority="urgent", status="pending"),
    ])

    db.add(
        MedicalConsent(
            patient_id=patients[0].id,
            visit_id=visits[0].id if visits else None,
            consent_type="ICU Care & Telemetry",
            scope_details="Consent for ICU admission, ECG telemetry, and diagnostic blood sampling.",
            signed_by="Sunita Deshmukh (Next of Kin)",
            status="granted",
        )
    )

    if visits:
        db.add(
            DepartmentRouting(
                visit_id=visits[0].id,
                patient_id=patients[0].id,
                recommended_department_id=depts[1].id,
                confirmed_department_id=depts[1].id,
                routing_reason="Chest tightness routed to Cardiology",
                status="confirmed",
            )
        )

    db.add(
        OperationTheatreBooking(
            ot_room="Cardiac-OT",
            patient_id=patients[0].id,
            lead_doctor_id=doctors[0].id,
            procedure_name="Diagnostic Coronary Angiography (Standby)",
            scheduled_start=now + timedelta(days=1, hours=2),
            duration_minutes=90,
            status="scheduled",
        )
    )

    db.add(
        ProcurementOrder(
            po_number="PO-2026-001",
            supplier_name="Dr. Reddy's Labs",
            item_category="Medicine",
            item_summary="Epinephrine 1mg/mL Ampoules (100 units) & Ceftriaxone 1g (80 vials)",
            estimated_cost=22200.00,
            status="approved",
        )
    )

    db.add(
        FollowUpAppointment(
            patient_id=patients[0].id,
            visit_id=visits[0].id if visits else None,
            doctor_id=doctors[0].id,
            follow_up_date=today + timedelta(days=7),
            notes="Post-ICU Cardiology ECG & lipid review",
            status="scheduled",
            reminder_sent=True,
        )
    )

    db.add(
        PatientFeedback(
            patient_id=patients[1].id if len(patients) > 1 else patients[0].id,
            rating=5,
            comments="Prompt nursing care and transparent ward communication.",
        )
    )

    db.add(
        PatientComplaint(
            complaint_code="CMP-2026-001",
            patient_id=patients[2].id if len(patients) > 2 else patients[0].id,
            department_id=depts[5].id,
            subject="Radiology X-Ray Waiting Delay",
            description="Waiting time exceeded 30 minutes during peak trauma arrival.",
            severity="normal",
            status="in_review",
        )
    )

    db.commit()


def ensure_patient_portal_seed(db: Session) -> None:
    """Idempotently ensure Patient role, portal user accounts, and sample clinical summaries exist."""
    patient_role = db.query(Role).filter(Role.name == RoleName.PATIENT).first()
    if not patient_role:
        patient_role = Role(name=RoleName.PATIENT, description=ROLE_DESCRIPTIONS[RoleName.PATIENT])
        db.add(patient_role)
        db.flush()

    default_pw_hash = hash_password("Password@123")
    portal_links = [
        {
            "patient_code": "PAT-2026-001",
            "username": "patient.ramesh",
            "email": "ramesh@mediops.local",
            "visit_code": "VIS-2026-001",
            "diagnosis_summary": "Acute Coronary Observation",
            "medicines": [
                {"name": "Amlodipine 5mg", "dosage": "1 tablet once daily (Morning)", "duration": "30 days", "purpose": "Blood pressure control", "status": "Active"},
                {"name": "Atorvastatin 20mg", "dosage": "1 tablet at bedtime", "duration": "30 days", "purpose": "Lipid management", "status": "Active"},
                {"name": "Aspirin 75mg", "dosage": "1 tablet after lunch", "duration": "30 days", "purpose": "Cardiac prophylaxis", "status": "Active"},
            ],
        },
        {
            "patient_code": "PAT-2026-002",
            "username": "patient.meenakshi",
            "email": "meenakshi@mediops.local",
            "visit_code": "VIS-2026-002",
            "diagnosis_summary": "Acute Febrile Illness & Dehydration",
            "medicines": [
                {"name": "Paracetamol 500mg IV / Oral", "dosage": "1 dose every 8 hours PRN fever", "duration": "5 days", "purpose": "Fever management", "status": "Active"},
                {"name": "Normal Saline 0.9% 500mL", "dosage": "IV infusion over 4 hours", "duration": "2 days", "purpose": "Rehydration", "status": "Completed"},
                {"name": "Metformin 500mg", "dosage": "1 tablet twice daily with meals", "duration": "Ongoing", "purpose": "Glycemic control", "status": "Active"},
            ],
        },
    ]

    for spec in portal_links:
        patient = db.query(Patient).filter(Patient.patient_code == spec["patient_code"]).first()
        if not patient:
            continue
        user = db.query(User).filter(User.username == spec["username"]).first()
        if not user:
            user = User(
                username=spec["username"],
                email=spec["email"],
                full_name=patient.full_name,
                hashed_password=default_pw_hash,
                role_id=patient_role.id,
                is_active=True,
            )
            db.add(user)
            db.flush()
        if patient.user_id != user.id:
            patient.user_id = user.id

        visit = db.query(Visit).filter(Visit.visit_code == spec["visit_code"]).first()
        if visit:
            if not visit.diagnosis_summary:
                visit.diagnosis_summary = spec["diagnosis_summary"]
            if not visit.prescribed_medicines_json:
                visit.prescribed_medicines_json = json.dumps(spec["medicines"])

    db.commit()


def ensure_doctor_accounts_seed(db: Session) -> None:
    """Idempotently ensure every Doctor record has an active Doctor login account."""
    doctor_role = db.query(Role).filter(Role.name == RoleName.DOCTOR).first()
    if not doctor_role:
        return

    default_pw_hash = hash_password("Password@123")
    known_doctor_creds = {
        "DOC-101": ("dr.sharma", "sharma@mediops.local"),
        "DOC-102": ("dr.kulkarni", "kulkarni@mediops.local"),
        "DOC-103": ("dr.menon", "menon@mediops.local"),
        "DOC-104": ("dr.reddy", "reddy@mediops.local"),
        "DOC-105": ("dr.gupta", "gupta@mediops.local"),
    }

    for doc in db.query(Doctor).order_by(Doctor.id.asc()).all():
        if doc.user_id:
            continue
        preset = known_doctor_creds.get(doc.doctor_code)
        if preset:
            uname, email = preset
        else:
            last_token = "".join(ch for ch in (doc.full_name.split()[-1].lower() if doc.full_name else "doctor") if ch.isalnum()) or f"doc{doc.id}"
            base_uname = f"dr.{last_token}"
            uname = base_uname
            suffix = 1
            while db.query(User).filter(User.username == uname).first():
                suffix += 1
                uname = f"{base_uname}{suffix}"
            email = f"{uname.replace('dr.', '')}@mediops.local"

        user = db.query(User).filter(User.username == uname).first()
        if not user:
            user = User(
                username=uname,
                email=email,
                full_name=doc.full_name,
                hashed_password=default_pw_hash,
                role_id=doctor_role.id,
                department_id=doc.department_id,
                is_active=True,
            )
            db.add(user)
            db.flush()
        doc.user_id = user.id

    db.commit()


def _infer_staff_role(designation: str) -> str:
    d = (designation or "").lower()
    if "pharmac" in d:
        return RoleName.PHARMACIST
    if "recept" in d or "front desk" in d:
        return RoleName.RECEPTIONIST
    if "lab" in d or "tech" in d or "patholog" in d:
        return RoleName.LAB_STAFF
    if "manager" in d or "lead" in d or "operations" in d:
        return RoleName.HOSPITAL_MANAGER
    if "doctor" in d or "physician" in d or "surgeon" in d or "cardiolog" in d:
        return RoleName.DOCTOR
    return RoleName.NURSE


def ensure_staff_accounts_seed(db: Session) -> None:
    """Idempotently ensure every Staff member has a User login account and multiple Nurse/Receptionist/Pharmacist logins exist."""
    role_by_name = {r.name: r for r in db.query(Role).all()}
    if not role_by_name:
        return

    default_pw_hash = hash_password("Password@123")
    gen_dept = db.query(Department).filter(Department.code == "GEN").first()
    crd_dept = db.query(Department).filter(Department.code == "CRD").first()
    phm_dept = db.query(Department).filter(Department.code == "PHM").first()
    lab_dept = db.query(Department).filter(Department.code == "LAB").first()

    # 1. Link STF-005 (Deepak Joshi, RN) and ensure extra multi-role staff accounts exist
    multi_staff_specs = [
        ("STF-005", "nurse.joshi", "joshi@mediops.local", "Deepak Joshi, RN", "ICU Senior Nurse", RoleName.NURSE, crd_dept.id if crd_dept else None, "9810011005"),
        ("STF-009", "reception.mehta", "mehta@mediops.local", "Kavita Mehta", "Admissions Receptionist", RoleName.RECEPTIONIST, gen_dept.id if gen_dept else None, "9810011009"),
        ("STF-010", "pharma.kapoor", "kapoor@mediops.local", "Rohan Kapoor, PharmD", "Clinical Pharmacist", RoleName.PHARMACIST, phm_dept.id if phm_dept else None, "9810011010"),
        ("STF-011", "lab.singh", "singh@mediops.local", "Neha Singh", "Diagnostic Lab Technologist", RoleName.LAB_STAFF, lab_dept.id if lab_dept else None, "9810011011"),
        ("STF-012", "manager.rao", "manager.rao@mediops.local", "Arvind Rao", "Operations Manager", RoleName.HOSPITAL_MANAGER, gen_dept.id if gen_dept else None, "9810011012"),
    ]

    for scode, uname, email, fname, desig, rname, dep_id, phone in multi_staff_specs:
        role_obj = role_by_name.get(rname)
        if not role_obj:
            continue
        user = db.query(User).filter(User.username == uname).first()
        if not user:
            user = User(
                username=uname,
                email=email,
                full_name=fname,
                hashed_password=default_pw_hash,
                role_id=role_obj.id,
                department_id=dep_id,
                is_active=True,
            )
            db.add(user)
            db.flush()

        staff = db.query(Staff).filter(Staff.staff_code == scode).first()
        if not staff:
            staff = Staff(
                staff_code=scode,
                user_id=user.id,
                full_name=fname,
                designation=desig,
                department_id=dep_id,
                phone=phone,
                email=email,
                availability_status="on_duty",
            )
            db.add(staff)
            db.flush()
        elif not staff.user_id:
            staff.user_id = user.id

    # 2. Ensure ANY remaining Staff row without user_id gets a working User login
    for s in db.query(Staff).filter(Staff.user_id.is_(None)).order_by(Staff.id.asc()).all():
        inferred_role_name = _infer_staff_role(s.designation)
        role_obj = role_by_name.get(inferred_role_name) or role_by_name.get(RoleName.NURSE)
        if not role_obj:
            continue
        clean_token = "".join(ch for ch in (s.full_name.split()[0].lower() if s.full_name else "staff") if ch.isalnum()) or f"staff{s.id}"
        prefix = {
            RoleName.NURSE: "nurse",
            RoleName.RECEPTIONIST: "reception",
            RoleName.PHARMACIST: "pharma",
            RoleName.LAB_STAFF: "lab",
            RoleName.HOSPITAL_MANAGER: "manager",
            RoleName.DOCTOR: "dr",
        }.get(role_obj.name, "staff")
        base_uname = f"{prefix}.{clean_token}"
        uname = base_uname
        suffix = 1
        while db.query(User).filter(User.username == uname).first():
            suffix += 1
            uname = f"{base_uname}{suffix}"
        email = (s.email or f"{uname}@mediops.local").strip().lower()
        if db.query(User).filter(User.email == email).first():
            email = f"{uname}@mediops.local"

        u = User(
            username=uname,
            email=email,
            full_name=s.full_name,
            hashed_password=default_pw_hash,
            role_id=role_obj.id,
            department_id=s.department_id,
            is_active=True,
        )
        db.add(u)
        db.flush()
        s.user_id = u.id

    db.commit()
