from datetime import datetime, timezone
from pathlib import Path
import re
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from app.config import get_settings
from app.utils.validators import ensure_email_is_unique, normalize_and_validate_email, normalize_and_validate_phone

from app.core.permissions import (
    RoleName, ensure_patient_record_access, get_doctor_allowed_patient_ids, get_user_role_name, require_roles,
)
from app.database.connection import get_db
from app.models import (
    Department, DepartmentRouting, Doctor, DoctorAssignment, Patient, PatientDocument, PatientIntake, TriageRecord, Visit,
)
from app.models.auth import User
from app.utils.audit import create_notification, log_audit
from app.services.notification_service import create_patient_notification

router = APIRouter(prefix="/patients", tags=["Patients & Intake"])


class PatientCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    age: int = Field(..., ge=0, le=130)
    gender: str = Field(..., min_length=1, max_length=20)
    blood_group: Optional[str] = None
    contact_number: str = Field(..., min_length=10, max_length=15)
    email: Optional[str] = None
    address: str = Field(..., min_length=3)
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    insurance_provider: Optional[str] = None
    insurance_policy_number: Optional[str] = None
    # Initial visit & intake details
    department_id: Optional[int] = None
    doctor_id: Optional[int] = None
    visit_type: str = "outpatient"
    chief_complaint: Optional[str] = None
    arrival_mode: str = "walk_in"
    allergies: Optional[str] = None
    medical_history_notes: Optional[str] = None
    current_medications: Optional[str] = None

    @field_validator("contact_number")
    @classmethod
    def check_phone(cls, v: str) -> str:
        return normalize_and_validate_phone(v, required=True)

    @field_validator("emergency_contact_phone")
    @classmethod
    def check_emergency_phone(cls, v: Optional[str]) -> Optional[str]:
        return normalize_and_validate_phone(v, required=False)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: Optional[str]) -> Optional[str]:
        return normalize_and_validate_email(v, required=False)


class PatientUpdate(BaseModel):
    full_name: Optional[str] = None
    age: Optional[int] = Field(None, ge=0, le=130)
    gender: Optional[str] = None
    blood_group: Optional[str] = None
    contact_number: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    insurance_provider: Optional[str] = None
    insurance_policy_number: Optional[str] = None

    @field_validator("contact_number", "emergency_contact_phone")
    @classmethod
    def check_optional_phones(cls, v: Optional[str]) -> Optional[str]:
        return normalize_and_validate_phone(v, required=False)

    @field_validator("email")
    @classmethod
    def check_optional_email(cls, v: Optional[str]) -> Optional[str]:
        return normalize_and_validate_email(v, required=False)


class VisitCreate(BaseModel):
    department_id: Optional[int] = None
    doctor_id: Optional[int] = None
    visit_type: str = "outpatient"
    chief_complaint: Optional[str] = None
    arrival_mode: str = "walk_in"
    allergies: Optional[str] = None
    medical_history_notes: Optional[str] = None
    current_medications: Optional[str] = None


