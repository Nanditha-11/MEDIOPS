from datetime import date, datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.specialized.operational_agents import run_discharge_followup_agent
from app.core.permissions import (
    RoleName,
    ensure_patient_record_access,
    get_current_doctor_profile,
    get_doctor_allowed_patient_ids,
    get_user_role_name,
    require_roles,
)
from app.database.connection import get_db
from app.llm.ollama_client import generate_operational_text
from app.models import (
    Bed, BedAllocation, DischargeRecord, Doctor, DoctorAssignment, FollowUpAppointment, Patient, PatientFeedback, Visit,
)
from app.models.auth import User
from app.utils.audit import create_notification, log_audit
from app.services.notification_service import create_patient_notification, sync_due_appointment_reminders

router = APIRouter(tags=["Discharge & Post-Discharge Follow-up"])

DISCHARGE_STATUS_LABELS = {
    "admitted": "Admitted",
    "discharge_approval_pending": "Discharge Approval Pending",
    "ready_for_discharge": "Ready for Discharge",
    "discharge_processing": "Discharge Processing",
    "discharged": "Discharged",
}


class DischargeApprovalRequest(BaseModel):
    notes: Optional[str] = None


class DischargeExecuteRequest(BaseModel):
    visit_id: int
    discharge_summary: str = Field(..., min_length=5)
    follow_up_instructions: Optional[str] = None
    follow_up_days: int = Field(7, ge=1, le=90)
    cleaning_cleared: bool = True


class FollowUpCreateRequest(BaseModel):
    patient_id: int
    visit_id: Optional[int] = None
    doctor_id: Optional[int] = None
    follow_up_date: date
    notes: Optional[str] = None


class FollowUpStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(scheduled|completed|missed)$")


class FeedbackCreateRequest(BaseModel):
    visit_id: Optional[int] = None
    rating: int = Field(..., ge=1, le=5)
    comments: str = Field(..., min_length=3)


