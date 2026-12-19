"""Controlled, read-only specialized operational agents for MEDIOPS.
None of these agents perform clinical diagnosis, prescribe medications, or directly mutate clinical records.
"""
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.models import (
    Ambulance, Appointment, Bed, BedAllocation, Department, DiagnosticOrder, Doctor, DoctorAssignment,
    Equipment, Medicine, MedicineBatch, NursingTask, PatientIntake, Staff, StaffShift, TriageRecord, Visit, Ward,
)
from app.rag.rag_service import search_authorized_knowledge


def run_patient_intake_agent(db: Session, visit_id: Optional[int] = None) -> Dict[str, Any]:
    """Identify missing intake details across active visits or a specific visit."""
    q = db.query(PatientIntake)
    if visit_id:
        q = q.filter(PatientIntake.visit_id == visit_id)
    intakes = q.all()

    gaps = []
    for item in intakes:
        missing_fields = []
        if not item.allergies or not item.allergies.strip():
            missing_fields.append("allergies")
        if not item.medical_history_notes or not item.medical_history_notes.strip():
            missing_fields.append("medical_history_notes")
        if not item.current_medications or not item.current_medications.strip():
            missing_fields.append("current_medications")
        if not item.intake_complete or missing_fields:
            gaps.append({
                "visit_id": item.visit_id,
                "patient_id": item.patient_id,
                "intake_complete": item.intake_complete,
                "missing_fields": missing_fields,
            })

    return {
        "agent": "Patient Intake Agent",
        "incomplete_intakes": len(gaps),
        "details": gaps,
        "summary": f"Checked {len(intakes)} intake records; found {len(gaps)} with missing fields.",
    }


def run_bed_allocation_agent(db: Session, preferred_ward_type: str = "ICU") -> Dict[str, Any]:
    """Check bed availability in the preferred ward type and identify alternative wards."""
    wards = db.query(Ward).all()
    ward_map = {w.id: w for w in wards}
    all_beds = db.query(Bed).all()

    preferred_available = []
    alternative_available = []
    occupied_count = 0
    maintenance_count = 0
    cleaning_required_count = 0

    for bed in all_beds:
        ward = ward_map.get(bed.ward_id)
        cleaning_st = getattr(bed, "cleaning_status", "clean")
        if bed.status == "occupied":
            occupied_count += 1
        elif bed.status == "cleaning" or cleaning_st != "clean":
            cleaning_required_count += 1
        elif bed.status == "maintenance":
            maintenance_count += 1
        elif bed.status == "available":
            entry = {
                "bed_id": bed.id,
                "bed_number": bed.bed_number,
                "bed_type": bed.bed_type,
                "cleaning_status": cleaning_st,
                "ward_id": ward.id if ward else None,
                "ward_name": ward.name if ward else "Unknown",
                "ward_type": ward.ward_type if ward else "General",
                "floor": ward.floor if ward else "",
            }
            if ward and ward.ward_type.lower() == preferred_ward_type.lower():
                preferred_available.append(entry)
            else:
                alternative_available.append(entry)

    conflict = None
    if not preferred_available:
        conflict = f"No clean free beds in {preferred_ward_type} ward ({cleaning_required_count} awaiting cleaning clearance); alternative monitored beds identified."

    return {
        "agent": "Bed Allocation Agent",
        "preferred_ward_type": preferred_ward_type,
        "preferred_available": preferred_available,
        "alternative_available": alternative_available,
        "occupied_count": occupied_count,
        "maintenance_count": maintenance_count,
        "cleaning_required_count": cleaning_required_count,
        "conflict": conflict,
        "recommended_bed": (preferred_available[0] if preferred_available else (alternative_available[0] if alternative_available else None)),
    }


