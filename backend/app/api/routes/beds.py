from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.specialized.operational_agents import run_bed_allocation_agent
from app.agents.supervisor.supervisor_graph import record_condition_event
from app.core.permissions import (
    RoleName,
    ensure_patient_record_access,
    get_doctor_allowed_patient_ids,
    require_roles,
)
from app.database.connection import get_db
from app.models import Bed, BedAllocation, Patient, Visit, Ward
from app.models.auth import User
from app.utils.audit import create_notification, log_audit
from app.services.notification_service import create_patient_notification

router = APIRouter(prefix="/beds", tags=["Beds & Wards"])


class WardCreate(BaseModel):
    code: str = Field(..., min_length=2, max_length=20)
    name: str = Field(..., min_length=2, max_length=120)
    ward_type: str = Field(..., min_length=2, max_length=40)
    department_id: Optional[int] = None
    floor: Optional[str] = None
    total_capacity: int = Field(10, ge=1, le=200)


class BedCreate(BaseModel):
    bed_number: str = Field(..., min_length=2, max_length=30)
    ward_id: int
    bed_type: str = "standard"


class BedStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(available|maintenance|cleaning)$")


class AllocateBedRequest(BaseModel):
    bed_id: int
    patient_id: int
    visit_id: Optional[int] = None
    notes: Optional[str] = None


@router.get("/wards")
def list_wards(
    _user: User = Depends(
        require_roles(
            RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE,
            RoleName.RECEPTIONIST, RoleName.HOSPITAL_MANAGER,
        )
    ),
    db: Session = Depends(get_db),
):
    wards = db.query(Ward).order_by(Ward.id.asc()).all()
    out = []
    for w in wards:
        beds = db.query(Bed).filter(Bed.ward_id == w.id).all()
        out.append({
            "id": w.id,
            "code": w.code,
            "name": w.name,
            "ward_type": w.ward_type,
            "floor": w.floor,
            "total_capacity": w.total_capacity,
            "total_beds": len(beds),
            "available_beds": sum(1 for b in beds if b.status == "available"),
            "occupied_beds": sum(1 for b in beds if b.status == "occupied"),
            "maintenance_beds": sum(1 for b in beds if b.status == "maintenance"),
        })
    return out


