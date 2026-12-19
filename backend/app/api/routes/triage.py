from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.specialized.operational_agents import run_department_routing_agent
from app.core.permissions import (
    RoleName,
    ensure_patient_record_access,
    get_doctor_allowed_patient_ids,
    get_user_role_name,
    require_roles,
)
from app.database.connection import get_db
from app.models import DepartmentRouting, Doctor, DoctorAssignment, Patient, TriageRecord, Visit
from app.models.auth import User
from app.services.notification_service import create_patient_notification
from app.utils.audit import create_notification, log_audit

router = APIRouter(tags=["Triage Support"], prefix="/triage")

PRIORITY_DISPLAY_LABEL = {
    "critical": "Critical",
    "urgent": "Urgent",
    "standard": "Routine",
    "non_urgent": "Routine",
    "routine": "Routine",
}


class TriageCreate(BaseModel):
    visit_id: int
    temperature_c: Optional[str] = None
    blood_pressure: Optional[str] = None
    heart_rate: Optional[int] = Field(None, ge=20, le=260)
    spo2: Optional[int] = Field(None, ge=40, le=100)
    respiratory_rate: Optional[int] = Field(None, ge=5, le=80)
    observations: str = Field(..., min_length=3)
    staff_priority: str = Field(..., pattern="^(critical|urgent|standard|non_urgent|routine)$")


class TriageConfirmRequest(BaseModel):
    staff_priority: Optional[str] = Field(None, pattern="^(critical|urgent|standard|non_urgent|routine)$")


@router.get("")
def list_triage_queue(
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE)),
    db: Session = Depends(get_db),
):
    priority_rank = {"critical": 1, "urgent": 2, "standard": 3, "non_urgent": 4}
    q = db.query(TriageRecord)
    allowed_ids = get_doctor_allowed_patient_ids(user, db)
    if allowed_ids is not None:
        q = q.filter(TriageRecord.patient_id.in_(allowed_ids)) if allowed_ids else q.filter(TriageRecord.id == -1)
    records = q.order_by(TriageRecord.created_at.desc()).all()
    records.sort(key=lambda r: (0 if r.assessment_status == "pending" else 1, priority_rank.get(r.staff_priority, 5)))

    output = []
    for r in records:
        patient = db.query(Patient).filter(Patient.id == r.patient_id).first()
        visit = db.query(Visit).filter(Visit.id == r.visit_id).first()
        confirmer = db.query(User).filter(User.id == r.confirmed_by_id).first() if r.confirmed_by_id else None
        confirmer_name = confirmer.full_name if confirmer else None
        if (
            get_user_role_name(user) == RoleName.DOCTOR
            and confirmer
            and get_user_role_name(confirmer) == RoleName.DOCTOR
            and confirmer.id != user.id
        ):
            confirmer_name = "Authorized Physician"
        output.append({
            "id": r.id,
            "visit_id": r.visit_id,
            "visit_code": visit.visit_code if visit else "",
            "patient_id": r.patient_id,
            "patient_name": patient.full_name if patient else "",
            "patient_code": patient.patient_code if patient else "",
            "temperature_c": r.temperature_c,
            "blood_pressure": r.blood_pressure,
            "heart_rate": r.heart_rate,
            "spo2": r.spo2,
            "respiratory_rate": r.respiratory_rate,
            "observations": r.observations,
            "staff_priority": r.staff_priority,
            "assessment_status": r.assessment_status,
            "confirmed_by_name": confirmer_name,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        })
    return output


@router.post("")
def record_triage_observation(
    payload: TriageCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE)),
    db: Session = Depends(get_db),
):
    visit = db.query(Visit).filter(Visit.id == payload.visit_id).first()
    if not visit:
        raise HTTPException(status_code=404, detail="Visit not found.")
    ensure_patient_record_access(user, visit.patient_id, db)

    rec = TriageRecord(
        visit_id=visit.id,
        patient_id=visit.patient_id,
        temperature_c=payload.temperature_c,
        blood_pressure=payload.blood_pressure,
        heart_rate=payload.heart_rate,
        spo2=payload.spo2,
        respiratory_rate=payload.respiratory_rate,
        observations=payload.observations,
        staff_priority=payload.staff_priority,
        assessment_status="pending",
        recorded_by_id=user.id,
    )
    db.add(rec)
    db.flush()
    if payload.staff_priority in {"critical", "urgent"}:
        active_assign = (
            db.query(DoctorAssignment)
            .filter(DoctorAssignment.visit_id == visit.id, DoctorAssignment.status == "active")
            .first()
        )
        assigned_doc = db.query(Doctor).filter(Doctor.id == active_assign.doctor_id).first() if active_assign else None
        create_notification(
            db,
            category="triage",
            severity="critical" if payload.staff_priority == "critical" else "warning",
            title=f"{payload.staff_priority.title()} Triage Recorded ({visit.visit_code})",
            message=f"Staff-assigned priority {payload.staff_priority} awaiting medical confirmation.",
            user_id=assigned_doc.user_id if assigned_doc else None,
            target_role=None if (assigned_doc and assigned_doc.user_id) else RoleName.DOCTOR,
        )
    log_audit(db, user, "TRIAGE_RECORDED", "TriageRecord", str(rec.id), f"Priority={payload.staff_priority}")
    db.commit()
    return {"id": rec.id, "message": "Triage observation recorded. Awaiting authorized medical confirmation."}