def run_doctor_assignment_agent(db: Session, department_name: Optional[str] = None) -> Dict[str, Any]:
    """Suggest eligible doctors based on department/specialization, availability, and capacity limits."""
    doctors = db.query(Doctor).filter(Doctor.is_active.is_(True)).all()
    candidates = []
    conflicts = []

    for doc in doctors:
        active_load = (
            db.query(DoctorAssignment)
            .filter(DoctorAssignment.doctor_id == doc.id, DoctorAssignment.status == "active")
            .count()
        )
        dept_name = doc.department.name if doc.department else ""
        dept_match = True if not department_name else (
            department_name.lower() in dept_name.lower() or department_name.lower() in doc.specialization.lower()
        )
        capacity_left = max(0, doc.max_active_patients - active_load)
        is_off_duty = doc.availability_status == "off_duty"
        at_capacity = capacity_left <= 0
        eligible = (not is_off_duty) and (not at_capacity)

        score = 0
        if dept_match:
            score += 50
        if doc.availability_status == "available" and eligible:
            score += 30
        elif doc.availability_status == "busy" and eligible:
            score += 5
            if dept_match:
                conflicts.append(f"{doc.full_name} ({doc.specialization}) is currently marked busy.")
        elif is_off_duty:
            score -= 50
            if dept_match:
                conflicts.append(f"{doc.full_name} ({doc.specialization}) is off duty and ineligible.")
        if at_capacity:
            score -= 40
            if dept_match:
                conflicts.append(f"{doc.full_name} has reached maximum patient capacity ({active_load}/{doc.max_active_patients}).")
        score += min(20, capacity_left * 3)

        candidates.append({
            "doctor_id": doc.id,
            "doctor_code": doc.doctor_code,
            "full_name": doc.full_name,
            "specialization": doc.specialization,
            "department_id": doc.department_id,
            "department": dept_name,
            "availability_status": doc.availability_status,
            "active_patients": active_load,
            "max_active_patients": doc.max_active_patients,
            "dept_match": dept_match,
            "eligible": eligible,
            "fit_score": score,
        })

    candidates.sort(key=lambda c: (1 if c["eligible"] else 0, c["fit_score"]), reverse=True)
    eligible_candidates = [c for c in candidates if c["eligible"]]
    recommended = next(
        (c for c in eligible_candidates if c["availability_status"] == "available" and c["dept_match"]),
        next((c for c in eligible_candidates if c["availability_status"] == "available"), eligible_candidates[0] if eligible_candidates else None),
    )

    return {
        "agent": "Doctor Assignment Agent",
        "candidates": candidates[:5],
        "recommended_doctor": recommended,
        "conflicts": conflicts,
    }


def run_staff_scheduling_agent(db: Session, target_date: Optional[date] = None) -> Dict[str, Any]:
    """Check shift coverage, conflicts, workload distribution, and replacement staff candidates."""
    check_date = target_date or date.today()
    shifts = db.query(StaffShift).filter(StaffShift.shift_date == check_date).all()
    all_staff = db.query(Staff).filter(Staff.is_active.is_(True)).all()
    on_duty_staff = [s for s in all_staff if s.availability_status == "on_duty"]

    task_counts = {
        s.id: db.query(NursingTask).filter(NursingTask.assigned_nurse_id == s.id, NursingTask.status != "completed").count()
        for s in all_staff
    }

    seen_pairs = set()
    conflicts = []
    replacement_suggestions = []
    for sh in shifts:
        key = (sh.staff_id, sh.shift_date, sh.shift_type)
        if key in seen_pairs:
            staff_name = sh.staff.full_name if sh.staff else f"Staff #{sh.staff_id}"
            conflicts.append(f"Duplicate {sh.shift_type} shift detected for {staff_name} on {sh.shift_date}.")
        seen_pairs.add(key)

        if sh.attendance_status == "absent" and sh.staff:
            from app.services.staff_availability import find_overlapping_shift

            conflicts.append(f"{sh.staff.full_name} marked absent for {sh.shift_type} shift on {sh.shift_date}.")
            candidates = sorted(
                [
                    c for c in on_duty_staff
                    if c.id != sh.staff_id
                    and not find_overlapping_shift(db, c.id, sh.shift_date, sh.start_time, sh.end_time, exclude_shift_id=sh.id)
                    and (
                        c.department_id == sh.department_id or c.designation.lower() == sh.staff.designation.lower()
                    )
                ],
                key=lambda c: task_counts.get(c.id, 0),
            )
            if candidates:
                rep = candidates[0]
                replacement_suggestions.append({
                    "shift_id": sh.id,
                    "absent_staff_id": sh.staff_id,
                    "absent_staff_name": sh.staff.full_name,
                    "shift_type": sh.shift_type,
                    "shift_date": str(sh.shift_date),
                    "replacement_staff_id": rep.id,
                    "replacement_staff_name": rep.full_name,
                    "replacement_load": task_counts.get(rep.id, 0),
                })

    nursing_on_duty = sorted(
        [
            {
                "staff_id": s.id,
                "full_name": s.full_name,
                "designation": s.designation,
                "department_id": s.department_id,
                "pending_tasks": task_counts.get(s.id, 0),
            }
            for s in on_duty_staff
            if "nurse" in s.designation.lower()
        ],
        key=lambda x: x["pending_tasks"],
    )

    workload_redistribution = []
    if len(nursing_on_duty) >= 2:
        busiest = nursing_on_duty[-1]
        lightest = nursing_on_duty[0]
        if busiest["pending_tasks"] >= 3 and (busiest["pending_tasks"] - lightest["pending_tasks"]) >= 2:
            conflicts.append(
                f"Nursing workload imbalance: {busiest['full_name']} ({busiest['pending_tasks']} tasks) vs {lightest['full_name']} ({lightest['pending_tasks']} tasks)."
            )
            workload_redistribution.append({
                "from_staff_id": busiest["staff_id"],
                "from_staff_name": busiest["full_name"],
                "to_staff_id": lightest["staff_id"],
                "to_staff_name": lightest["full_name"],
                "from_tasks": busiest["pending_tasks"],
                "to_tasks": lightest["pending_tasks"],
            })

    if not nursing_on_duty:
        conflicts.append("No nursing staff currently flagged as on_duty for emergency coverage.")

    return {
        "agent": "Staff Scheduling Agent",
        "shift_date": str(check_date),
        "scheduled_shifts_count": len(shifts),
        "on_duty_count": len(on_duty_staff),
        "nursing_on_duty": nursing_on_duty,
        "replacement_suggestions": replacement_suggestions,
        "workload_redistribution": workload_redistribution,
        "workload": [
            {
                "staff_id": s.id,
                "staff_code": s.staff_code,
                "full_name": s.full_name,
                "designation": s.designation,
                "availability_status": s.availability_status,
                "pending_tasks": task_counts.get(s.id, 0),
            }
            for s in all_staff
        ],
        "conflicts": conflicts,
    }


