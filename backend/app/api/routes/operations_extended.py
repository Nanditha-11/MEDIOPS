from datetime import date, datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session
from app.agents.supervisor.supervisor_graph import record_condition_event
from app.utils.validators import normalize_and_validate_phone

from app.core.permissions import (
    RoleName,
    ensure_patient_record_access,
    get_current_doctor_profile,
    get_doctor_allowed_patient_ids,
    get_user_role_name,
    require_roles,
)
from app.database.connection import get_db
from app.models import (
    BloodBankUnit, BloodDonationRecord, Department, Doctor, Equipment, MaintenanceRecord, MedicalConsent,
    NursingTask, OPDToken, OperationTheatreBooking, Patient, PatientComplaint,
    ProcurementOrder, Staff,
)
from app.models.auth import User
from app.services.notification_service import create_patient_notification
from app.services.staff_availability import compute_staff_availability, is_nurse_staff
from app.utils.audit import create_notification, log_audit

router = APIRouter(tags=["Hospital Supporting Operations"])


# 1. OPD Queue & Tokens
class OPDTokenCreate(BaseModel):
    patient_id: int
    doctor_id: Optional[int] = None
    department_id: Optional[int] = None
    priority: str = Field("routine", pattern="^(emergency|urgent|routine)$")


class OPDStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(waiting|consulting|completed|skipped)$")


@router.get("/opd-queue")
def list_opd_queue(
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.RECEPTIONIST, RoleName.DOCTOR, RoleName.NURSE, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    q = db.query(OPDToken)
    if get_user_role_name(user) == RoleName.DOCTOR:
        my_doc = get_current_doctor_profile(user, db)
        q = q.filter(OPDToken.doctor_id == my_doc.id) if my_doc else q.filter(OPDToken.id == -1)
    rows = q.order_by(OPDToken.issued_at.desc()).all()
    out = []
    for r in rows:
        p = db.query(Patient).filter(Patient.id == r.patient_id).first()
        d = db.query(Doctor).filter(Doctor.id == r.doctor_id).first() if r.doctor_id else None
        dep = db.query(Department).filter(Department.id == r.department_id).first() if r.department_id else None
        out.append({
            "id": r.id,
            "token_number": r.token_number,
            "patient_name": p.full_name if p else "",
            "patient_code": p.patient_code if p else "",
            "doctor_name": d.full_name if d else "General OPD",
            "department_name": dep.name if dep else "Outpatient",
            "priority": r.priority,
            "status": r.status,
            "issued_at": r.issued_at.isoformat() if r.issued_at else None,
        })
    return out


@router.post("/opd-queue")
def issue_opd_token(
    payload: OPDTokenCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.RECEPTIONIST, RoleName.NURSE)),
    db: Session = Depends(get_db),
):
    cnt = db.query(OPDToken).count() + 1
    token_num = f"OPD-{cnt:03d}"
    tok = OPDToken(token_number=token_num, **payload.model_dump(), status="waiting")
    db.add(tok)
    log_audit(db, user, "OPD_TOKEN_ISSUED", "OPDToken", token_num, f"Priority={payload.priority}")
    db.commit()
    return {"id": tok.id, "token_number": token_num, "message": "OPD token issued."}


@router.patch("/opd-queue/{token_id}")
def update_opd_token(
    token_id: int,
    payload: OPDStatusUpdate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.RECEPTIONIST, RoleName.DOCTOR, RoleName.NURSE)),
    db: Session = Depends(get_db),
):
    tok = db.query(OPDToken).filter(OPDToken.id == token_id).first()
    if not tok:
        raise HTTPException(status_code=404, detail="OPD token not found.")
    if get_user_role_name(user) == RoleName.DOCTOR:
        my_doc = get_current_doctor_profile(user, db)
        if not my_doc or tok.doctor_id != my_doc.id:
            raise HTTPException(status_code=403, detail="Doctors may only manage their own OPD tokens.")
    tok.status = payload.status
    if payload.status == "consulting":
        tok.called_at = datetime.now(timezone.utc)
    log_audit(db, user, "OPD_TOKEN_UPDATED", "OPDToken", tok.token_number, f"Status={payload.status}")
    db.commit()
    return {"message": f"Token marked {payload.status}."}


# 2. Nursing Management
class NursingTaskCreate(BaseModel):
    patient_id: int
    assigned_nurse_id: Optional[int] = None
    task_title: str = Field(..., min_length=3)
    nursing_notes: Optional[str] = None
    priority: str = Field("routine", pattern="^(critical|urgent|routine)$")