@router.get("/discharge/candidates")
def list_discharge_candidates(
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    allowed_ids = get_doctor_allowed_patient_ids(user, db)
    q_visits = db.query(Visit).filter(Visit.status.in_(["active", "admitted"]))
    q_hist = db.query(DischargeRecord)
    if allowed_ids is not None:
        if allowed_ids:
            q_visits = q_visits.filter(Visit.patient_id.in_(allowed_ids))
            q_hist = q_hist.filter(DischargeRecord.patient_id.in_(allowed_ids))
        else:
            q_visits = q_visits.filter(Visit.id == -1)
            q_hist = q_hist.filter(DischargeRecord.id == -1)
    active_visits = q_visits.order_by(Visit.admitted_at.desc()).all()
    candidates = []
    for v in active_visits:
        patient = db.query(Patient).filter(Patient.id == v.patient_id).first()
        check = run_discharge_followup_agent(db, v.id)
        d_status = getattr(v, "discharge_status", None) or "admitted"
        approving_doc = (
            db.query(Doctor).filter(Doctor.id == v.discharge_approved_by_doctor_id).first()
            if getattr(v, "discharge_approved_by_doctor_id", None)
            else None
        )
        candidates.append({
            "visit_id": v.id,
            "visit_code": v.visit_code,
            "patient_id": v.patient_id,
            "patient_name": patient.full_name if patient else "",
            "patient_code": patient.patient_code if patient else "",
            "department": v.department.name if v.department else "",
            "status": v.status,
            "discharge_status": d_status,
            "discharge_status_label": DISCHARGE_STATUS_LABELS.get(d_status, d_status.replace("_", " ").title()),
            "doctor_approved": bool(getattr(v, "discharge_approved_at", None)),
            "approved_by_doctor_name": approving_doc.full_name if approving_doc else None,
            "approved_at": v.discharge_approved_at.isoformat() if getattr(v, "discharge_approved_at", None) else None,
            "ready_for_discharge": bool(check.get("ready_for_discharge", False)),
            "blockers": check.get("blockers", []),
            "active_bed_number": check.get("active_bed_number"),
            "recommended_followup_days": check.get("recommended_followup_days", 7),
        })

    history = q_hist.order_by(DischargeRecord.discharged_at.desc()).limit(25).all()
    history_out = []
    for h in history:
        p = db.query(Patient).filter(Patient.id == h.patient_id).first()
        v = db.query(Visit).filter(Visit.id == h.visit_id).first()
        doc = (
            db.query(Doctor).filter(Doctor.id == h.approved_by_doctor_id).first()
            if getattr(h, "approved_by_doctor_id", None)
            else None
        )
        approver_user = db.query(User).filter(User.id == h.approved_by_id).first() if h.approved_by_id else None
        history_out.append({
            "id": h.id,
            "visit_code": v.visit_code if v else "",
            "patient_name": p.full_name if p else "",
            "discharge_summary": h.discharge_summary,
            "follow_up_instructions": h.follow_up_instructions,
            "approved_by_doctor": doc.full_name if doc else (approver_user.full_name if approver_user else None),
            "approved_at": h.approved_at.isoformat() if getattr(h, "approved_at", None) else None,
            "discharge_status": getattr(h, "discharge_status", "discharged"),
            "discharged_at": h.discharged_at.isoformat() if h.discharged_at else None,
        })

    return {"candidates": candidates, "history": history_out}


@router.post("/discharge/{visit_id}/request-approval")
def request_doctor_discharge_approval(
    visit_id: int,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    visit = db.query(Visit).filter(Visit.id == visit_id).first()
    if not visit:
        raise HTTPException(status_code=404, detail="Visit not found.")
    ensure_patient_record_access(user, visit.patient_id, db)
    if visit.status == "discharged" or getattr(visit, "discharge_status", None) == "discharged":
        raise HTTPException(status_code=400, detail="Patient visit is already discharged.")
    if getattr(visit, "discharge_approved_at", None):
        raise HTTPException(status_code=400, detail="Discharge has already been approved by the attending doctor.")

    now = datetime.now(timezone.utc)
    visit.discharge_status = "discharge_approval_pending"
    visit.discharge_requested_by_id = user.id
    visit.discharge_requested_at = now

    patient = db.query(Patient).filter(Patient.id == visit.patient_id).first()
    assign = (
        db.query(DoctorAssignment)
        .filter(DoctorAssignment.visit_id == visit.id, DoctorAssignment.status == "active")
        .first()
    )
    doc = assign.doctor if assign else None
    create_notification(
        db,
        category="discharge",
        severity="warning",
        title=f"Discharge Approval Requested: {visit.visit_code}",
        message=f"{user.full_name} requested Doctor discharge approval for {patient.full_name if patient else visit.visit_code}.",
        user_id=doc.user_id if doc else None,
        target_role=None if (doc and doc.user_id) else RoleName.DOCTOR,
    )
    log_audit(db, user, "DISCHARGE_APPROVAL_REQUESTED", "Visit", visit.visit_code, "Status=discharge_approval_pending")
    db.commit()
    return {"message": "Discharge approval request sent to attending doctor.", "discharge_status": visit.discharge_status}


@router.post("/discharge/{visit_id}/approve")
def doctor_approve_discharge(
    visit_id: int,
    payload: DischargeApprovalRequest,
    user: User = Depends(require_roles(RoleName.DOCTOR)),
    db: Session = Depends(get_db),
):
    visit = db.query(Visit).filter(Visit.id == visit_id).first()
    if not visit:
        raise HTTPException(status_code=404, detail="Visit not found.")
    ensure_patient_record_access(user, visit.patient_id, db)
    if visit.status == "discharged" or getattr(visit, "discharge_status", None) == "discharged":
        raise HTTPException(status_code=400, detail="Visit is already discharged.")

    doc = get_current_doctor_profile(user, db)
    if not doc:
        raise HTTPException(status_code=403, detail="Only an authorized Doctor profile can approve clinical discharge.")

    now = datetime.now(timezone.utc)
    visit.discharge_status = "ready_for_discharge"
    visit.discharge_approved_by_doctor_id = doc.id
    visit.discharge_approved_by_user_id = user.id
    visit.discharge_approved_at = now
    visit.discharge_approval_notes = (payload.notes or "").strip() or f"Clinically cleared for discharge by {doc.full_name}"

    patient = db.query(Patient).filter(Patient.id == visit.patient_id).first()
    create_notification(
        db,
        category="discharge",
        severity="normal",
        title=f"Discharge Approved by Doctor: {visit.visit_code}",
        message=f"{doc.full_name} approved discharge for {patient.full_name if patient else visit.visit_code}. Status is now Ready for Discharge.",
        target_role=RoleName.NURSE,
    )
    create_notification(
        db,
        category="discharge",
        severity="normal",
        title=f"Ready for Discharge: {visit.visit_code}",
        message=f"{patient.full_name if patient else visit.visit_code} cleared by {doc.full_name}. Proceed with discharge processing.",
        target_role=RoleName.ADMIN,
    )
    create_patient_notification(
        db,
        patient_id=visit.patient_id,
        notification_type="Discharge",
        title=f"Discharge Clinically Approved: {visit.visit_code}",
        message=f"Your attending doctor ({doc.full_name}) has approved you as Ready for Discharge. Nursing and administrative staff will complete discharge clearance.",
        created_by=user.id,
        source_module="discharge_approval",
        reference_id=f"{visit.visit_code}-approved",
    )
    log_audit(
        db,
        user,
        "DISCHARGE_APPROVED_BY_DOCTOR",
        "Visit",
        visit.visit_code,
        f"Approved by {doc.full_name} ({doc.doctor_code}) at {now.isoformat()}",
    )
    db.commit()
    return {
        "message": f"Patient marked Ready for Discharge by {doc.full_name}.",
        "discharge_status": visit.discharge_status,
        "approved_by_doctor_name": doc.full_name,
        "approved_at": now.isoformat(),
    }


@router.post("/discharge/{visit_id}/process")
def start_discharge_processing(
    visit_id: int,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE)),
    db: Session = Depends(get_db),
):
    visit = db.query(Visit).filter(Visit.id == visit_id).first()
    if not visit:
        raise HTTPException(status_code=404, detail="Visit not found.")
    ensure_patient_record_access(user, visit.patient_id, db)
    if not getattr(visit, "discharge_approved_at", None) or getattr(visit, "discharge_status", None) not in {
        "ready_for_discharge", "discharge_processing",
    }:
        raise HTTPException(status_code=403, detail="Attending doctor approval is required before discharge processing.")
    visit.discharge_status = "discharge_processing"
    log_audit(db, user, "DISCHARGE_PROCESSING_STARTED", "Visit", visit.visit_code, "Status=discharge_processing")
    db.commit()
    return {"message": "Visit moved to Discharge Processing.", "discharge_status": visit.discharge_status}


