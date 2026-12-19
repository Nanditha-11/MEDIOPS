from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.permissions import RoleName, get_current_doctor_profile, get_user_role_name, require_roles
from app.database.connection import get_db
from app.models import Appointment, Department, Doctor, Patient
from app.models.auth import User
from app.utils.audit import create_notification, log_audit
from app.services.notification_service import create_patient_notification

router = APIRouter(prefix="/appointments", tags=["Appointments"])


class AppointmentCreate(BaseModel):
    patient_id: int
    doctor_id: int
    department_id: Optional[int] = None
    scheduled_at: datetime
    duration_minutes: int = Field(30, ge=10, le=180)
    reason: str = Field(..., min_length=3)
    notes: Optional[str] = None


class AppointmentUpdate(BaseModel):
    scheduled_at: Optional[datetime] = None
    status: Optional[str] = Field(None, pattern="^(scheduled|completed|cancelled|no_show)$")
    notes: Optional[str] = None


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _find_conflict(db: Session, doctor_id: int, scheduled_at: datetime, duration_minutes: int, exclude_id: Optional[int] = None):
    start = _ensure_utc(scheduled_at)
    end = start + timedelta(minutes=duration_minutes)
    existing = (
        db.query(Appointment)
        .filter(Appointment.doctor_id == doctor_id, Appointment.status == "scheduled")
        .all()
    )
    for appt in existing:
        if exclude_id and appt.id == exclude_id:
            continue
        a_start = _ensure_utc(appt.scheduled_at)
        a_end = a_start + timedelta(minutes=appt.duration_minutes)
        if start < a_end and end > a_start:
            return appt
    return None


def _suggest_slots(db: Session, doctor_id: int, desired: datetime, duration_minutes: int) -> list[str]:
    base = _ensure_utc(desired)
    suggestions = []
    for step in range(1, 13):
        candidate = base + timedelta(minutes=30 * step)
        if not _find_conflict(db, doctor_id, candidate, duration_minutes):
            suggestions.append(candidate.isoformat())
            if len(suggestions) == 3:
                break
    return suggestions


@router.get("")
def list_appointments(
    status: Optional[str] = Query(None),
    doctor_id: Optional[int] = Query(None),
    user: User = Depends(
        require_roles(
            RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE,
            RoleName.RECEPTIONIST, RoleName.HOSPITAL_MANAGER,
        )
    ),
    db: Session = Depends(get_db),
):
    q = db.query(Appointment)
    if get_user_role_name(user) == RoleName.DOCTOR:
        doc = get_current_doctor_profile(user, db)
        q = q.filter(Appointment.doctor_id == doc.id) if doc else q.filter(Appointment.id == -1)
    elif doctor_id:
        q = q.filter(Appointment.doctor_id == doctor_id)
    if status:
        q = q.filter(Appointment.status == status)

    rows = q.order_by(Appointment.scheduled_at.asc()).all()
    out = []
    for a in rows:
        dept = db.query(Department).filter(Department.id == a.department_id).first() if a.department_id else None
        out.append({
            "id": a.id,
            "appointment_code": a.appointment_code,
            "patient_id": a.patient_id,
            "patient_name": a.patient.full_name if a.patient else "",
            "doctor_id": a.doctor_id,
            "doctor_name": a.doctor.full_name if a.doctor else "",
            "department_id": a.department_id,
            "department_name": dept.name if dept else (a.doctor.department.name if a.doctor and a.doctor.department else ""),
            "scheduled_at": a.scheduled_at.isoformat() if a.scheduled_at else None,
            "duration_minutes": a.duration_minutes,
            "reason": a.reason,
            "status": a.status,
            "notes": a.notes,
        })
    return out