def _dispatch_triage_patient_notification(db: Session, rec: TriageRecord, actor_user_id: int) -> tuple[bool, Optional[str]]:
    """Send deduplicated patient priority confirmation notification without exposing clinical notes."""
    label = PRIORITY_DISPLAY_LABEL.get(rec.staff_priority, "Routine")
    if rec.staff_priority == "critical":
        msg = (
            "Your hospital visit priority has been updated to Critical. "
            "Immediate clinical care has been alerted—please contact hospital staff right away if you need assistance."
        )
    else:
        msg = f"Your hospital visit priority has been updated to {label}. Please contact the hospital staff if you need assistance."

    ref_id = f"TRIAGE-{rec.id}-V{rec.visit_id}-{rec.staff_priority}"
    try:
        notif = create_patient_notification(
            db,
            patient_id=rec.patient_id,
            notification_type="Admission",
            title=f"Hospital Visit Priority Confirmed: {label}",
            message=msg,
            created_by=actor_user_id,
            source_module="triage_priority",
            reference_id=ref_id,
            severity="critical" if rec.staff_priority == "critical" else ("warning" if rec.staff_priority == "urgent" else "normal"),
        )
        db.commit()
        return notif is not None, None
    except Exception as exc:
        db.rollback()
        return False, str(exc)


@router.post("/{triage_id}/confirm")
def confirm_triage_priority(
    triage_id: int,
    payload: TriageConfirmRequest,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR)),
    db: Session = Depends(get_db),
):
    rec = db.query(TriageRecord).filter(TriageRecord.id == triage_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Triage record not found.")
    ensure_patient_record_access(user, rec.patient_id, db)
    if payload.staff_priority:
        rec.staff_priority = payload.staff_priority
    rec.assessment_status = "confirmed"
    rec.confirmed_by_id = user.id
    rec.confirmed_at = datetime.now(timezone.utc)

    # Automated coordination between confirmed Triage and Department Routing
    existing_routing = (
        db.query(DepartmentRouting).filter(DepartmentRouting.visit_id == rec.visit_id).first()
    )
    suggested_dept_name = None
    if not existing_routing:
        routing_rec = run_department_routing_agent(db, rec.visit_id)
        if not routing_rec.get("error"):
            db.add(
                DepartmentRouting(
                    visit_id=rec.visit_id,
                    patient_id=rec.patient_id,
                    recommended_department_id=routing_rec.get("recommended_department_id"),
                    routing_reason=f"Auto-routed after {rec.staff_priority} triage confirmation: {routing_rec.get('reason', '')}",
                    status="suggested",
                )
            )
            suggested_dept_name = routing_rec.get("recommended_department_name")
            create_notification(
                db,
                category="doctor",
                severity="warning" if rec.staff_priority in {"critical", "urgent"} else "normal",
                title=f"Triage Confirmed -> Route to {suggested_dept_name}",
                message=f"Visit #{rec.visit_id} confirmed as {rec.staff_priority}; department routing suggestion ready.",
                target_role=RoleName.NURSE,
            )

    if rec.staff_priority == "critical":
        create_notification(
            db,
            category="triage",
            severity="critical",
            title=f"CRITICAL Triage Confirmed (Visit #{rec.visit_id})",
            message=f"Confirmed Critical by {user.full_name}. Direct clinical escalation and immediate emergency attention required.",
            target_role=RoleName.NURSE,
        )

    log_audit(
        db,
        user,
        "TRIAGE_CONFIRMED",
        "TriageRecord",
        str(rec.id),
        f"Confirmed priority={rec.staff_priority} by {user.full_name} at {rec.confirmed_at.isoformat()}",
    )
    # Persist triage confirmation & audit trail BEFORE attempting patient notification so failures never lose confirmation
    db.commit()

    notif_sent, notif_err = _dispatch_triage_patient_notification(db, rec, user.id)
    return {
        "message": (
            "Triage priority confirmed and patient notified."
            if notif_sent
            else "Triage priority confirmed, but patient notification delivery failed (safe retry available)."
        ),
        "confirmed_priority": rec.staff_priority,
        "confirmed_at": rec.confirmed_at.isoformat(),
        "recommended_department": suggested_dept_name,
        "patient_notified": notif_sent,
        "notification_error": notif_err,
    }


@router.post("/{triage_id}/notify-patient")
def retry_triage_patient_notification(
    triage_id: int,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR)),
    db: Session = Depends(get_db),
):
    rec = db.query(TriageRecord).filter(TriageRecord.id == triage_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Triage record not found.")
    ensure_patient_record_access(user, rec.patient_id, db)
    if rec.assessment_status != "confirmed":
        raise HTTPException(status_code=400, detail="Priority must be confirmed before notifying patient.")
    sent, err = _dispatch_triage_patient_notification(db, rec, user.id)
    if not sent:
        raise HTTPException(status_code=500, detail=f"Notification retry failed: {err}")
    return {"message": "Patient triage priority notification sent safely.", "patient_notified": True}