def run_appointment_agent(db: Session) -> Dict[str, Any]:
    """Detect overlapping scheduled appointments for the same doctor."""
    appts = (
        db.query(Appointment)
        .filter(Appointment.status == "scheduled")
        .order_by(Appointment.doctor_id, Appointment.scheduled_at)
        .all()
    )
    conflicts = []
    for i in range(len(appts) - 1):
        a1, a2 = appts[i], appts[i + 1]
        if a1.doctor_id == a2.doctor_id:
            end1 = a1.scheduled_at + timedelta(minutes=a1.duration_minutes)
            if a2.scheduled_at < end1:
                conflicts.append({
                    "doctor_id": a1.doctor_id,
                    "appointment_1": a1.appointment_code,
                    "appointment_2": a2.appointment_code,
                    "message": f"Overlap between {a1.appointment_code} and {a2.appointment_code}.",
                })
    return {
        "agent": "Appointment Agent",
        "scheduled_count": len(appts),
        "conflicts": conflicts,
    }


def run_diagnostic_coordination_agent(db: Session) -> Dict[str, Any]:
    """Track pending/processing diagnostic orders, delays, and diagnostic equipment status."""
    now = datetime.now(timezone.utc)
    open_orders = (
        db.query(DiagnosticOrder)
        .filter(DiagnosticOrder.status.in_(["pending", "processing", "delayed"]))
        .all()
    )
    delayed = []
    for order in open_orders:
        due = order.due_at
        if due and due.tzinfo is None:
            due = due.replace(tzinfo=timezone.utc)
        if order.status == "delayed" or (due and due < now):
            delayed.append({
                "order_id": order.id,
                "order_code": order.order_code,
                "test_name": order.test_name,
                "priority": order.priority,
                "status": order.status,
            })
    faulty_equipment = db.query(Equipment).filter(Equipment.status.in_(["faulty", "maintenance"])).all()
    return {
        "agent": "Diagnostic Coordination Agent",
        "open_orders": len(open_orders),
        "delayed_orders": delayed,
        "unavailable_equipment": [
            {"code": eq.equipment_code, "name": eq.name, "status": eq.status} for eq in faulty_equipment
        ],
    }


def run_triage_support_agent(db: Session, visit_id: Optional[int] = None) -> Dict[str, Any]:
    """Organize intake & recorded observations for clinical staff triage review (no autonomous diagnosis)."""
    q = db.query(TriageRecord).filter(TriageRecord.assessment_status == "pending")
    if visit_id:
        q = q.filter(TriageRecord.visit_id == visit_id)
    pending = q.all()
    return {
        "agent": "Triage Support Agent",
        "pending_confirmations": len(pending),
        "cases": [
            {
                "triage_id": t.id,
                "visit_id": t.visit_id,
                "staff_priority": t.staff_priority,
                "vitals": f"BP {t.blood_pressure or '-'}, HR {t.heart_rate or '-'}, SpO2 {t.spo2 or '-'}%",
            }
            for t in pending
        ],
        "guardrail": "Priority confirmation strictly remains with qualified medical staff.",
    }