class NursingStatusUpdate(BaseModel):
    status: Optional[str] = Field(None, pattern="^(pending|in_progress|completed)$")
    assigned_nurse_id: Optional[int] = None
    nursing_notes: Optional[str] = None
    vital_bp: Optional[str] = None
    vital_hr: Optional[int] = Field(None, ge=20, le=260)
    vital_temp: Optional[str] = None
    vital_spo2: Optional[int] = Field(None, ge=40, le=100)
    intake_output_ml: Optional[str] = None


def _validate_nurse_assignee(db: Session, nurse_staff_id: int) -> Staff:
    nurse = db.query(Staff).filter(Staff.id == nurse_staff_id, Staff.is_active.is_(True)).first()
    if not nurse:
        raise HTTPException(status_code=404, detail="Selected nurse staff profile not found.")
    if not is_nurse_staff(nurse):
        raise HTTPException(
            status_code=400,
            detail=f"{nurse.full_name} ({nurse.designation}) is not a Nurse and cannot be assigned nursing tasks.",
        )
    avail = compute_staff_availability(db, nurse)
    if avail["effective_status"] == "on_leave" or nurse.availability_status in {"on_leave", "off_duty"} or "absent" in avail["reason"].lower():
        raise HTTPException(
            status_code=400,
            detail=f"{nurse.full_name} is currently {avail['effective_label']} ({avail['reason']}).",
        )
    return nurse


@router.get("/nursing/nurses")
def list_eligible_nurses(
    _user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    staff_rows = db.query(Staff).filter(Staff.is_active.is_(True)).order_by(Staff.full_name.asc()).all()
    nurses = []
    for s in staff_rows:
        if not is_nurse_staff(s):
            continue
        avail = compute_staff_availability(db, s)
        nurses.append({
            "id": s.id,
            "staff_code": s.staff_code,
            "full_name": s.full_name,
            "designation": s.designation,
            "department_name": s.department.name if s.department else "",
            "effective_status": avail["effective_status"],
            "effective_label": avail["effective_label"],
            "can_assign_task": avail["can_assign_task"],
            "active_assignments": avail["active_assignments"],
        })
    return nurses


@router.get("/nursing")
def list_nursing_tasks(
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.NURSE, RoleName.DOCTOR)),
    db: Session = Depends(get_db),
):
    q = db.query(NursingTask)
    allowed_ids = get_doctor_allowed_patient_ids(user, db)
    if allowed_ids is not None:
        q = q.filter(NursingTask.patient_id.in_(allowed_ids)) if allowed_ids else q.filter(NursingTask.id == -1)
    rows = q.order_by(NursingTask.created_at.desc()).all()
    out = []
    for r in rows:
        p = db.query(Patient).filter(Patient.id == r.patient_id).first()
        n = db.query(Staff).filter(Staff.id == r.assigned_nurse_id).first() if r.assigned_nurse_id else None
        out.append({
            "id": r.id,
            "patient_id": r.patient_id,
            "patient_name": p.full_name if p else "",
            "assigned_nurse_id": r.assigned_nurse_id,
            "nurse_staff_code": n.staff_code if n else None,
            "nurse_name": f"{n.full_name} ({n.staff_code})" if n else "Unassigned",
            "task_title": r.task_title,
            "nursing_notes": r.nursing_notes,
            "priority": r.priority,
            "status": r.status,
            "vital_bp": getattr(r, "vital_bp", None),
            "vital_hr": getattr(r, "vital_hr", None),
            "vital_temp": getattr(r, "vital_temp", None),
            "vital_spo2": getattr(r, "vital_spo2", None),
            "intake_output_ml": getattr(r, "intake_output_ml", None),
            "created_at": r.created_at.isoformat() if r.created_at else None,
        })
    return out


