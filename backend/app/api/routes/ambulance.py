from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session
from app.utils.validators import normalize_and_validate_phone

from app.core.permissions import RoleName, require_roles
from app.database.connection import get_db
from app.models import Ambulance, AmbulanceRequest, Patient
from app.models.auth import User
from app.utils.audit import create_notification, log_audit

router = APIRouter(prefix="/ambulance", tags=["Ambulance Management"])


class AmbulanceCreate(BaseModel):
    vehicle_number: str = Field(..., min_length=3)
    ambulance_type: str = "ALS"
    driver_name: str = Field(..., min_length=2)
    driver_phone: str = Field(..., min_length=10, max_length=15)
    current_location: Optional[str] = "Main Emergency Bay"

    @field_validator("driver_phone")
    @classmethod
    def check_driver_phone(cls, v: str) -> str:
        return normalize_and_validate_phone(v, required=True)


class AmbulanceRequestCreate(BaseModel):
    patient_id: Optional[int] = None
    pickup_location: str = Field(..., min_length=3)
    destination: str = "MEDIOPS Emergency Bay"
    priority: str = Field("urgent", pattern="^(emergency|urgent|standard)$")
    ambulance_id: Optional[int] = None
    notes: Optional[str] = None


class RequestStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(requested|dispatched|completed|cancelled)$")
    ambulance_id: Optional[int] = None


@router.get("")
def list_ambulances_and_requests(
    _user: User = Depends(
        require_roles(RoleName.ADMIN, RoleName.RECEPTIONIST, RoleName.NURSE, RoleName.DOCTOR, RoleName.HOSPITAL_MANAGER)
    ),
    db: Session = Depends(get_db),
):
    fleet = db.query(Ambulance).filter(Ambulance.is_active.is_(True)).order_by(Ambulance.id.asc()).all()
    requests = db.query(AmbulanceRequest).order_by(AmbulanceRequest.requested_at.desc()).all()

    return {
        "fleet": [
            {
                "id": a.id,
                "vehicle_number": a.vehicle_number,
                "ambulance_type": a.ambulance_type,
                "driver_name": a.driver_name,
                "driver_phone": a.driver_phone,
                "availability_status": a.availability_status,
                "current_location": a.current_location,
                "latitude": getattr(a, "latitude", None),
                "longitude": getattr(a, "longitude", None),
                "eta_minutes": getattr(a, "eta_minutes", None),
            }
            for a in fleet
        ],
        "requests": [
            {
                "id": r.id,
                "request_code": r.request_code,
                "patient_id": r.patient_id,
                "patient_name": (db.query(Patient).filter(Patient.id == r.patient_id).first().full_name if r.patient_id else "External / Unregistered"),
                "ambulance_id": r.ambulance_id,
                "vehicle_number": r.ambulance.vehicle_number if r.ambulance else None,
                "pickup_location": r.pickup_location,
                "destination": r.destination,
                "priority": r.priority,
                "status": r.status,
                "requested_at": r.requested_at.isoformat() if r.requested_at else None,
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
                "notes": r.notes,
            }
            for r in requests
        ],
    }


@router.post("/fleet")
def register_ambulance(
    payload: AmbulanceCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    if db.query(Ambulance).filter(Ambulance.vehicle_number == payload.vehicle_number).first():
        raise HTTPException(status_code=400, detail="Vehicle number already registered.")
    amb = Ambulance(**payload.model_dump(), availability_status="available")
    db.add(amb)
    db.flush()
    log_audit(db, user, "AMBULANCE_REGISTERED", "Ambulance", amb.vehicle_number, f"Driver {amb.driver_name}")
    db.commit()
    return {"id": amb.id, "message": "Ambulance registered."}


@router.post("/requests")
def create_transport_request(
    payload: AmbulanceRequestCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.RECEPTIONIST, RoleName.NURSE, RoleName.DOCTOR, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    amb = None
    if payload.ambulance_id:
        amb = db.query(Ambulance).filter(Ambulance.id == payload.ambulance_id).first()
        if not amb or amb.availability_status != "available":
            raise HTTPException(status_code=400, detail="Selected ambulance is not available.")

    count = db.query(AmbulanceRequest).count() + 1
    code = f"AMB-{datetime.now(timezone.utc).year}-{count:03d}"
    status = "dispatched" if amb else "requested"
    if amb:
        amb.availability_status = "dispatched"

    req = AmbulanceRequest(
        request_code=code,
        patient_id=payload.patient_id,
        ambulance_id=amb.id if amb else None,
        pickup_location=payload.pickup_location,
        destination=payload.destination,
        priority=payload.priority,
        status=status,
        requested_by_id=user.id,
        notes=payload.notes,
    )
    db.add(req)
    create_notification(
        db,
        category="ambulance",
        severity="critical" if payload.priority == "emergency" else "normal",
        title=f"Ambulance Request {code} ({status})",
        message=f"Pickup: {payload.pickup_location} -> {payload.destination}",
        target_role=RoleName.RECEPTIONIST,
    )
    log_audit(db, user, "AMBULANCE_REQUESTED", "AmbulanceRequest", code, f"Status={status}")
    db.commit()
    return {"id": req.id, "request_code": code, "status": status, "message": "Ambulance request recorded."}


@router.patch("/requests/{req_id}")
def update_transport_request(
    req_id: int,
    payload: RequestStatusUpdate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.RECEPTIONIST, RoleName.NURSE, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    req = db.query(AmbulanceRequest).filter(AmbulanceRequest.id == req_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Transport request not found.")

    if payload.ambulance_id and not req.ambulance_id:
        amb = db.query(Ambulance).filter(Ambulance.id == payload.ambulance_id).first()
        if not amb or amb.availability_status != "available":
            raise HTTPException(status_code=400, detail="Ambulance unavailable.")
        req.ambulance_id = amb.id
        amb.availability_status = "dispatched"

    req.status = payload.status
    if payload.status in {"completed", "cancelled"}:
        req.completed_at = datetime.now(timezone.utc)
        if req.ambulance:
            req.ambulance.availability_status = "available"
    elif payload.status == "dispatched" and req.ambulance:
        req.ambulance.availability_status = "dispatched"

    log_audit(db, user, "AMBULANCE_STATUS_UPDATED", "AmbulanceRequest", req.request_code, f"Status={payload.status}")
    db.commit()
    return {"message": f"Transport request marked {payload.status}."}


class AmbulanceTelemetryUpdate(BaseModel):
    current_location: str = Field(..., min_length=2)
    latitude: Optional[str] = None
    longitude: Optional[str] = None
    eta_minutes: Optional[int] = Field(None, ge=0, le=300)


@router.patch("/fleet/{amb_id}/telemetry")
def update_ambulance_telemetry(
    amb_id: int,
    payload: AmbulanceTelemetryUpdate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.RECEPTIONIST, RoleName.NURSE, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    amb = db.query(Ambulance).filter(Ambulance.id == amb_id).first()
    if not amb:
        raise HTTPException(status_code=404, detail="Ambulance not found.")
    amb.current_location = payload.current_location.strip()
    amb.latitude = payload.latitude
    amb.longitude = payload.longitude
    amb.eta_minutes = payload.eta_minutes
    log_audit(db, user, "AMBULANCE_TELEMETRY_UPDATED", "Ambulance", amb.vehicle_number, f"Location={amb.current_location}, ETA={payload.eta_minutes}")
    db.commit()
    return {"message": f"Updated live telemetry for {amb.vehicle_number}."}
