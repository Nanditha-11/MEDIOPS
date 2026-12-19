from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.permissions import RoleName, ensure_patient_record_access, get_doctor_allowed_patient_ids, require_roles
from app.database.connection import get_db
from app.llm.ollama_client import generate_operational_text
from app.models import (
    AIGeneratedDocument, Bed, Doctor, Patient, PatientIntake, TriageRecord, Visit,
)
from app.models.auth import User
from app.utils.audit import log_audit

router = APIRouter(prefix="/ai-docs", tags=["AI Documentation"])


class GenerateDocRequest(BaseModel):
    doc_type: str = Field(..., pattern="^(patient_summary|handover_note|operational_summary)$")
    patient_id: Optional[int] = None
    visit_id: Optional[int] = None
    custom_focus: Optional[str] = None


class UpdateDocRequest(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None


class ReviewDocRequest(BaseModel):
    approval_status: str = Field(..., pattern="^(approved|rejected)$")


@router.get("")
def list_ai_documents(
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    q = db.query(AIGeneratedDocument)
    allowed_ids = get_doctor_allowed_patient_ids(user, db)
    if allowed_ids is not None:
        from sqlalchemy import or_
        if allowed_ids:
            q = q.filter(or_(AIGeneratedDocument.patient_id.in_(allowed_ids), AIGeneratedDocument.patient_id.is_(None)))
        else:
            q = q.filter(AIGeneratedDocument.patient_id.is_(None))
    docs = q.order_by(AIGeneratedDocument.created_at.desc()).all()
    return [
        {
            "id": d.id,
            "doc_type": d.doc_type,
            "title": d.title,
            "patient_id": d.patient_id,
            "visit_id": d.visit_id,
            "content": d.content,
            "approval_status": d.approval_status,
            "ai_mode": d.ai_mode,
            "created_at": d.created_at.isoformat() if d.created_at else None,
            "reviewed_at": d.reviewed_at.isoformat() if d.reviewed_at else None,
        }
        for d in docs
    ]


@router.post("/generate")
def generate_draft_document(
    payload: GenerateDocRequest,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    facts = []
    title = "AI Operational Summary Draft"

    if payload.doc_type in {"patient_summary", "handover_note"}:
        if not payload.patient_id:
            raise HTTPException(status_code=400, detail="Select a patient to generate a patient summary or handover note.")
        ensure_patient_record_access(user, payload.patient_id, db)
        patient = db.query(Patient).filter(Patient.id == payload.patient_id).first()
        if not patient:
            raise HTTPException(status_code=404, detail="Patient not found.")

        visit = (
            db.query(Visit).filter(Visit.id == payload.visit_id).first()
            if payload.visit_id
            else db.query(Visit).filter(Visit.patient_id == patient.id).order_by(Visit.admitted_at.desc()).first()
        )
        intake = db.query(PatientIntake).filter(PatientIntake.visit_id == visit.id).first() if visit else None
        triage = (
            db.query(TriageRecord).filter(TriageRecord.visit_id == visit.id).order_by(TriageRecord.created_at.desc()).first()
            if visit
            else None
        )

        title = (
            f"Patient Summary Draft — {patient.full_name}"
            if payload.doc_type == "patient_summary"
            else f"Shift Handover Note Draft — {patient.full_name}"
        )
        facts.append(f"Patient: {patient.full_name} ({patient.patient_code}), Age {patient.age}, {patient.gender}, Blood Group: {patient.blood_group or 'Unrecorded'}")
        if visit:
            facts.append(f"Visit {visit.visit_code} ({visit.visit_type}, status: {visit.status}) | Chief Complaint: {visit.chief_complaint}")
        if intake:
            facts.append(f"Intake: Arrival={intake.arrival_mode}, Allergies={intake.allergies or 'None documented'}, Current Meds={intake.current_medications or 'None documented'}")
        if triage:
            facts.append(f"Verified Observations: Priority={triage.staff_priority} ({triage.assessment_status}), BP={triage.blood_pressure or '-'}, HR={triage.heart_rate or '-'}, SpO2={triage.spo2 or '-'}%, Notes={triage.observations}")
    else:
        avail_beds = db.query(Bed).filter(Bed.status == "available").count()
        occ_beds = db.query(Bed).filter(Bed.status == "occupied").count()
        avail_docs = db.query(Doctor).filter(Doctor.availability_status == "available").count()
        active_visits = db.query(Visit).filter(Visit.status.in_(["active", "admitted"])).count()
        title = f"Operational Summary Draft ({datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')})"
        facts.append(f"Bed Status: {occ_beds} occupied, {avail_beds} available.")
        facts.append(f"Available Doctors: {avail_docs} | Active/Admitted Visits: {active_visits}.")

    if payload.custom_focus:
        facts.append(f"Staff Focus Note: {payload.custom_focus}")

    facts_block = "\n".join(f"- {f}" for f in facts)
    prompt = (
        f"Prepare a structured hospital {payload.doc_type.replace('_', ' ')} draft strictly using ONLY these verified database facts. "
        f"Do NOT invent any clinical facts, diagnoses, or prescriptions.\n\n{facts_block}"
    )
    fallback_text = (
        f"DRAFT {payload.doc_type.replace('_', ' ').upper()} (PENDING STAFF REVIEW)\n"
        f"Notice: Generated strictly from verified MEDIOPS database records.\n\n"
        f"{facts_block}\n\n"
        f"Reviewer Checklist: Verify all vitals and operational notes before approving."
    )

    content, ai_mode = generate_operational_text(prompt, fallback_text)
    doc = AIGeneratedDocument(
        doc_type=payload.doc_type,
        title=title,
        patient_id=payload.patient_id,
        visit_id=payload.visit_id,
        content=content,
        approval_status="draft",
        ai_mode=ai_mode,
        created_by_id=user.id,
    )
    db.add(doc)
    db.flush()
    log_audit(db, user, "AI_DOC_DRAFTED", "AIGeneratedDocument", str(doc.id), f"Type={payload.doc_type}, mode={ai_mode}")
    db.commit()
    db.refresh(doc)
    return {"id": doc.id, "title": doc.title, "content": doc.content, "ai_mode": doc.ai_mode, "approval_status": doc.approval_status}


@router.put("/{doc_id}")
def edit_ai_document(
    doc_id: int,
    payload: UpdateDocRequest,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    doc = db.query(AIGeneratedDocument).filter(AIGeneratedDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    if payload.title is not None:
        doc.title = payload.title
    if payload.content is not None:
        doc.content = payload.content
    log_audit(db, user, "AI_DOC_EDITED", "AIGeneratedDocument", str(doc.id), "Staff edited draft content")
    db.commit()
    return {"message": "Document updated."}


@router.post("/{doc_id}/review")
def review_ai_document(
    doc_id: int,
    payload: ReviewDocRequest,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    doc = db.query(AIGeneratedDocument).filter(AIGeneratedDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    doc.approval_status = payload.approval_status
    doc.reviewed_by_id = user.id
    doc.reviewed_at = datetime.now(timezone.utc)
    log_audit(db, user, f"AI_DOC_{payload.approval_status.upper()}", "AIGeneratedDocument", str(doc.id), f"Reviewed by {user.username}")
    db.commit()
    return {"message": f"Document marked {payload.approval_status}."}