@router.post("/nursing")
def create_nursing_task(
    payload: NursingTaskCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.NURSE, RoleName.DOCTOR)),
    db: Session = Depends(get_db),
):
    ensure_patient_record_access(user, payload.patient_id, db)
    patient = db.query(Patient).filter(Patient.id == payload.patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")

    nurse = _validate_nurse_assignee(db, payload.assigned_nurse_id) if payload.assigned_nurse_id else None
    t = NursingTask(**payload.model_dump(), status="pending")
    db.add(t)
    db.flush()
    if nurse:
        create_notification(
            db,
            category="nursing",
            severity="warning" if payload.priority != "routine" else "normal",
            title=f"Nursing Task Assigned: {payload.task_title}",
            message=f"Assigned to {nurse.full_name} ({nurse.staff_code}) for {patient.full_name} [{payload.priority}].",
            user_id=nurse.user_id,
            target_role=None if nurse.user_id else RoleName.NURSE,
        )
    log_audit(
        db,
        user,
        "NURSING_TASK_CREATED",
        "NursingTask",
        str(t.id),
        f"{payload.task_title} -> {nurse.full_name if nurse else 'Unassigned'}",
    )
    db.commit()
    return {
        "id": t.id,
        "assigned_nurse_id": t.assigned_nurse_id,
        "nurse_name": f"{nurse.full_name} ({nurse.staff_code})" if nurse else "Unassigned",
        "message": f"Nursing task created{f' and assigned to {nurse.full_name}' if nurse else ''}.",
    }


@router.patch("/nursing/{task_id}")
def update_nursing_task(
    task_id: int,
    payload: NursingStatusUpdate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.NURSE, RoleName.DOCTOR)),
    db: Session = Depends(get_db),
):
    t = db.query(NursingTask).filter(NursingTask.id == task_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Nursing task not found.")
    ensure_patient_record_access(user, t.patient_id, db)

    if payload.assigned_nurse_id is not None and payload.assigned_nurse_id != t.assigned_nurse_id:
        nurse = _validate_nurse_assignee(db, payload.assigned_nurse_id)
        t.assigned_nurse_id = nurse.id
        patient = db.query(Patient).filter(Patient.id == t.patient_id).first()
        create_notification(
            db,
            category="nursing",
            severity="warning" if t.priority != "routine" else "normal",
            title=f"Nursing Task Reassigned: {t.task_title}",
            message=f"Reassigned to {nurse.full_name} ({nurse.staff_code}) for {patient.full_name if patient else 'patient'}.",
            user_id=nurse.user_id,
            target_role=None if nurse.user_id else RoleName.NURSE,
        )

    if payload.status is not None:
        t.status = payload.status
        if payload.status == "completed":
            t.completed_at = datetime.now(timezone.utc)
    for fld in ("nursing_notes", "vital_bp", "vital_hr", "vital_temp", "vital_spo2", "intake_output_ml"):
        val = getattr(payload, fld)
        if val is not None:
            setattr(t, fld, val)
    log_audit(db, user, "NURSING_TASK_UPDATED", "NursingTask", str(t.id), f"Status={t.status}, NurseId={t.assigned_nurse_id}")
    db.commit()
    return {"message": f"Nursing task updated ({t.status})."}


# 3. Medical Consents
class ConsentCreate(BaseModel):
    patient_id: int
    consent_type: str = Field(..., min_length=2)
    scope_details: str = Field(..., min_length=3)
    signed_by: str = Field(..., min_length=2)


@router.get("/consents")
def list_consents(
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.RECEPTIONIST, RoleName.PATIENT)),
    db: Session = Depends(get_db),
):
    q = db.query(MedicalConsent)
    if get_user_role_name(user) == RoleName.PATIENT:
        pat = db.query(Patient).filter(Patient.user_id == user.id).first()
        q = q.filter(MedicalConsent.patient_id == pat.id) if pat else q.filter(MedicalConsent.id == -1)
    else:
        allowed_ids = get_doctor_allowed_patient_ids(user, db)
        if allowed_ids is not None:
            q = q.filter(MedicalConsent.patient_id.in_(allowed_ids)) if allowed_ids else q.filter(MedicalConsent.id == -1)
    rows = q.order_by(MedicalConsent.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "patient_name": (db.query(Patient).filter(Patient.id == r.patient_id).first().full_name),
            "consent_type": r.consent_type,
            "scope_details": r.scope_details,
            "signed_by": r.signed_by,
            "status": r.status,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.post("/consents")
def record_consent(
    payload: ConsentCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.RECEPTIONIST)),
    db: Session = Depends(get_db),
):
    c = MedicalConsent(**payload.model_dump(), status="granted", recorded_by_id=user.id)
    db.add(c)
    log_audit(db, user, "CONSENT_RECORDED", "MedicalConsent", str(payload.patient_id), payload.consent_type)
    db.commit()
    return {"id": c.id, "message": "Medical consent recorded."}


# 4. Equipment & Maintenance
class EquipmentCreate(BaseModel):
    name: str = Field(..., min_length=2)
    category: str = Field(..., min_length=2)
    department_id: Optional[int] = None


class EquipmentStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(operational|maintenance|faulty)$")
    issue_description: Optional[str] = None


@router.get("/equipment")
def list_equipment(
    _user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER, RoleName.LAB_STAFF, RoleName.DOCTOR, RoleName.NURSE)),
    db: Session = Depends(get_db),
):
    eqs = db.query(Equipment).order_by(Equipment.id.asc()).all()
    maint = db.query(MaintenanceRecord).order_by(MaintenanceRecord.reported_at.desc()).limit(25).all()
    return {
        "equipment": [
            {
                "id": e.id,
                "equipment_code": e.equipment_code,
                "name": e.name,
                "category": e.category,
                "department_name": (db.query(Department).filter(Department.id == e.department_id).first().name if e.department_id else "Central"),
                "status": e.status,
                "next_service_date": str(e.next_service_date) if e.next_service_date else None,
            }
            for e in eqs
        ],
        "maintenance_records": [
            {
                "id": m.id,
                "equipment_id": m.equipment_id,
                "equipment_name": (db.query(Equipment).filter(Equipment.id == m.equipment_id).first().name),
                "issue_description": m.issue_description,
                "status": m.status,
                "technician_name": m.technician_name,
                "scheduled_date": str(m.scheduled_date) if getattr(m, "scheduled_date", None) else None,
                "resolution_notes": getattr(m, "resolution_notes", None),
                "reported_at": m.reported_at.isoformat() if m.reported_at else None,
            }
            for m in maint
        ],
    }


@router.post("/equipment")
def add_equipment(
    payload: EquipmentCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    cnt = db.query(Equipment).count() + 1
    code = f"EQP-{cnt:03d}"
    eq = Equipment(equipment_code=code, **payload.model_dump(), status="operational")
    db.add(eq)
    log_audit(db, user, "EQUIPMENT_ADDED", "Equipment", code, eq.name)
    db.commit()
    return {"id": eq.id, "equipment_code": code, "message": "Equipment registered."}


@router.patch("/equipment/{eq_id}/status")
def update_equipment_status(
    eq_id: int,
    payload: EquipmentStatusUpdate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER, RoleName.LAB_STAFF)),
    db: Session = Depends(get_db),
):
    eq = db.query(Equipment).filter(Equipment.id == eq_id).first()
    if not eq:
        raise HTTPException(status_code=404, detail="Equipment not found.")
    eq.status = payload.status
    if payload.status in {"faulty", "maintenance"}:
        db.add(
            MaintenanceRecord(
                equipment_id=eq.id,
                issue_description=payload.issue_description or f"Flagged {payload.status}",
                status="scheduled",
                technician_name="Biomedical Eng Team",
                scheduled_date=date.today() + timedelta(days=1),
            )
        )
        if payload.status == "faulty":
            record_condition_event(db, user, "equipment_faulty", f"Equipment {eq.name} ({eq.equipment_code}) flagged faulty.")
        create_notification(
            db,
            category="equipment",
            severity="critical" if payload.status == "faulty" else "warning",
            title=f"Equipment Alert: {eq.name} ({payload.status})",
            message=payload.issue_description or "Requires biomedical inspection.",
            target_role=RoleName.HOSPITAL_MANAGER,
        )
    log_audit(db, user, "EQUIPMENT_STATUS_UPDATED", "Equipment", eq.equipment_code, f"Status={payload.status}")
    db.commit()
    return {"message": f"Equipment status updated to {payload.status}."}


class MaintenanceUpdateRequest(BaseModel):
    status: str = Field(..., pattern="^(scheduled|in_progress|resolved)$")
    technician_name: Optional[str] = None
    scheduled_date: Optional[date] = None
    resolution_notes: Optional[str] = None