def run_department_routing_agent(db: Session, visit_id: int) -> Dict[str, Any]:
    """Recommend a hospital department from visit complaint and current department doctor availability."""
    visit = db.query(Visit).filter(Visit.id == visit_id).first()
    if not visit:
        return {"agent": "Department Routing Agent", "error": "Visit not found"}

    complaint = (visit.chief_complaint or "").lower()
    keyword_map = [
        (["chest", "cardiac", "heart", "hypertension", "bp", "palpitation"], "CRD"),
        (["trauma", "accident", "emergency", "bleeding", "unconscious", "shock"], "EMG"),
        (["fracture", "bone", "joint", "knee", "orthopedic", "forearm"], "ORT"),
        (["child", "pediatric", "infant", "baby"], "PED"),
    ]
    target_code = "GEN"
    matched_reason = "General internal medicine evaluation"
    for keywords, code in keyword_map:
        if any(k in complaint for k in keywords):
            target_code = code
            matched_reason = f"Chief complaint matched clinical routing keywords for {code}"
            break

    dept = db.query(Department).filter(Department.code == target_code).first()
    if not dept:
        dept = db.query(Department).first()

    avail_docs = (
        db.query(Doctor)
        .filter(Doctor.department_id == dept.id, Doctor.availability_status == "available")
        .count()
        if dept
        else 0
    )
    return {
        "agent": "Department Routing Agent",
        "visit_id": visit.id,
        "recommended_department_id": dept.id if dept else None,
        "recommended_department_name": dept.name if dept else "General Medicine",
        "available_doctors_in_dept": avail_docs,
        "reason": matched_reason,
    }


def run_discharge_followup_agent(db: Session, visit_id: int) -> Dict[str, Any]:
    """Verify discharge readiness (pending labs, active bed allocation) and prepare follow-up checklist."""
    visit = db.query(Visit).filter(Visit.id == visit_id).first()
    if not visit:
        return {"agent": "Discharge and Follow-up Agent", "error": "Visit not found"}

    pending_labs = (
        db.query(DiagnosticOrder)
        .filter(DiagnosticOrder.visit_id == visit.id, DiagnosticOrder.status != "completed")
        .all()
    )
    active_bed = (
        db.query(BedAllocation)
        .filter(BedAllocation.visit_id == visit.id, BedAllocation.status == "active")
        .first()
    )
    doctor_approved = bool(getattr(visit, "discharge_approved_at", None))
    blockers = []
    if not doctor_approved:
        blockers.append("Awaiting attending doctor discharge approval.")
    if pending_labs:
        blockers.append(f"{len(pending_labs)} diagnostic order(s) not yet completed.")
    return {
        "agent": "Discharge and Follow-up Agent",
        "visit_id": visit.id,
        "visit_code": visit.visit_code,
        "doctor_approved": doctor_approved,
        "ready_for_discharge": len(blockers) == 0,
        "blockers": blockers,
        "active_bed_number": active_bed.bed.bed_number if (active_bed and active_bed.bed) else None,
        "recommended_followup_days": 7 if visit.visit_type == "emergency" else 14,
    }


def run_pharmacy_monitoring_agent(db: Session) -> Dict[str, Any]:
    """Detect low-stock medicines and batches expiring within 45 days."""
    today = date.today()
    near_cutoff = today + timedelta(days=45)
    medicines = db.query(Medicine).all()
    alerts = []

    for med in medicines:
        usable_qty = sum(b.quantity for b in med.batches if b.expiry_date >= today)
        if usable_qty <= med.reorder_level:
            alerts.append({
                "type": "low_stock",
                "medicine": med.name,
                "usable_quantity": usable_qty,
                "reorder_level": med.reorder_level,
            })
        for batch in med.batches:
            if batch.quantity > 0 and batch.expiry_date <= near_cutoff:
                alerts.append({
                    "type": "expired" if batch.expiry_date < today else "near_expiry",
                    "medicine": med.name,
                    "batch_number": batch.batch_number,
                    "quantity": batch.quantity,
                    "expiry_date": str(batch.expiry_date),
                })

    return {
        "agent": "Pharmacy Monitoring Agent",
        "alert_count": len(alerts),
        "alerts": alerts,
    }


def run_ambulance_coordination_agent(db: Session) -> Dict[str, Any]:
    """Check fleet availability for emergency transport."""
    ambulances = db.query(Ambulance).filter(Ambulance.is_active.is_(True)).all()
    available = [
        {"id": a.id, "vehicle_number": a.vehicle_number, "type": a.ambulance_type, "location": a.current_location}
        for a in ambulances
        if a.availability_status == "available"
    ]
    return {
        "agent": "Ambulance Coordination Agent",
        "total_active": len(ambulances),
        "available_count": len(available),
        "available_units": available,
    }


def run_knowledge_retrieval_agent(db: Session, query: str, user_role: str) -> Dict[str, Any]:
    """Retrieve approved hospital SOPs obeying role-level document access."""
    return search_authorized_knowledge(db, query=query, user_role=user_role, top_k=3)