@router.post("/discharge/{visit_id}/draft")
def generate_discharge_draft(
    visit_id: int,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE)),
    db: Session = Depends(get_db),
):
    visit = db.query(Visit).filter(Visit.id == visit_id).first()
    if not visit:
        raise HTTPException(status_code=404, detail="Visit not found.")
    ensure_patient_record_access(user, visit.patient_id, db)
    patient = db.query(Patient).filter(Patient.id == visit.patient_id).first()
    check = run_discharge_followup_agent(db, visit.id)

    fallback = (
        f"DISCHARGE SUMMARY DRAFT (VERIFIED RECORDS ONLY)\n"
        f"Patient: {patient.full_name} ({patient.patient_code})\n"
        f"Visit: {visit.visit_code} ({visit.visit_type}) | Complaint: {visit.chief_complaint}\n"
        f"Condition: {visit.diagnosis_summary or 'Recorded inpatient/outpatient care'}\n"
        f"Blockers: {', '.join(check.get('blockers', [])) or 'None'}\n"
        f"Recommended Follow-up: Within {check.get('recommended_followup_days', 7)} days."
    )
    prompt = f"Prepare a concise hospital discharge summary draft from these verified facts only:\n{fallback}"
    summary, ai_mode = generate_operational_text(prompt, fallback)
    return {"draft_summary": summary, "ai_mode": ai_mode, "check": check}