def assign_department_doctor_for_visit(
    db: Session,
    actor_user_id: Optional[int],
    patient: Patient,
    visit: Visit,
    explicit_doctor_id: Optional[int] = None,
) -> Optional[Doctor]:
    """Create DepartmentRouting (if department present) and auto/explicit DoctorAssignment for a visit."""
    dept = (
        db.query(Department).filter(Department.id == visit.department_id).first()
        if visit.department_id
        else None
    )

    if dept and not db.query(DepartmentRouting).filter(DepartmentRouting.visit_id == visit.id).first():
        db.add(
            DepartmentRouting(
                visit_id=visit.id,
                patient_id=patient.id,
                recommended_department_id=dept.id,
                confirmed_department_id=dept.id,
                routing_reason=f"Selected at registration: {visit.chief_complaint}",
                status="confirmed",
                confirmed_by_id=actor_user_id,
            )
        )

    chosen_doc: Optional[Doctor] = None
    if explicit_doctor_id:
        chosen_doc = db.query(Doctor).filter(Doctor.id == explicit_doctor_id, Doctor.is_active.is_(True)).first()
        if not chosen_doc:
            raise HTTPException(status_code=404, detail="Selected doctor not found.")
        if chosen_doc.availability_status == "off_duty":
            raise HTTPException(status_code=400, detail=f"{chosen_doc.full_name} is currently off duty.")
    elif dept:
        dept_doctors = (
            db.query(Doctor)
            .filter(Doctor.department_id == dept.id, Doctor.is_active.is_(True))
            .order_by(Doctor.id.asc())
            .all()
        )
        if dept_doctors:
            scored = []
            for d in dept_doctors:
                active_load = (
                    db.query(DoctorAssignment)
                    .filter(DoctorAssignment.doctor_id == d.id, DoctorAssignment.status == "active")
                    .count()
                )
                # Rank: available & under capacity (0), busy & under capacity (1), available/busy at cap (2), off_duty fallback (3)
                if d.availability_status == "off_duty":
                    tier = 3
                elif d.availability_status == "available" and active_load < d.max_active_patients:
                    tier = 0
                elif active_load < d.max_active_patients:
                    tier = 1
                else:
                    tier = 2
                scored.append((tier, active_load, d.id, d))
            scored.sort(key=lambda item: (item[0], item[1], item[2]))
            chosen_doc = scored[0][3]

    if chosen_doc:
        existing_assign = (
            db.query(DoctorAssignment)
            .filter(
                DoctorAssignment.visit_id == visit.id,
                DoctorAssignment.doctor_id == chosen_doc.id,
                DoctorAssignment.status == "active",
            )
            .first()
        )
        if not existing_assign:
            db.add(
                DoctorAssignment(
                    visit_id=visit.id,
                    patient_id=patient.id,
                    doctor_id=chosen_doc.id,
                    assignment_reason=f"Assigned via {dept.name if dept else chosen_doc.specialization} ({visit.chief_complaint})",
                    status="active",
                    assigned_by_id=actor_user_id,
                )
            )
            create_notification(
                db,
                category="doctor",
                severity="normal",
                title=f"New Patient Assigned: {patient.full_name} ({patient.patient_code})",
                message=f"Assigned to {chosen_doc.full_name} for {visit.visit_code}: {visit.chief_complaint}.",
                user_id=chosen_doc.user_id,
                target_role=None if chosen_doc.user_id else RoleName.DOCTOR,
            )
    return chosen_doc


@router.get("")
def list_patients(
    search: Optional[str] = Query(None),
    include_archived: bool = False,
    user: User = Depends(
        require_roles(
            RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE,
            RoleName.RECEPTIONIST, RoleName.LAB_STAFF, RoleName.HOSPITAL_MANAGER,
        )
    ),
    db: Session = Depends(get_db),
):
    q = db.query(Patient)
    if not include_archived:
        q = q.filter(Patient.is_archived.is_(False))
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            or_(
                Patient.full_name.ilike(like),
                Patient.patient_code.ilike(like),
                Patient.contact_number.ilike(like),
            )
        )

    allowed_ids = get_doctor_allowed_patient_ids(user, db)
    if allowed_ids is not None:
        q = q.filter(Patient.id.in_(allowed_ids)) if allowed_ids else q.filter(Patient.id == -1)

    patients = q.order_by(Patient.id.desc()).all()
    results = []
    for p in patients:
        latest_visit = db.query(Visit).filter(Visit.patient_id == p.id).order_by(Visit.admitted_at.desc()).first()
        assigned_doctor_name = ""
        if latest_visit:
            assign_q = db.query(DoctorAssignment).filter(
                DoctorAssignment.visit_id == latest_visit.id,
                DoctorAssignment.status == "active",
            )
            if allowed_ids is not None:
                my_doc = db.query(Doctor).filter(Doctor.user_id == user.id).first()
                if my_doc:
                    assign_q = assign_q.filter(DoctorAssignment.doctor_id == my_doc.id)
            active_assigns = assign_q.all()
            doc_names = [a.doctor.full_name for a in active_assigns if a.doctor]
            assigned_doctor_name = ", ".join(doc_names)
        results.append({
            "id": p.id,
            "patient_code": p.patient_code,
            "full_name": p.full_name,
            "age": p.age,
            "gender": p.gender,
            "blood_group": p.blood_group,
            "contact_number": p.contact_number,
            "email": p.email,
            "address": p.address,
            "emergency_contact_name": p.emergency_contact_name,
            "emergency_contact_phone": p.emergency_contact_phone,
            "insurance_provider": p.insurance_provider,
            "insurance_policy_number": p.insurance_policy_number,
            "is_synthetic_demo": p.is_synthetic_demo,
            "is_archived": p.is_archived,
            "latest_visit_status": latest_visit.status if latest_visit else "none",
            "latest_discharge_status": (
                getattr(latest_visit, "discharge_status", None)
                or ("discharged" if latest_visit.status == "discharged" else "admitted")
            )
            if latest_visit
            else "none",
            "latest_visit_id": latest_visit.id if latest_visit else None,
            "latest_department": latest_visit.department.name if latest_visit and latest_visit.department else None,
            "latest_complaint": latest_visit.chief_complaint if latest_visit else None,
            "assigned_doctor_name": assigned_doctor_name or None,
            "created_at": p.created_at.isoformat() if p.created_at else None,
        })
    return results