@router.post("/wards")
def create_ward(
    payload: WardCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    if db.query(Ward).filter(Ward.code == payload.code).first():
        raise HTTPException(status_code=400, detail="Ward code already exists.")
    w = Ward(**payload.model_dump())
    db.add(w)
    db.flush()
    log_audit(db, user, "WARD_CREATED", "Ward", w.code, f"Created ward {w.name}")
    db.commit()
    return {"id": w.id, "message": "Ward created."}


@router.get("")
def list_beds(
    ward_id: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    user: User = Depends(
        require_roles(
            RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE,
            RoleName.RECEPTIONIST, RoleName.HOSPITAL_MANAGER,
        )
    ),
    db: Session = Depends(get_db),
):
    allowed_ids = get_doctor_allowed_patient_ids(user, db)
    q = db.query(Bed)
    if ward_id:
        q = q.filter(Bed.ward_id == ward_id)
    if status:
        q = q.filter(Bed.status == status)
    beds = q.order_by(Bed.bed_number.asc()).all()

    out = []
    for b in beds:
        active_alloc = (
            db.query(BedAllocation)
            .filter(BedAllocation.bed_id == b.id, BedAllocation.status == "active")
            .first()
        )
        patient = (
            db.query(Patient).filter(Patient.id == active_alloc.patient_id).first()
            if active_alloc
            else None
        )
        visit = (
            db.query(Visit).filter(Visit.id == active_alloc.visit_id).first()
            if active_alloc and active_alloc.visit_id
            else None
        )
        restricted = bool(patient and allowed_ids is not None and patient.id not in allowed_ids)
        out.append({
            "id": b.id,
            "bed_number": b.bed_number,
            "ward_id": b.ward_id,
            "ward_name": b.ward.name if b.ward else "",
            "ward_type": b.ward.ward_type if b.ward else "",
            "floor": b.ward.floor if b.ward else "",
            "bed_type": b.bed_type,
            "status": b.status,
            "cleaning_status": getattr(b, "cleaning_status", "clean"),
            "cleaned_at": b.cleaned_at.isoformat() if getattr(b, "cleaned_at", None) else None,
            "current_patient_id": None if restricted else (patient.id if patient else None),
            "current_patient_name": "Occupied (Restricted)" if restricted else (patient.full_name if patient else None),
            "current_visit_discharge_status": None if restricted else (getattr(visit, "discharge_status", None) if visit else None),
            "active_allocation_id": None if restricted else (active_alloc.id if active_alloc else None),
        })
    return out


@router.post("")
def create_bed(
    payload: BedCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    if db.query(Bed).filter(Bed.bed_number == payload.bed_number).first():
        raise HTTPException(status_code=400, detail="Bed number already exists.")
    bed = Bed(**payload.model_dump(), status="available")
    db.add(bed)
    db.flush()
    log_audit(db, user, "BED_CREATED", "Bed", bed.bed_number, f"Added bed {bed.bed_number}")
    db.commit()
    return {"id": bed.id, "message": "Bed created."}


@router.patch("/{bed_id}/status")
def set_bed_status(
    bed_id: int,
    payload: BedStatusUpdate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.NURSE, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    bed = db.query(Bed).filter(Bed.id == bed_id).first()
    if not bed:
        raise HTTPException(status_code=404, detail="Bed not found.")
    if bed.status == "occupied":
        raise HTTPException(status_code=400, detail="Release the active patient allocation before changing bed status.")
    if payload.status == "available" and getattr(bed, "cleaning_status", "clean") != "clean":
        raise HTTPException(status_code=400, detail="Bed requires cleaning clearance verification before becoming available.")
    bed.status = payload.status
    if payload.status == "cleaning":
        bed.cleaning_status = "cleaning_required"
    elif payload.status == "maintenance":
        record_condition_event(db, user, "bed_maintenance", f"Bed {bed.bed_number} moved to maintenance.")
    log_audit(db, user, "BED_STATUS_CHANGED", "Bed", bed.bed_number, f"Status={payload.status}")
    db.commit()
    return {"message": f"Bed marked {payload.status}."}


@router.post("/allocate")
def allocate_bed(
    payload: AllocateBedRequest,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    ensure_patient_record_access(user, payload.patient_id, db)
    bed = db.query(Bed).filter(Bed.id == payload.bed_id).first()
    patient = db.query(Patient).filter(Patient.id == payload.patient_id).first()
    if not bed or not patient:
        raise HTTPException(status_code=404, detail="Bed or Patient not found.")
    if bed.status != "available":
        raise HTTPException(status_code=400, detail=f"Bed {bed.bed_number} is currently {bed.status}.")
    if getattr(bed, "cleaning_status", "clean") != "clean":
        raise HTTPException(status_code=400, detail=f"Bed {bed.bed_number} requires cleaning clearance before allocation.")

    bed.status = "occupied"
    alloc = BedAllocation(
        bed_id=bed.id,
        patient_id=patient.id,
        visit_id=payload.visit_id,
        status="active",
        allocated_by_id=user.id,
        notes=payload.notes,
    )
    db.add(alloc)
    db.flush()
    if payload.visit_id:
        visit = db.query(Visit).filter(Visit.id == payload.visit_id).first()
        if visit:
            visit.status = "admitted"
    create_notification(
        db,
        category="bed",
        severity="normal",
        title=f"Bed {bed.bed_number} Allocated",
        message=f"Allocated {bed.bed_number} ({bed.ward.name if bed.ward else ''}) to {patient.full_name}.",
        target_role=RoleName.NURSE,
    )
    create_patient_notification(
        db,
        patient_id=patient.id,
        notification_type="Bed Allocation",
        title=f"Bed Allocated: {bed.bed_number}",
        message=f"You have been assigned bed {bed.bed_number} in {bed.ward.name if bed.ward else 'Inpatient Ward'}.",
        created_by=user.id,
        source_module="bed_allocation",
        reference_id=f"ALLOC-{alloc.id}",
    )
    log_audit(db, user, "BED_ALLOCATED", "Bed", bed.bed_number, f"Allocated to {patient.full_name}")
    db.commit()
    return {"id": alloc.id, "message": f"Bed {bed.bed_number} allocated to {patient.full_name}."}


@router.post("/{bed_id}/release")
def release_bed(
    bed_id: int,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    bed = db.query(Bed).filter(Bed.id == bed_id).first()
    if not bed:
        raise HTTPException(status_code=404, detail="Bed not found.")
    active = (
        db.query(BedAllocation)
        .filter(BedAllocation.bed_id == bed.id, BedAllocation.status == "active")
        .first()
    )
    if active:
        ensure_patient_record_access(user, active.patient_id, db)
        active.status = "released"
        active.released_at = datetime.now(timezone.utc)
    bed.status = "cleaning"
    bed.cleaning_status = "cleaning_required"
    create_notification(
        db,
        category="bed",
        severity="warning",
        title=f"Bed Cleaning Required: {bed.bed_number}",
        message=f"Bed {bed.bed_number} released and requires sanitization clearance before next admission.",
        target_role=RoleName.NURSE,
    )
    log_audit(db, user, "BED_RELEASED", "Bed", bed.bed_number, "Released bed to cleaning_required state")
    db.commit()
    return {"message": f"Bed {bed.bed_number} released and queued for cleaning clearance.", "cleaning_status": "cleaning_required"}


@router.post("/{bed_id}/clear-cleaning")
def verify_bed_cleaning_clearance(
    bed_id: int,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.NURSE, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    bed = db.query(Bed).filter(Bed.id == bed_id).first()
    if not bed:
        raise HTTPException(status_code=404, detail="Bed not found.")
    if bed.status == "occupied":
        raise HTTPException(status_code=400, detail="Cannot clear cleaning on an occupied bed.")
    bed.cleaning_status = "clean"
    bed.cleaned_by_id = user.id
    bed.cleaned_at = datetime.now(timezone.utc)
    bed.status = "available"
    log_audit(db, user, "BED_CLEANING_CLEARED", "Bed", bed.bed_number, f"Sanitization verified by {user.full_name}")
    db.commit()
    return {"message": f"Bed {bed.bed_number} cleaning verified and marked available."}


@router.get("/allocations")
def list_allocation_history(
    user: User = Depends(
        require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.RECEPTIONIST, RoleName.HOSPITAL_MANAGER)
    ),
    db: Session = Depends(get_db),
):
    q = db.query(BedAllocation)
    allowed_ids = get_doctor_allowed_patient_ids(user, db)
    if allowed_ids is not None:
        q = q.filter(BedAllocation.patient_id.in_(allowed_ids)) if allowed_ids else q.filter(BedAllocation.id == -1)
    rows = q.order_by(BedAllocation.allocated_at.desc()).all()
    out = []
    for r in rows:
        patient = db.query(Patient).filter(Patient.id == r.patient_id).first()
        out.append({
            "id": r.id,
            "bed_number": r.bed.bed_number if r.bed else "",
            "ward_name": r.bed.ward.name if (r.bed and r.bed.ward) else "",
            "patient_name": patient.full_name if patient else "",
            "status": r.status,
            "allocated_at": r.allocated_at.isoformat() if r.allocated_at else None,
            "released_at": r.released_at.isoformat() if r.released_at else None,
            "notes": r.notes,
        })
    return out


@router.get("/suggestions")
def suggest_beds(
    preferred_ward_type: str = Query("ICU"),
    _user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    return run_bed_allocation_agent(db, preferred_ward_type=preferred_ward_type)