@router.post("/discharge")
def authorize_discharge(
    payload: DischargeExecuteRequest,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE)),
    db: Session = Depends(get_db),
):
    visit = db.query(Visit).filter(Visit.id == payload.visit_id).first()
    if not visit:
        raise HTTPException(status_code=404, detail="Visit not found.")
    ensure_patient_record_access(user, visit.patient_id, db)
    if visit.status == "discharged" or getattr(visit, "discharge_status", None) == "discharged":
        raise HTTPException(status_code=400, detail="Visit is already discharged.")

    now = datetime.now(timezone.utc)
    role = get_user_role_name(user)
    approving_doc_id = getattr(visit, "discharge_approved_by_doctor_id", None)
    approved_at = getattr(visit, "discharge_approved_at", None)

    if role == RoleName.DOCTOR:
        my_doc = get_current_doctor_profile(user, db)
        if not my_doc:
            raise HTTPException(status_code=403, detail="Doctor profile required to approve clinical discharge.")
        if not approved_at:
            approving_doc_id = my_doc.id
            approved_at = now
            visit.discharge_approved_by_doctor_id = my_doc.id
            visit.discharge_approved_by_user_id = user.id
            visit.discharge_approved_at = now
    else:
        # Admin/Nurse cannot independently approve clinical discharge — Doctor approval MUST exist first!
        if not approved_at or getattr(visit, "discharge_status", "admitted") not in {"ready_for_discharge", "discharge_processing"}:
            raise HTTPException(
                status_code=403,
                detail="Only an authorized Doctor can approve patient discharge. Awaiting doctor approval before finalizing.",
            )

    visit.status = "discharged"
    visit.discharge_status = "discharged"
    visit.discharged_at = now

    rec = DischargeRecord(
        visit_id=visit.id,
        patient_id=visit.patient_id,
        discharge_summary=payload.discharge_summary,
        follow_up_instructions=payload.follow_up_instructions,
        approved_by_id=getattr(visit, "discharge_approved_by_user_id", None) or user.id,
        approved_by_doctor_id=approving_doc_id,
        approved_at=approved_at,
        discharge_status="discharged",
        discharged_at=now,
    )
    db.add(rec)

    released_bed = None
    active_alloc = (
        db.query(BedAllocation)
        .filter(BedAllocation.visit_id == visit.id, BedAllocation.status == "active")
        .first()
    )
    if active_alloc:
        active_alloc.status = "released"
        active_alloc.released_at = now
        if active_alloc.bed:
            if payload.cleaning_cleared:
                active_alloc.bed.status = "available"
                active_alloc.bed.cleaning_status = "clean"
                active_alloc.bed.cleaned_by_id = user.id
                active_alloc.bed.cleaned_at = now
                released_bed = active_alloc.bed.bed_number
            else:
                active_alloc.bed.status = "cleaning"
                active_alloc.bed.cleaning_status = "cleaning_required"
                released_bed = f"{active_alloc.bed.bed_number} (Cleaning Required)"

    fu_date = date.today() + timedelta(days=payload.follow_up_days)
    fu = FollowUpAppointment(
        patient_id=visit.patient_id,
        visit_id=visit.id,
        follow_up_date=fu_date,
        notes=payload.follow_up_instructions or "Post-discharge clinical review",
        status="scheduled",
        reminder_sent=True,
    )
    db.add(fu)
    db.flush()
    create_notification(
        db,
        category="discharge",
        severity="normal",
        title=f"Authorized Discharge: {visit.visit_code}",
        message=f"Discharge finalized by {user.full_name}. Follow-up scheduled for {fu_date}." + (f" Bed {released_bed} released." if released_bed else ""),
        target_role=RoleName.NURSE,
    )
    create_patient_notification(
        db,
        patient_id=visit.patient_id,
        notification_type="Discharge",
        title=f"Discharge Approved: {visit.visit_code}",
        message=f"Your hospital discharge ({visit.visit_code}) has been approved. Follow-up scheduled for {fu_date}.",
        created_by=user.id,
        source_module="discharge",
        reference_id=visit.visit_code,
    )
    create_patient_notification(
        db,
        patient_id=visit.patient_id,
        notification_type="Follow-up",
        title="Follow-up Appointment Scheduled",
        message=f"Your post-discharge follow-up visit is scheduled for {fu_date}.",
        created_by=user.id,
        source_module="follow_up",
        reference_id=f"FU-{fu.id}",
    )
    log_audit(db, user, "PATIENT_DISCHARGED", "Visit", visit.visit_code, f"Released bed={released_bed or 'None'}")
    db.commit()
    return {"message": "Authorized discharge completed and follow-up scheduled.", "released_bed": released_bed, "follow_up_date": str(fu_date)}


@router.get("/follow-ups")
def list_follow_ups(
    user: User = Depends(
        require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.RECEPTIONIST, RoleName.HOSPITAL_MANAGER, RoleName.PATIENT)
    ),
    db: Session = Depends(get_db),
):
    q = db.query(FollowUpAppointment)
    role = get_user_role_name(user)
    my_doc = get_current_doctor_profile(user, db) if role == RoleName.DOCTOR else None
    if role == RoleName.PATIENT:
        patient = db.query(Patient).filter(Patient.user_id == user.id).first()
        q = q.filter(FollowUpAppointment.patient_id == patient.id) if patient else q.filter(FollowUpAppointment.id == -1)
    elif role == RoleName.DOCTOR:
        allowed_ids = get_doctor_allowed_patient_ids(user, db) or set()
        if allowed_ids:
            q = q.filter(FollowUpAppointment.patient_id.in_(allowed_ids))
        else:
            q = q.filter(FollowUpAppointment.id == -1)
    rows = q.order_by(FollowUpAppointment.follow_up_date.asc()).all()
    out = []
    for f in rows:
        p = db.query(Patient).filter(Patient.id == f.patient_id).first()
        d = db.query(Doctor).filter(Doctor.id == f.doctor_id).first() if f.doctor_id else None
        doc_label = d.full_name if d else "Attending Physician"
        if role == RoleName.DOCTOR and d and (not my_doc or d.id != my_doc.id):
            doc_label = "Attending Physician"
        out.append({
            "id": f.id,
            "patient_id": f.patient_id,
            "patient_name": p.full_name if p else "",
            "doctor_name": doc_label,
            "follow_up_date": str(f.follow_up_date),
            "notes": f.notes,
            "status": f.status,
            "reminder_sent": f.reminder_sent,
        })
    return out