@router.post("")
def book_appointment(
    payload: AppointmentCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.RECEPTIONIST, RoleName.DOCTOR, RoleName.NURSE)),
    db: Session = Depends(get_db),
):
    patient = db.query(Patient).filter(Patient.id == payload.patient_id).first()
    doctor = db.query(Doctor).filter(Doctor.id == payload.doctor_id).first()
    if not patient or not doctor:
        raise HTTPException(status_code=404, detail="Patient or Doctor not found.")
    if get_user_role_name(user) == RoleName.DOCTOR:
        my_doc = get_current_doctor_profile(user, db)
        if not my_doc or doctor.id != my_doc.id:
            raise HTTPException(status_code=403, detail="Doctors may only book appointments for themselves.")

    conflict = _find_conflict(db, doctor.id, payload.scheduled_at, payload.duration_minutes)
    if conflict:
        alternatives = _suggest_slots(db, doctor.id, payload.scheduled_at, payload.duration_minutes)
        raise HTTPException(
            status_code=409,
            detail={
                "message": f"Scheduling conflict with {conflict.appointment_code} for {doctor.full_name}.",
                "suggested_slots": alternatives,
            },
        )

    count = db.query(Appointment).count() + 1
    code = f"APT-{datetime.now(timezone.utc).year}-{count:03d}"
    appt = Appointment(
        appointment_code=code,
        patient_id=patient.id,
        doctor_id=doctor.id,
        department_id=payload.department_id or doctor.department_id,
        scheduled_at=_ensure_utc(payload.scheduled_at),
        duration_minutes=payload.duration_minutes,
        reason=payload.reason,
        status="scheduled",
        notes=payload.notes,
        created_by_id=user.id,
    )
    db.add(appt)
    create_notification(
        db,
        category="appointment",
        severity="normal",
        title=f"New Appointment: {code}",
        message=f"{patient.full_name} scheduled with {doctor.full_name}.",
        user_id=doctor.user_id,
        target_role=None if doctor.user_id else RoleName.DOCTOR,
    )
    create_patient_notification(
        db,
        patient_id=patient.id,
        notification_type="Appointment",
        title=f"Appointment Scheduled: {code}",
        message=f"Your appointment ({code}) with {doctor.full_name} is scheduled for {appt.scheduled_at.strftime('%d %b %Y, %I:%M %p')} UTC.",
        created_by=user.id,
        source_module="appointment",
        reference_id=f"{code}-scheduled",
    )
    log_audit(db, user, "APPOINTMENT_BOOKED", "Appointment", code, f"Booked {patient.full_name} with {doctor.full_name}")
    db.commit()
    return {"id": appt.id, "appointment_code": appt.appointment_code, "message": "Appointment booked successfully."}


@router.patch("/{appointment_id}")
def update_appointment(
    appointment_id: int,
    payload: AppointmentUpdate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.RECEPTIONIST, RoleName.DOCTOR, RoleName.NURSE)),
    db: Session = Depends(get_db),
):
    appt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found.")
    if get_user_role_name(user) == RoleName.DOCTOR:
        my_doc = get_current_doctor_profile(user, db)
        if not my_doc or appt.doctor_id != my_doc.id:
            raise HTTPException(status_code=403, detail="Doctors may only modify their own appointments.")

    if payload.scheduled_at:
        conflict = _find_conflict(db, appt.doctor_id, payload.scheduled_at, appt.duration_minutes, exclude_id=appt.id)
        if conflict:
            alternatives = _suggest_slots(db, appt.doctor_id, payload.scheduled_at, appt.duration_minutes)
            raise HTTPException(
                status_code=409,
                detail={
                    "message": f"Conflict with {conflict.appointment_code}.",
                    "suggested_slots": alternatives,
                },
            )
        appt.scheduled_at = _ensure_utc(payload.scheduled_at)

    if payload.status:
        appt.status = payload.status
    if payload.notes is not None:
        appt.notes = payload.notes

    sched_ts = int(appt.scheduled_at.timestamp()) if appt.scheduled_at else 0
    sched_label = appt.scheduled_at.strftime("%d %b %Y, %I:%M %p") if appt.scheduled_at else "updated time"
    create_patient_notification(
        db,
        patient_id=appt.patient_id,
        notification_type="Appointment",
        title=f"Appointment Updated: {appt.appointment_code}",
        message=f"Your appointment ({appt.appointment_code}) status is now '{appt.status}' ({sched_label} UTC).",
        created_by=user.id,
        source_module="appointment",
        reference_id=f"{appt.appointment_code}-{appt.status}-{sched_ts}",
    )
    log_audit(db, user, "APPOINTMENT_UPDATED", "Appointment", appt.appointment_code, f"Status={appt.status}")
    db.commit()
    return {"message": "Appointment updated."}