@router.post("")
def register_patient(
    payload: PatientCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.RECEPTIONIST, RoleName.NURSE)),
    db: Session = Depends(get_db),
):
    if payload.email:
        ensure_email_is_unique(db, payload.email)

    count = db.query(Patient).count() + 1
    code = f"PAT-{datetime.now(timezone.utc).year}-{count:03d}"
    while db.query(Patient).filter(Patient.patient_code == code).first():
        count += 1
        code = f"PAT-{datetime.now(timezone.utc).year}-{count:03d}"

    patient = Patient(
        patient_code=code,
        full_name=payload.full_name,
        age=payload.age,
        gender=payload.gender,
        blood_group=payload.blood_group,
        contact_number=payload.contact_number,
        email=payload.email,
        address=payload.address,
        emergency_contact_name=payload.emergency_contact_name,
        emergency_contact_phone=payload.emergency_contact_phone,
        insurance_provider=payload.insurance_provider,
        insurance_policy_number=payload.insurance_policy_number,
        is_synthetic_demo=True,
    )
    db.add(patient)
    db.flush()

    visit_id = None
    assigned_doc = None
    dept_name = None
    complaint_text = (payload.chief_complaint or "").strip()
    dept_id = payload.department_id
    if not dept_id and payload.doctor_id:
        explicit_doc = db.query(Doctor).filter(Doctor.id == payload.doctor_id).first()
        if explicit_doc:
            dept_id = explicit_doc.department_id

    if complaint_text or dept_id or payload.doctor_id:
        dept = db.query(Department).filter(Department.id == dept_id).first() if dept_id else None
        dept_name = dept.name if dept else None
        if not complaint_text:
            complaint_text = f"{dept.name} Consultation" if dept else "General Clinical Evaluation"
        v_count = db.query(Visit).count() + 1
        v_code = f"VIS-{datetime.now(timezone.utc).year}-{v_count:03d}"
        while db.query(Visit).filter(Visit.visit_code == v_code).first():
            v_count += 1
            v_code = f"VIS-{datetime.now(timezone.utc).year}-{v_count:03d}"
        visit = Visit(
            visit_code=v_code,
            patient_id=patient.id,
            department_id=dept_id,
            visit_type=payload.visit_type,
            chief_complaint=complaint_text,
            status="active",
            created_by_id=user.id,
        )
        db.add(visit)
        db.flush()
        visit_id = visit.id

        intake_complete = bool(payload.allergies is not None and payload.medical_history_notes)
        db.add(
            PatientIntake(
                visit_id=visit.id,
                patient_id=patient.id,
                arrival_mode=payload.arrival_mode,
                allergies=payload.allergies or "",
                medical_history_notes=payload.medical_history_notes or "",
                current_medications=payload.current_medications or "",
                intake_complete=intake_complete,
                recorded_by_id=user.id,
            )
        )
        assigned_doc = assign_department_doctor_for_visit(
            db, user.id, patient, visit, explicit_doctor_id=payload.doctor_id
        )
        create_patient_notification(
            db,
            patient_id=patient.id,
            notification_type="Admission",
            title=f"Hospital Visit Registered: {v_code}",
            message=(
                f"Your {payload.visit_type} visit ({v_code})"
                f"{f' in {dept_name}' if dept_name else ''} has been registered at MEDIOPS"
                f"{f' and assigned to {assigned_doc.full_name}' if assigned_doc else ''}."
            ),
            created_by=user.id,
            source_module="admission",
            reference_id=v_code,
        )

    create_patient_notification(
        db,
        patient_id=patient.id,
        notification_type="General Announcement",
        title=f"Patient Registration Confirmed ({code})",
        message=f"Welcome {patient.full_name}. Your MEDIOPS Patient ID is {code}.",
        created_by=user.id,
        source_module="patient_registration",
        reference_id=code,
    )
    log_audit(
        db,
        user,
        "PATIENT_REGISTERED",
        "Patient",
        code,
        f"Registered patient {patient.full_name}"
        + (f" ({dept_name} -> {assigned_doc.full_name})" if assigned_doc else ""),
    )
    db.commit()
    db.refresh(patient)
    return {
        "id": patient.id,
        "patient_code": patient.patient_code,
        "full_name": patient.full_name,
        "visit_id": visit_id,
        "department_name": dept_name,
        "assigned_doctor_id": assigned_doc.id if assigned_doc else None,
        "assigned_doctor_name": assigned_doc.full_name if assigned_doc else None,
        "message": (
            f"Patient registered and assigned to {assigned_doc.full_name}"
            f"{f' ({dept_name})' if dept_name else ''}."
            if assigned_doc
            else "Patient registered successfully."
        ),
    }