@router.patch("/equipment/maintenance/{maint_id}")
def update_maintenance_record(
    maint_id: int,
    payload: MaintenanceUpdateRequest,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER, RoleName.LAB_STAFF)),
    db: Session = Depends(get_db),
):
    rec = db.query(MaintenanceRecord).filter(MaintenanceRecord.id == maint_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Maintenance work-order not found.")
    rec.status = payload.status
    if payload.technician_name:
        rec.technician_name = payload.technician_name
    if payload.scheduled_date:
        rec.scheduled_date = payload.scheduled_date
    if payload.resolution_notes is not None:
        rec.resolution_notes = payload.resolution_notes
    if payload.status == "resolved":
        rec.resolved_at = datetime.now(timezone.utc)
        eq = db.query(Equipment).filter(Equipment.id == rec.equipment_id).first()
        if eq:
            eq.status = "operational"
            eq.last_service_date = date.today()
            eq.next_service_date = date.today() + timedelta(days=90)
    log_audit(db, user, "MAINTENANCE_UPDATED", "MaintenanceRecord", str(rec.id), f"Status={payload.status}")
    db.commit()
    return {"message": f"Maintenance work-order marked {payload.status}."}


# 5. Blood Bank
class BloodUpdateRequest(BaseModel):
    units_delta: int = Field(..., ge=-50, le=50)


@router.get("/blood-bank")
def list_blood_bank(
    _user: User = Depends(require_roles(RoleName.ADMIN, RoleName.LAB_STAFF, RoleName.DOCTOR, RoleName.NURSE, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    rows = db.query(BloodBankUnit).order_by(BloodBankUnit.blood_group.asc()).all()
    return [
        {
            "id": r.id,
            "blood_group": r.blood_group,
            "units_available": r.units_available,
            "reorder_threshold": r.reorder_threshold,
            "is_low": r.units_available <= r.reorder_threshold,
            "last_updated_at": r.last_updated_at.isoformat() if r.last_updated_at else None,
        }
        for r in rows
    ]


@router.patch("/blood-bank/{unit_id}")
def adjust_blood_stock(
    unit_id: int,
    payload: BloodUpdateRequest,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.LAB_STAFF, RoleName.NURSE)),
    db: Session = Depends(get_db),
):
    unit = db.query(BloodBankUnit).filter(BloodBankUnit.id == unit_id).first()
    if not unit:
        raise HTTPException(status_code=404, detail="Blood group record not found.")
    new_val = unit.units_available + payload.units_delta
    if new_val < 0:
        raise HTTPException(status_code=400, detail="Insufficient blood units available.")
    unit.units_available = new_val
    if new_val <= unit.reorder_threshold:
        create_notification(
            db,
            category="blood_bank",
            severity="critical",
            title=f"Low Blood Stock: {unit.blood_group}",
            message=f"Only {new_val} unit(s) remaining (threshold: {unit.reorder_threshold}).",
            target_role=RoleName.LAB_STAFF,
        )
    log_audit(db, user, "BLOOD_STOCK_UPDATED", "BloodBank", unit.blood_group, f"Delta={payload.units_delta}, New={new_val}")
    db.commit()
    return {"message": f"{unit.blood_group} stock updated to {new_val} units."}


class BloodDonationCreate(BaseModel):
    blood_group: str = Field(..., pattern=r"^(A\+|A-|B\+|B-|AB\+|AB-|O\+|O-)$")
    donor_name: str = Field(..., min_length=2)
    donor_phone: str
    units: int = Field(1, ge=1, le=5)

    @field_validator("donor_phone")
    @classmethod
    def check_donor_phone(cls, v: str) -> str:
        return normalize_and_validate_phone(v, required=True)


class CrossMatchRequest(BaseModel):
    patient_id: int


@router.get("/blood-bank/donations")
def list_blood_donations(
    _user: User = Depends(require_roles(RoleName.ADMIN, RoleName.LAB_STAFF, RoleName.DOCTOR, RoleName.NURSE, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    rows = db.query(BloodDonationRecord).order_by(BloodDonationRecord.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "unit_code": r.unit_code,
            "blood_group": r.blood_group,
            "donor_name": r.donor_name,
            "donor_phone": r.donor_phone,
            "units": r.units,
            "expiry_date": str(r.expiry_date),
            "cross_match_patient_id": r.cross_match_patient_id,
            "cross_match_status": r.cross_match_status,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.post("/blood-bank/donations")
def record_blood_donation(
    payload: BloodDonationCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.LAB_STAFF, RoleName.NURSE)),
    db: Session = Depends(get_db),
):
    cnt = db.query(BloodDonationRecord).count() + 1
    unit_code = f"BLD-{date.today().year}-{cnt:04d}"
    rec = BloodDonationRecord(
        unit_code=unit_code,
        blood_group=payload.blood_group,
        donor_name=payload.donor_name.strip(),
        donor_phone=payload.donor_phone,
        units=payload.units,
        expiry_date=date.today() + timedelta(days=35),
        cross_match_status="available",
        recorded_by_id=user.id,
    )
    db.add(rec)
    unit = db.query(BloodBankUnit).filter(BloodBankUnit.blood_group == payload.blood_group).first()
    if unit:
        unit.units_available += payload.units
    log_audit(db, user, "BLOOD_DONATION_RECORDED", "BloodDonationRecord", unit_code, f"{payload.blood_group} +{payload.units}")
    db.commit()
    return {"id": rec.id, "unit_code": unit_code, "message": f"Recorded donation unit {unit_code}."}


@router.post("/blood-bank/donations/{donation_id}/cross-match")
def cross_match_blood_unit(
    donation_id: int,
    payload: CrossMatchRequest,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.LAB_STAFF, RoleName.DOCTOR)),
    db: Session = Depends(get_db),
):
    rec = db.query(BloodDonationRecord).filter(BloodDonationRecord.id == donation_id).first()
    pat = db.query(Patient).filter(Patient.id == payload.patient_id).first()
    if not rec or not pat:
        raise HTTPException(status_code=404, detail="Blood unit or patient not found.")
    if rec.expiry_date < date.today():
        raise HTTPException(status_code=400, detail="Cannot cross-match an expired blood unit.")
    rec.cross_match_patient_id = pat.id
    rec.cross_match_status = "cross_matched"
    log_audit(db, user, "BLOOD_CROSS_MATCHED", "BloodDonationRecord", rec.unit_code, f"Matched to {pat.patient_code}")
    db.commit()
    return {"message": f"Blood unit {rec.unit_code} cross-matched for {pat.full_name}."}


# 6. Operation Theatre (OT)
class OTBookingCreate(BaseModel):
    ot_room: str = Field(..., min_length=2)
    patient_id: int
    lead_doctor_id: Optional[int] = None
    procedure_name: str = Field(..., min_length=3)
    scheduled_start: datetime
    duration_minutes: int = Field(90, ge=15, le=480)


@router.get("/operation-theatre")
def list_ot_bookings(
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    q = db.query(OperationTheatreBooking)
    if get_user_role_name(user) == RoleName.DOCTOR:
        my_doc = get_current_doctor_profile(user, db)
        q = q.filter(OperationTheatreBooking.lead_doctor_id == my_doc.id) if my_doc else q.filter(OperationTheatreBooking.id == -1)
    rows = q.order_by(OperationTheatreBooking.scheduled_start.asc()).all()
    out = []
    for r in rows:
        p = db.query(Patient).filter(Patient.id == r.patient_id).first()
        d = db.query(Doctor).filter(Doctor.id == r.lead_doctor_id).first() if r.lead_doctor_id else None
        out.append({
            "id": r.id,
            "ot_room": r.ot_room,
            "patient_name": p.full_name if p else "",
            "lead_doctor_name": d.full_name if d else "Surgical Team",
            "procedure_name": r.procedure_name,
            "scheduled_start": r.scheduled_start.isoformat() if r.scheduled_start else None,
            "duration_minutes": r.duration_minutes,
            "status": r.status,
        })
    return out


@router.post("/operation-theatre")
def book_ot_room(
    payload: OTBookingCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    ensure_patient_record_access(user, payload.patient_id, db)
    lead_doc_id = payload.lead_doctor_id
    if get_user_role_name(user) == RoleName.DOCTOR:
        my_doc = get_current_doctor_profile(user, db)
        if not my_doc:
            raise HTTPException(status_code=403, detail="Doctor profile not found.")
        if lead_doc_id and lead_doc_id != my_doc.id:
            raise HTTPException(status_code=403, detail="Doctors may not book OT procedures for another doctor.")
        lead_doc_id = my_doc.id
    start = payload.scheduled_start if payload.scheduled_start.tzinfo else payload.scheduled_start.replace(tzinfo=timezone.utc)
    end = start + timedelta(minutes=payload.duration_minutes)
    existing = db.query(OperationTheatreBooking).filter(
        OperationTheatreBooking.ot_room == payload.ot_room,
        OperationTheatreBooking.status == "scheduled",
    ).all()
    for b in existing:
        bs = b.scheduled_start if b.scheduled_start.tzinfo else b.scheduled_start.replace(tzinfo=timezone.utc)
        be = bs + timedelta(minutes=b.duration_minutes)
        if start < be and end > bs:
            raise HTTPException(status_code=409, detail=f"OT conflict in {payload.ot_room} with {b.procedure_name}.")

    booking = OperationTheatreBooking(
        ot_room=payload.ot_room,
        patient_id=payload.patient_id,
        lead_doctor_id=lead_doc_id,
        procedure_name=payload.procedure_name,
        scheduled_start=start,
        duration_minutes=payload.duration_minutes,
        status="scheduled",
    )
    db.add(booking)
    log_audit(db, user, "OT_BOOKED", "OperationTheatre", payload.ot_room, payload.procedure_name)
    db.commit()
    return {"id": booking.id, "message": "Operation theatre booked."}


# 7. Procurement & Vendors
class ProcurementCreate(BaseModel):
    supplier_name: str = Field(..., min_length=2)
    vendor_phone: Optional[str] = None
    vendor_email: Optional[str] = None
    item_category: str = Field(..., min_length=2)
    item_summary: str = Field(..., min_length=3)
    estimated_cost: float = Field(0.0, ge=0)

    @field_validator("vendor_phone")
    @classmethod
    def check_vendor_phone(cls, v: Optional[str]) -> Optional[str]:
        return normalize_and_validate_phone(v, required=False)


class ProcurementStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(requested|approved|ordered|received)$")
    received_quantity: Optional[int] = Field(None, ge=0)


@router.get("/procurement")
def list_procurement(
    _user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PHARMACIST, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    rows = db.query(ProcurementOrder).order_by(ProcurementOrder.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "po_number": r.po_number,
            "supplier_name": r.supplier_name,
            "vendor_phone": getattr(r, "vendor_phone", None),
            "vendor_email": getattr(r, "vendor_email", None),
            "item_category": r.item_category,
            "item_summary": r.item_summary,
            "estimated_cost": float(r.estimated_cost),
            "received_quantity": getattr(r, "received_quantity", 0),
            "status": r.status,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.post("/procurement")
def create_procurement_order(
    payload: ProcurementCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PHARMACIST, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    cnt = db.query(ProcurementOrder).count() + 1
    po = f"PO-2026-{cnt:03d}"
    order = ProcurementOrder(po_number=po, **payload.model_dump(), status="requested", requested_by_id=user.id)
    db.add(order)
    log_audit(db, user, "PROCUREMENT_CREATED", "ProcurementOrder", po, payload.item_summary)
    db.commit()
    return {"id": order.id, "po_number": po, "message": "Purchase order created."}


@router.patch("/procurement/{po_id}")
def update_procurement_status(
    po_id: int,
    payload: ProcurementStatusUpdate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    order = db.query(ProcurementOrder).filter(ProcurementOrder.id == po_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Purchase order not found.")
    order.status = payload.status
    if payload.received_quantity is not None:
        order.received_quantity = payload.received_quantity
    log_audit(db, user, "PROCUREMENT_UPDATED", "ProcurementOrder", order.po_number, f"Status={payload.status}")
    db.commit()
    return {"message": f"Purchase order marked {payload.status}."}


# 8. Patient Complaints
class ComplaintCreate(BaseModel):
    patient_id: Optional[int] = None
    department_id: Optional[int] = None
    subject: str = Field(..., min_length=3)
    description: str = Field(..., min_length=5)
    severity: str = Field("normal", pattern="^(normal|urgent|critical)$")


class ComplaintResolve(BaseModel):
    status: str = Field(..., pattern="^(open|in_review|escalated|resolved)$")
    resolution_notes: Optional[str] = None
    assigned_to_id: Optional[int] = None


@router.get("/complaints")
def list_complaints(
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER, RoleName.RECEPTIONIST, RoleName.PATIENT)),
    db: Session = Depends(get_db),
):
    q = db.query(PatientComplaint)
    if get_user_role_name(user) == RoleName.PATIENT:
        pat = db.query(Patient).filter(Patient.user_id == user.id).first()
        q = q.filter(PatientComplaint.patient_id == pat.id) if pat else q.filter(PatientComplaint.id == -1)
    rows = q.order_by(PatientComplaint.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "complaint_code": r.complaint_code,
            "patient_name": (db.query(Patient).filter(Patient.id == r.patient_id).first().full_name if r.patient_id else "General"),
            "department_name": (db.query(Department).filter(Department.id == r.department_id).first().name if r.department_id else "Administration"),
            "subject": r.subject,
            "description": r.description,
            "severity": r.severity,
            "status": r.status,
            "escalated": getattr(r, "escalated", False),
            "sla_due_at": r.sla_due_at.isoformat() if getattr(r, "sla_due_at", None) else None,
            "resolution_notes": r.resolution_notes,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.post("/complaints")
def submit_complaint(
    payload: ComplaintCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.RECEPTIONIST, RoleName.PATIENT)),
    db: Session = Depends(get_db),
):
    pat = db.query(Patient).filter(Patient.user_id == user.id).first()
    target_patient_id = pat.id if pat else payload.patient_id
    cnt = db.query(PatientComplaint).count() + 1
    yr = datetime.now(timezone.utc).year
    code = f"CMP-{yr}-{cnt:03d}"
    while db.query(PatientComplaint).filter(PatientComplaint.complaint_code == code).first():
        cnt += 1
        code = f"CMP-{yr}-{cnt:03d}"
    sla_hours = 4 if payload.severity == "critical" else (12 if payload.severity == "urgent" else 24)
    c = PatientComplaint(
        complaint_code=code,
        patient_id=target_patient_id,
        department_id=payload.department_id,
        subject=payload.subject,
        description=payload.description,
        severity=payload.severity,
        sla_due_at=datetime.now(timezone.utc) + timedelta(hours=sla_hours),
        escalated=False,
        status="open",
    )
    db.add(c)
    db.flush()
    for role_target in (RoleName.ADMIN, RoleName.HOSPITAL_MANAGER):
        create_notification(
            db,
            category="complaint",
            severity="critical" if payload.severity == "critical" else ("warning" if payload.severity == "urgent" else "normal"),
            title=f"Patient Complaint Logged: {code}",
            message=f"{payload.subject} (Severity: {payload.severity}). Open Patient Complaints to resolve.",
            target_role=role_target,
        )
    if target_patient_id:
        create_patient_notification(
            db,
            patient_id=target_patient_id,
            notification_type="General Announcement",
            title=f"Complaint Registered: {code}",
            message=f"Your issue '{payload.subject}' ({code}) has been logged for hospital review.",
            created_by=user.id,
            source_module="complaints",
            reference_id=code,
        )
    log_audit(db, user, "COMPLAINT_SUBMITTED", "PatientComplaint", code, payload.subject)
    db.commit()
    return {"id": c.id, "complaint_code": code, "message": "Complaint registered & Admin notified."}


@router.patch("/complaints/{cmp_id}")
def update_complaint(
    cmp_id: int,
    payload: ComplaintResolve,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    c = db.query(PatientComplaint).filter(PatientComplaint.id == cmp_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    c.status = payload.status
    if payload.status == "escalated":
        c.escalated = True
    if payload.assigned_to_id is not None:
        c.assigned_to_id = payload.assigned_to_id
    if payload.resolution_notes is not None:
        c.resolution_notes = payload.resolution_notes
    if c.patient_id and payload.status == "resolved":
        create_patient_notification(
            db,
            patient_id=c.patient_id,
            notification_type="General Announcement",
            title=f"Complaint Resolved: {c.complaint_code}",
            message=(
                f"Your issue '{c.subject}' has been resolved."
                + (f" Notes: {c.resolution_notes}" if c.resolution_notes else "")
            ),
            created_by=user.id,
            source_module="complaints",
            reference_id=f"{c.complaint_code}-resolved",
        )
    if payload.status == "resolved":
        create_notification(
            db,
            category="complaint",
            severity="normal",
            title=f"Complaint Resolved: {c.complaint_code}",
            message=f"{c.subject} marked resolved by {user.full_name}.",
            target_role=RoleName.LAB_STAFF if "LAB-" in (c.subject or "") else RoleName.RECEPTIONIST,
        )
    log_audit(db, user, "COMPLAINT_UPDATED", "PatientComplaint", c.complaint_code, f"Status={payload.status}")
    db.commit()
    return {"message": f"Complaint marked {payload.status}."}


@router.post("/complaints/{cmp_id}/escalate")
def escalate_complaint(
    cmp_id: int,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER, RoleName.RECEPTIONIST)),
    db: Session = Depends(get_db),
):
    c = db.query(PatientComplaint).filter(PatientComplaint.id == cmp_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    c.escalated = True
    c.status = "escalated"
    create_notification(
        db,
        category="ai_approval",
        severity="critical",
        title=f"SLA Complaint Escalated: {c.complaint_code}",
        message=f"{c.subject} escalated for immediate Hospital Manager review.",
        target_role=RoleName.HOSPITAL_MANAGER,
    )
    log_audit(db, user, "COMPLAINT_ESCALATED", "PatientComplaint", c.complaint_code, "Escalated for SLA resolution")
    db.commit()
    return {"message": f"Complaint {c.complaint_code} escalated to Hospital Manager."}
