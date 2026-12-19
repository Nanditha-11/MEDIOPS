from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agents.specialized.operational_agents import (
    run_department_routing_agent,
    run_patient_intake_agent,
)
from app.core.permissions import RoleName, ensure_patient_record_access, get_doctor_allowed_patient_ids, require_roles
from app.database.connection import get_db
from app.models import Department, DepartmentRouting, Patient, PatientIntake, Visit
from app.models.auth import User
from app.utils.audit import log_audit

router = APIRouter(tags=["Intake & Department Routing"])


class IntakeUpdate(BaseModel):
    arrival_mode: Optional[str] = None
    allergies: Optional[str] = None
    medical_history_notes: Optional[str] = None
    current_medications: Optional[str] = None


class RouteSuggestRequest(BaseModel):
    visit_id: int


class RouteConfirmRequest(BaseModel):
    confirmed_department_id: int


@router.get("/intake")
def list_intake_records(
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.RECEPTIONIST)),
    db: Session = Depends(get_db),
):
    q = db.query(PatientIntake)
    allowed_ids = get_doctor_allowed_patient_ids(user, db)
    if allowed_ids is not None:
        q = q.filter(PatientIntake.patient_id.in_(allowed_ids)) if allowed_ids else q.filter(PatientIntake.id == -1)
    rows = q.order_by(PatientIntake.created_at.desc()).all()
    agent_scan = run_patient_intake_agent(db)
    gap_map = {g["visit_id"]: g["missing_fields"] for g in agent_scan["details"]}

    out = []
    for r in rows:
        patient = db.query(Patient).filter(Patient.id == r.patient_id).first()
        visit = db.query(Visit).filter(Visit.id == r.visit_id).first()
        out.append({
            "id": r.id,
            "visit_id": r.visit_id,
            "visit_code": visit.visit_code if visit else "",
            "chief_complaint": visit.chief_complaint if visit else "",
            "patient_id": r.patient_id,
            "patient_name": patient.full_name if patient else "",
            "patient_code": patient.patient_code if patient else "",
            "arrival_mode": r.arrival_mode,
            "allergies": r.allergies,
            "medical_history_notes": r.medical_history_notes,
            "current_medications": r.current_medications,
            "intake_complete": r.intake_complete,
            "missing_fields": gap_map.get(r.visit_id, []),
        })
    return out


@router.put("/intake/{visit_id}")
def update_intake_record(
    visit_id: int,
    payload: IntakeUpdate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.NURSE, RoleName.RECEPTIONIST, RoleName.DOCTOR)),
    db: Session = Depends(get_db),
):
    intake = db.query(PatientIntake).filter(PatientIntake.visit_id == visit_id).first()
    if not intake:
        raise HTTPException(status_code=404, detail="Intake record not found.")
    ensure_patient_record_access(user, intake.patient_id, db)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(intake, k, v)
    intake.intake_complete = bool(
        (intake.allergies or "").strip() and (intake.medical_history_notes or "").strip()
    )
    log_audit(db, user, "INTAKE_UPDATED", "PatientIntake", str(visit_id), f"Complete={intake.intake_complete}")
    db.commit()
    return {"message": "Patient intake updated.", "intake_complete": intake.intake_complete}


@router.get("/department-routing")
def list_routings(
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.RECEPTIONIST, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    q = db.query(DepartmentRouting)
    allowed_ids = get_doctor_allowed_patient_ids(user, db)
    if allowed_ids is not None:
        q = q.filter(DepartmentRouting.patient_id.in_(allowed_ids)) if allowed_ids else q.filter(DepartmentRouting.id == -1)
    rows = q.order_by(DepartmentRouting.created_at.desc()).all()
    out = []
    for r in rows:
        patient = db.query(Patient).filter(Patient.id == r.patient_id).first()
        visit = db.query(Visit).filter(Visit.id == r.visit_id).first()
        rec_d = db.query(Department).filter(Department.id == r.recommended_department_id).first()
        conf_d = db.query(Department).filter(Department.id == r.confirmed_department_id).first() if r.confirmed_department_id else None
        out.append({
            "id": r.id,
            "visit_id": r.visit_id,
            "visit_code": visit.visit_code if visit else "",
            "chief_complaint": visit.chief_complaint if visit else "",
            "patient_name": patient.full_name if patient else "",
            "recommended_department_id": r.recommended_department_id,
            "recommended_department": rec_d.name if rec_d else "",
            "confirmed_department": conf_d.name if conf_d else None,
            "routing_reason": r.routing_reason,
            "status": r.status,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        })
    return out


@router.post("/department-routing/suggest")
def suggest_department_routing(
    payload: RouteSuggestRequest,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.RECEPTIONIST)),
    db: Session = Depends(get_db),
):
    visit = db.query(Visit).filter(Visit.id == payload.visit_id).first()
    if not visit:
        raise HTTPException(status_code=404, detail="Visit not found.")
    ensure_patient_record_access(user, visit.patient_id, db)
    rec = run_department_routing_agent(db, visit.id)
    routing = DepartmentRouting(
        visit_id=visit.id,
        patient_id=visit.patient_id,
        recommended_department_id=rec.get("recommended_department_id"),
        routing_reason=rec.get("reason", "Department Routing Agent suggestion"),
        status="suggested",
    )
    db.add(routing)
    log_audit(db, user, "ROUTING_SUGGESTED", "DepartmentRouting", visit.visit_code, rec.get("recommended_department_name", ""))
    db.commit()
    db.refresh(routing)
    return {"id": routing.id, **rec}


@router.post("/department-routing/{routing_id}/confirm")
def confirm_department_routing(
    routing_id: int,
    payload: RouteConfirmRequest,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE)),
    db: Session = Depends(get_db),
):
    routing = db.query(DepartmentRouting).filter(DepartmentRouting.id == routing_id).first()
    if not routing:
        raise HTTPException(status_code=404, detail="Routing record not found.")
    ensure_patient_record_access(user, routing.patient_id, db)
    dept = db.query(Department).filter(Department.id == payload.confirmed_department_id).first()
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found.")
    routing.confirmed_department_id = dept.id
    routing.status = "confirmed"
    routing.confirmed_by_id = user.id
    visit = db.query(Visit).filter(Visit.id == routing.visit_id).first()
    if visit:
        visit.department_id = dept.id
    log_audit(db, user, "ROUTING_CONFIRMED", "DepartmentRouting", str(routing.id), f"Confirmed {dept.name}")
    db.commit()
    return {"message": f"Visit routed to {dept.name}."}