@router.get("/{patient_id}")
def get_patient_detail(
    patient_id: int,
    user: User = Depends(
        require_roles(
            RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE,
            RoleName.RECEPTIONIST, RoleName.LAB_STAFF,
        )
    ),
    db: Session = Depends(get_db),
):
    ensure_patient_record_access(user, patient_id, db)
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")

    role = get_user_role_name(user)
    visits = db.query(Visit).filter(Visit.patient_id == patient.id).order_by(Visit.admitted_at.desc()).all()
    visit_list = []
    for v in visits:
        intake = v.intake
        triage = (
            db.query(TriageRecord)
            .filter(TriageRecord.visit_id == v.id)
            .order_by(TriageRecord.created_at.desc())
            .first()
        )
        visit_item = {
            "id": v.id,
            "visit_code": v.visit_code,
            "visit_type": v.visit_type,
            "department": v.department.name if v.department else None,
            "chief_complaint": v.chief_complaint,
            "status": v.status,
            "admitted_at": v.admitted_at.isoformat() if v.admitted_at else None,
        }
        if role in {RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE}:
            visit_item["intake"] = (
                {
                    "arrival_mode": intake.arrival_mode,
                    "allergies": intake.allergies,
                    "medical_history_notes": intake.medical_history_notes,
                    "current_medications": intake.current_medications,
                    "intake_complete": intake.intake_complete,
                }
                if intake
                else None
            )
            visit_item["latest_triage"] = (
                {
                    "priority": triage.staff_priority,
                    "status": triage.assessment_status,
                    "observations": triage.observations,
                    "vitals": f"BP {triage.blood_pressure or '-'}, HR {triage.heart_rate or '-'}, SpO2 {triage.spo2 or '-'}%",
                }
                if triage
                else None
            )
        visit_list.append(visit_item)

    return {
        "id": patient.id,
        "patient_code": patient.patient_code,
        "full_name": patient.full_name,
        "age": patient.age,
        "gender": patient.gender,
        "blood_group": patient.blood_group,
        "contact_number": patient.contact_number,
        "email": patient.email,
        "address": patient.address,
        "emergency_contact_name": patient.emergency_contact_name,
        "emergency_contact_phone": patient.emergency_contact_phone,
        "insurance_provider": patient.insurance_provider,
        "insurance_policy_number": patient.insurance_policy_number,
        "is_synthetic_demo": patient.is_synthetic_demo,
        "is_archived": patient.is_archived,
        "visits": visit_list,
    }


@router.put("/{patient_id}")
def update_patient(
    patient_id: int,
    payload: PatientUpdate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.RECEPTIONIST, RoleName.NURSE)),
    db: Session = Depends(get_db),
):
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")
    updates = payload.model_dump(exclude_unset=True)
    if updates.get("email"):
        ensure_email_is_unique(db, updates["email"], exclude_patient_id=patient_id, exclude_user_id=patient.user_id)
    for field, value in updates.items():
        setattr(patient, field, value)
    log_audit(db, user, "PATIENT_UPDATED", "Patient", patient.patient_code, f"Updated demographics for {patient.full_name}")
    db.commit()
    return {"message": "Patient updated successfully."}


@router.post("/{patient_id}/archive")
def archive_patient(
    patient_id: int,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.RECEPTIONIST)),
    db: Session = Depends(get_db),
):
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")
    patient.is_archived = not patient.is_archived
    log_audit(db, user, "PATIENT_ARCHIVE_TOGGLED", "Patient", patient.patient_code, f"Archived={patient.is_archived}")
    db.commit()
    return {"message": f"Patient {'archived' if patient.is_archived else 'restored'}.", "is_archived": patient.is_archived}