@router.post("/follow-ups")
def create_follow_up(
    payload: FollowUpCreateRequest,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.RECEPTIONIST, RoleName.NURSE)),
    db: Session = Depends(get_db),
):
    ensure_patient_record_access(user, payload.patient_id, db)
    data = payload.model_dump()
    if get_user_role_name(user) == RoleName.DOCTOR:
        my_doc = get_current_doctor_profile(user, db)
        if not my_doc:
            raise HTTPException(status_code=403, detail="Doctor profile not found.")
        if data.get("doctor_id") and data["doctor_id"] != my_doc.id:
            raise HTTPException(status_code=403, detail="Doctors may only schedule follow-ups under their own name.")
        data["doctor_id"] = my_doc.id
    fu = FollowUpAppointment(**data, status="scheduled", reminder_sent=True)
    db.add(fu)
    db.flush()
    create_patient_notification(
        db,
        patient_id=payload.patient_id,
        notification_type="Follow-up",
        title="Follow-up Appointment Scheduled",
        message=f"A hospital follow-up appointment has been scheduled for {payload.follow_up_date}.",
        created_by=user.id,
        source_module="follow_up",
        reference_id=f"FU-{fu.id}",
    )
    log_audit(db, user, "FOLLOWUP_SCHEDULED", "FollowUpAppointment", str(payload.patient_id), f"Date={payload.follow_up_date}")
    db.commit()
    return {"id": fu.id, "message": "Follow-up appointment scheduled."}


@router.patch("/follow-ups/{fu_id}")
def update_follow_up(
    fu_id: int,
    payload: FollowUpStatusUpdate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.RECEPTIONIST, RoleName.NURSE)),
    db: Session = Depends(get_db),
):
    fu = db.query(FollowUpAppointment).filter(FollowUpAppointment.id == fu_id).first()
    if not fu:
        raise HTTPException(status_code=404, detail="Follow-up not found.")
    ensure_patient_record_access(user, fu.patient_id, db)
    fu.status = payload.status
    log_audit(db, user, "FOLLOWUP_UPDATED", "FollowUpAppointment", str(fu.id), f"Status={payload.status}")
    db.commit()
    return {"message": f"Follow-up marked {payload.status}."}


@router.get("/patient-feedback")
def list_feedback(
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER, RoleName.PATIENT)),
    db: Session = Depends(get_db),
):
    q = db.query(PatientFeedback)
    if get_user_role_name(user) == RoleName.PATIENT:
        patient = db.query(Patient).filter(Patient.user_id == user.id).first()
        q = q.filter(PatientFeedback.patient_id == patient.id) if patient else q.filter(PatientFeedback.id == -1)
    rows = q.order_by(PatientFeedback.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "patient_name": (db.query(Patient).filter(Patient.id == r.patient_id).first().full_name),
            "rating": r.rating,
            "comments": r.comments,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.post("/patient-feedback")
def submit_feedback(
    payload: FeedbackCreateRequest,
    user: User = Depends(require_roles(RoleName.PATIENT, RoleName.ADMIN)),
    db: Session = Depends(get_db),
):
    patient = db.query(Patient).filter(Patient.user_id == user.id).first()
    if not patient:
        patient = db.query(Patient).first()
    fb = PatientFeedback(
        patient_id=patient.id,
        visit_id=payload.visit_id,
        rating=payload.rating,
        comments=payload.comments,
    )
    db.add(fb)
    log_audit(db, user, "PATIENT_FEEDBACK_SUBMITTED", "PatientFeedback", patient.patient_code, f"Rating={payload.rating}/5")
    db.commit()
    return {"id": fb.id, "message": "Thank you! Your hospital feedback has been recorded."}


@router.post("/follow-ups/send-due-reminders")
def dispatch_due_followup_reminders(
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    sent_count = sync_due_appointment_reminders(db)
    log_audit(db, user, "FOLLOWUP_REMINDERS_DISPATCHED", "FollowUpAppointment", "batch", f"Sent={sent_count}")
    db.commit()
    return {"reminders_dispatched": sent_count, "message": f"Dispatched {sent_count} internal reminder(s)."}
