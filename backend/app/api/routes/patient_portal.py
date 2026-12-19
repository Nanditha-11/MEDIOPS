import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.permissions import RoleName, require_roles
from app.database.connection import get_db
from app.models import (
    Appointment, Bed, BedAllocation, BillingRecord, DiagnosticOrder,
    DiagnosticResult, Doctor, DoctorAssignment, Patient, PatientIntake,
    TriageRecord, Visit,
)
from app.models.auth import User
from app.api.routes.billing import serialize_bill

router = APIRouter(prefix="/patient-portal", tags=["Patient Portal"])


@router.get("/my-record")
def get_my_patient_record(
    current_user: User = Depends(require_roles(RoleName.PATIENT)),
    db: Session = Depends(get_db),
):
    patient = db.query(Patient).filter(Patient.user_id == current_user.id).first()
    if not patient:
        raise HTTPException(
            status_code=404,
            detail="No patient medical profile is linked to this portal account yet.",
        )

    visits = (
        db.query(Visit)
        .filter(Visit.patient_id == patient.id)
        .order_by(Visit.admitted_at.desc())
        .all()
    )

    visit_records = []
    all_medicines = []
    for v in visits:
        intake = db.query(PatientIntake).filter(PatientIntake.visit_id == v.id).first()
        triage = (
            db.query(TriageRecord)
            .filter(TriageRecord.visit_id == v.id)
            .order_by(TriageRecord.created_at.desc())
            .first()
        )
        assignments = (
            db.query(DoctorAssignment)
            .filter(DoctorAssignment.visit_id == v.id)
            .order_by(DoctorAssignment.assigned_at.desc())
            .all()
        )
        bed_alloc = (
            db.query(BedAllocation)
            .filter(BedAllocation.visit_id == v.id)
            .order_by(BedAllocation.allocated_at.desc())
            .first()
        )

        meds = []
        if v.prescribed_medicines_json:
            try:
                meds = json.loads(v.prescribed_medicines_json)
            except Exception:
                meds = []
        for m in meds:
            all_medicines.append({**m, "visit_code": v.visit_code})

        if intake and intake.current_medications:
            for m_name in [x.strip() for x in intake.current_medications.split(",") if x.strip()]:
                if not any(existing["name"].lower() == m_name.lower() for existing in all_medicines):
                    all_medicines.append({
                        "name": m_name,
                        "dosage": "As recorded during admission intake",
                        "duration": "Ongoing",
                        "purpose": "Pre-admission medication",
                        "status": "Reported at Intake",
                        "visit_code": v.visit_code,
                    })

        bed_info = None
        if bed_alloc and bed_alloc.bed:
            bed_info = {
                "bed_number": bed_alloc.bed.bed_number,
                "ward_name": bed_alloc.bed.ward.name if bed_alloc.bed.ward else "",
                "ward_type": bed_alloc.bed.ward.ward_type if bed_alloc.bed.ward else "",
                "floor": bed_alloc.bed.ward.floor if bed_alloc.bed.ward else "",
                "status": bed_alloc.status,
                "allocated_at": bed_alloc.allocated_at.isoformat() if bed_alloc.allocated_at else None,
                "released_at": bed_alloc.released_at.isoformat() if bed_alloc.released_at else None,
            }

        visit_records.append({
            "id": v.id,
            "visit_code": v.visit_code,
            "visit_type": v.visit_type,
            "department": v.department.name if v.department else "General",
            "chief_complaint": v.chief_complaint,
            "diagnosis_summary": v.diagnosis_summary or "Under clinical evaluation",
            "status": v.status,
            "discharge_status": getattr(v, "discharge_status", "discharged" if v.status == "discharged" else "admitted"),
            "discharge_approved_at": v.discharge_approved_at.isoformat() if getattr(v, "discharge_approved_at", None) else None,
            "admitted_at": v.admitted_at.isoformat() if v.admitted_at else None,
            "discharged_at": v.discharged_at.isoformat() if v.discharged_at else None,
            "consulted_doctors": [
                {
                    "doctor_name": a.doctor.full_name if a.doctor else "",
                    "specialization": a.doctor.specialization if a.doctor else "",
                    "qualification": a.doctor.qualification if a.doctor else "",
                    "reason": a.assignment_reason,
                    "status": a.status,
                    "assigned_at": a.assigned_at.isoformat() if a.assigned_at else None,
                }
                for a in assignments
            ],
            "bed_allocation": bed_info,
            "vitals_summary": (
                {
                    "priority": triage.staff_priority,
                    "temperature_c": triage.temperature_c,
                    "blood_pressure": triage.blood_pressure,
                    "heart_rate": triage.heart_rate,
                    "spo2": triage.spo2,
                    "observations": triage.observations,
                }
                if triage
                else None
            ),
            "allergies": intake.allergies if intake else None,
        })

    # Appointments
    appts = (
        db.query(Appointment)
        .filter(Appointment.patient_id == patient.id)
        .order_by(Appointment.scheduled_at.desc())
        .all()
    )
    appointments_list = [
        {
            "id": a.id,
            "appointment_code": a.appointment_code,
            "doctor_name": a.doctor.full_name if a.doctor else "",
            "specialization": a.doctor.specialization if a.doctor else "",
            "scheduled_at": a.scheduled_at.isoformat() if a.scheduled_at else None,
            "reason": a.reason,
            "status": a.status,
        }
        for a in appts
    ]

    # Diagnostic Tests & Results
    orders = (
        db.query(DiagnosticOrder)
        .filter(DiagnosticOrder.patient_id == patient.id)
        .order_by(DiagnosticOrder.created_at.desc())
        .all()
    )
    tests_list = []
    for o in orders:
        res = (
            db.query(DiagnosticResult)
            .filter(DiagnosticResult.order_id == o.id)
            .order_by(DiagnosticResult.recorded_at.desc())
            .first()
        )
        doc = db.query(Doctor).filter(Doctor.id == o.ordered_by_doctor_id).first() if o.ordered_by_doctor_id else None
        has_file = bool(res and getattr(res, "report_file_name", None))
        rep_status = getattr(res, "report_status", "pending") if res else "pending"
        # Uploaded reports remain hidden from the patient until explicitly released by the authorized Doctor
        patient_visible_result = bool(res and (not has_file or rep_status == "released"))
        tests_list.append({
            "id": o.id,
            "order_code": o.order_code,
            "test_name": o.test_name,
            "test_category": o.test_category,
            "priority": o.priority,
            "status": o.status,
            "report_status": rep_status,
            "result_id": res.id if (res and patient_visible_result) else None,
            "report_file_name": res.report_file_name if (res and patient_visible_result) else None,
            "can_download_report": bool(res and patient_visible_result and getattr(res, "report_file_path", None)),
            "ordered_by": doc.full_name if doc else "Attending Physician",
            "created_at": o.created_at.isoformat() if o.created_at else None,
            "result_summary": res.result_summary if patient_visible_result else None,
            "findings": res.findings if patient_visible_result else None,
            "report_reference": res.report_reference if patient_visible_result else None,
            "recorded_at": res.recorded_at.isoformat() if (patient_visible_result and res and res.recorded_at) else None,
        })

    # Billing Records
    bills = (
        db.query(BillingRecord)
        .filter(BillingRecord.patient_id == patient.id)
        .order_by(BillingRecord.created_at.desc())
        .all()
    )
    bills_list = [serialize_bill(db, b) for b in bills]

    return {
        "patient": {
            "id": patient.id,
            "patient_code": patient.patient_code,
            "full_name": patient.full_name,
            "age": patient.age,
            "gender": patient.gender,
            "blood_group": patient.blood_group,
            "contact_number": patient.contact_number,
            "address": patient.address,
            "emergency_contact_name": patient.emergency_contact_name,
            "emergency_contact_phone": patient.emergency_contact_phone,
            "insurance_provider": patient.insurance_provider,
            "insurance_policy_number": patient.insurance_policy_number,
        },
        "visits": visit_records,
        "appointments": appointments_list,
        "tests": tests_list,
        "medicines": all_medicines,
        "bills": bills_list,
    }