class EmergencyAccessRequest(BaseModel):
    justification: str = Field(..., min_length=10, max_length=500)


@router.post("/{patient_id}/emergency-access")
def emergency_break_glass_access(
    patient_id: int,
    payload: EmergencyAccessRequest,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE)),
    db: Session = Depends(get_db),
):
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")

    create_notification(
        db,
        category="security",
        severity="critical",
        title=f"Emergency Break-Glass Access: {patient.patient_code}",
        message=f"{user.full_name} ({user.role.name}) accessed {patient.full_name}. Justification: {payload.justification}",
        target_role=RoleName.ADMIN,
    )
    log_audit(
        db,
        user,
        "EMERGENCY_BREAK_GLASS_ACCESS",
        "Patient",
        patient.patient_code,
        f"Emergency justification: {payload.justification}",
    )
    db.commit()

    visits = db.query(Visit).filter(Visit.patient_id == patient.id).order_by(Visit.admitted_at.desc()).all()
    return {
        "patient_code": patient.patient_code,
        "full_name": patient.full_name,
        "age": patient.age,
        "gender": patient.gender,
        "blood_group": patient.blood_group,
        "latest_visit": (
            {
                "visit_code": visits[0].visit_code,
                "chief_complaint": visits[0].chief_complaint,
                "diagnosis_summary": visits[0].diagnosis_summary,
                "status": visits[0].status,
            }
            if visits
            else None
        ),
        "audit_logged": True,
    }


@router.post("/{patient_id}/visits")
def create_visit(
    patient_id: int,
    payload: VisitCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.RECEPTIONIST, RoleName.NURSE, RoleName.DOCTOR)),
    db: Session = Depends(get_db),
):
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")

    dept_id = payload.department_id
    explicit_doc_id = payload.doctor_id
    if get_user_role_name(user) == RoleName.DOCTOR and not explicit_doc_id:
        my_doc = db.query(Doctor).filter(Doctor.user_id == user.id).first()
        if my_doc:
            explicit_doc_id = my_doc.id
            dept_id = dept_id or my_doc.department_id
    if not dept_id and explicit_doc_id:
        doc_obj = db.query(Doctor).filter(Doctor.id == explicit_doc_id).first()
        if doc_obj:
            dept_id = doc_obj.department_id

    dept = db.query(Department).filter(Department.id == dept_id).first() if dept_id else None
    complaint_text = (payload.chief_complaint or "").strip()
    if not complaint_text:
        complaint_text = f"{dept.name} Consultation" if dept else "Clinical Consultation"

    v_count = db.query(Visit).count() + 1
    v_code = f"VIS-{datetime.now(timezone.utc).year}-{v_count:03d}"
    while db.query(Visit).filter(Visit.visit_code == v_code).first():
        v_count += 1
        v_code = f"VIS-{datetime.now(timezone.utc).year}-{v_count:03d}"
    visit = Visit(
        visit_code=v_code,
        patient_id=patient.id,
        department_id=dept_id,
        visit_type=payload.visit_type,
        chief_complaint=complaint_text,
        status="active",
        created_by_id=user.id,
    )
    db.add(visit)
    db.flush()
    db.add(
        PatientIntake(
            visit_id=visit.id,
            patient_id=patient.id,
            arrival_mode=payload.arrival_mode,
            allergies=payload.allergies or "",
            medical_history_notes=payload.medical_history_notes or "",
            current_medications=payload.current_medications or "",
            intake_complete=bool(payload.medical_history_notes),
            recorded_by_id=user.id,
        )
    )
    assigned_doc = assign_department_doctor_for_visit(
        db, user.id, patient, visit, explicit_doctor_id=explicit_doc_id
    )
    create_patient_notification(
        db,
        patient_id=patient.id,
        notification_type="Admission",
        title=f"Hospital Visit Registered: {v_code}",
        message=(
            f"Your {payload.visit_type} visit ({v_code})"
            f"{f' in {dept.name}' if dept else ''} has been registered at MEDIOPS"
            f"{f' and assigned to {assigned_doc.full_name}' if assigned_doc else ''}."
        ),
        created_by=user.id,
        source_module="admission",
        reference_id=v_code,
    )
    log_audit(
        db,
        user,
        "VISIT_CREATED",
        "Visit",
        v_code,
        f"Recorded visit for {patient.full_name}" + (f" -> {assigned_doc.full_name}" if assigned_doc else ""),
    )
    db.commit()
    return {
        "id": visit.id,
        "visit_code": visit.visit_code,
        "assigned_doctor_id": assigned_doc.id if assigned_doc else None,
        "assigned_doctor_name": assigned_doc.full_name if assigned_doc else None,
        "message": (
            f"Visit recorded and assigned to {assigned_doc.full_name}."
            if assigned_doc
            else "Visit recorded."
        ),
    }


@router.get("/{patient_id}/documents")
def list_patient_documents(
    patient_id: int,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.RECEPTIONIST, RoleName.PATIENT)),
    db: Session = Depends(get_db),
):
    role = get_user_role_name(user)
    if role == RoleName.PATIENT:
        own = db.query(Patient).filter(Patient.user_id == user.id).first()
        if not own or own.id != patient_id:
            raise HTTPException(status_code=403, detail="Patients can only view their own medical documents.")
    else:
        ensure_patient_record_access(user, patient_id, db)

    docs = (
        db.query(PatientDocument)
        .filter(PatientDocument.patient_id == patient_id, PatientDocument.is_archived.is_(False))
        .order_by(PatientDocument.created_at.desc())
        .all()
    )
    return [
        {
            "id": d.id,
            "patient_id": d.patient_id,
            "visit_id": d.visit_id,
            "category": d.category,
            "title": d.title,
            "filename": d.filename,
            "version": d.version,
            "created_at": d.created_at.isoformat() if d.created_at else None,
        }
        for d in docs
    ]


@router.post("/{patient_id}/documents")
async def upload_patient_document(
    patient_id: int,
    title: str = Form(...),
    category: str = Form("Clinical Note"),
    visit_id: Optional[int] = Form(None),
    file: UploadFile = File(...),
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.RECEPTIONIST)),
    db: Session = Depends(get_db),
):
    ensure_patient_record_access(user, patient_id, db)
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")

    clean_title = title.strip()
    if len(clean_title) < 2:
        raise HTTPException(status_code=422, detail="Document title must be at least 2 characters.")

    latest_ver = (
        db.query(PatientDocument)
        .filter(PatientDocument.patient_id == patient_id, PatientDocument.title == clean_title)
        .order_by(PatientDocument.version.desc())
        .first()
    )
    next_version = (latest_ver.version + 1) if latest_ver else 1

    docs_dir = get_settings().resolved_upload_dir / "patient_docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(file.filename or "record.pdf").name)
    stored_path = docs_dir / f"pat_{patient_id}_v{next_version}_{safe_name}"
    content = await file.read()
    stored_path.write_bytes(content)

    doc = PatientDocument(
        patient_id=patient_id,
        visit_id=visit_id,
        category=category.strip(),
        title=clean_title,
        filename=safe_name,
        file_path=str(stored_path),
        version=next_version,
        uploaded_by_id=user.id,
    )
    db.add(doc)
    db.flush()
    log_audit(db, user, "PATIENT_DOCUMENT_UPLOADED", "PatientDocument", str(doc.id), f"{clean_title} v{next_version} for {patient.patient_code}")
    db.commit()
    return {"id": doc.id, "version": next_version, "filename": safe_name, "message": f"Document uploaded (v{next_version})."}


@router.get("/documents/{doc_id}/download")
def download_patient_document(
    doc_id: int,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.RECEPTIONIST, RoleName.PATIENT)),
    db: Session = Depends(get_db),
):
    doc = db.query(PatientDocument).filter(PatientDocument.id == doc_id, PatientDocument.is_archived.is_(False)).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    if get_user_role_name(user) == RoleName.PATIENT:
        own = db.query(Patient).filter(Patient.user_id == user.id).first()
        if not own or own.id != doc.patient_id:
            raise HTTPException(status_code=403, detail="Unauthorized document access.")
    else:
        ensure_patient_record_access(user, doc.patient_id, db)

    p = Path(doc.file_path)
    if not p.exists():
        raise HTTPException(status_code=404, detail="Stored file not found.")
    log_audit(db, user, "PATIENT_DOCUMENT_DOWNLOADED", "PatientDocument", str(doc.id), doc.filename)
    db.commit()
    return FileResponse(path=str(p), filename=doc.filename)
