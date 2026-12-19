from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from app.utils.validators import ensure_email_is_unique, normalize_and_validate_email, validate_strong_password

from app.agents.specialized.operational_agents import run_doctor_assignment_agent
from app.agents.supervisor.supervisor_graph import record_condition_event
from app.core.permissions import RoleName, get_current_doctor_profile, get_user_role_name, require_roles
from app.core.security import hash_password
from app.database.connection import get_db
from app.models import Department, Doctor, DoctorAssignment, Patient, Staff, Visit
from app.models.auth import DoctorRegistrationRequest, Role, User
from app.services.otp_service import send_doctor_approval_email_via_brevo
from app.utils.audit import create_notification, log_audit

router = APIRouter(prefix="/doctors", tags=["Doctors & Assignments"])


class DoctorCreate(BaseModel):
    full_name: str = Field(..., min_length=2)
    specialization: str = Field(..., min_length=2)
    department_id: int
    qualification: Optional[str] = None
    experience_years: int = Field(1, ge=0, le=70)
    max_active_patients: int = Field(8, ge=1, le=50)
    consultation_fee: float = Field(500.0, ge=0)
    username: Optional[str] = Field(default=None, min_length=3, max_length=80)
    email: Optional[str] = None
    password: Optional[str] = Field(default=None, min_length=8)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: Optional[str]) -> Optional[str]:
        return normalize_and_validate_email(v, required=False)

    @field_validator("password")
    @classmethod
    def check_password(cls, v: Optional[str]) -> Optional[str]:
        return validate_strong_password(v, required=False)


class DoctorAvailabilityUpdate(BaseModel):
    availability_status: str = Field(..., pattern="^(available|busy|off_duty)$")


class AssignDoctorRequest(BaseModel):
    visit_id: int
    doctor_id: int
    assignment_reason: Optional[str] = None


class ReviewDecisionRequest(BaseModel):
    notes: Optional[str] = None


@router.get("")
def list_doctors(
    department_id: Optional[int] = Query(None),
    availability: Optional[str] = Query(None),
    user: User = Depends(
        require_roles(
            RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE,
            RoleName.RECEPTIONIST, RoleName.HOSPITAL_MANAGER,
        )
    ),
    db: Session = Depends(get_db),
):
    q = db.query(Doctor).filter(Doctor.is_active.is_(True))
    if get_user_role_name(user) == RoleName.DOCTOR:
        my_doc = get_current_doctor_profile(user, db)
        if not my_doc:
            return []
        q = q.filter(Doctor.id == my_doc.id)
    if department_id:
        q = q.filter(Doctor.department_id == department_id)
    if availability:
        q = q.filter(Doctor.availability_status == availability)

    doctors = q.order_by(Doctor.id.asc()).all()
    is_admin_or_mgr = get_user_role_name(user) in {RoleName.ADMIN, RoleName.HOSPITAL_MANAGER}
    username_by_uid = {}
    if is_admin_or_mgr:
        uids = [d.user_id for d in doctors if d.user_id]
        if uids:
            username_by_uid = {
                u.id: u.username for u in db.query(User).filter(User.id.in_(uids)).all()
            }

    results = []
    for d in doctors:
        active_assignments = (
            db.query(DoctorAssignment)
            .filter(DoctorAssignment.doctor_id == d.id, DoctorAssignment.status == "active")
            .order_by(DoctorAssignment.assigned_at.desc())
            .all()
        )
        assigned_patients = []
        seen_pids = set()
        for a in active_assignments:
            p = db.query(Patient).filter(Patient.id == a.patient_id).first()
            v = db.query(Visit).filter(Visit.id == a.visit_id).first()
            if not p or p.is_archived or p.id in seen_pids:
                continue
            seen_pids.add(p.id)
            assigned_patients.append({
                "patient_id": p.id,
                "patient_code": p.patient_code,
                "patient_name": p.full_name,
                "visit_id": v.id if v else None,
                "visit_code": v.visit_code if v else "",
                "chief_complaint": v.chief_complaint if v else "",
                "visit_status": v.status if v else "",
                "department_name": v.department.name if v and v.department else (d.department.name if d.department else ""),
                "assigned_at": a.assigned_at.isoformat() if a.assigned_at else None,
            })
        results.append({
            "id": d.id,
            "doctor_code": d.doctor_code,
            "full_name": d.full_name,
            "specialization": d.specialization,
            "department_id": d.department_id,
            "department_name": d.department.name if d.department else "",
            "qualification": d.qualification,
            "experience_years": d.experience_years,
            "availability_status": d.availability_status,
            "active_patient_count": len(active_assignments),
            "max_active_patients": d.max_active_patients,
            "consultation_fee": float(d.consultation_fee),
            "login_username": username_by_uid.get(d.user_id) if is_admin_or_mgr else None,
            "assigned_patients": assigned_patients,
        })
    return results


@router.post("")
def create_doctor(
    payload: DoctorCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    doctor_role = db.query(Role).filter(Role.name == RoleName.DOCTOR).first()
    if not doctor_role:
        raise HTTPException(status_code=500, detail="Doctor role is not configured.")

    if payload.username:
        uname = payload.username.strip()
        if db.query(User).filter(User.username == uname).first():
            raise HTTPException(status_code=400, detail="Username already exists.")
    else:
        last_token = "".join(ch for ch in (payload.full_name.split()[-1].lower() if payload.full_name else "doctor") if ch.isalnum()) or "doctor"
        base_uname = f"dr.{last_token}"
        uname = base_uname
        suffix = 1
        while db.query(User).filter(User.username == uname).first():
            suffix += 1
            uname = f"{base_uname}{suffix}"

    clean_email = (payload.email if payload.email else f"{uname}@mediops.local")
    ensure_email_is_unique(db, clean_email)

    doc_user = User(
        username=uname,
        email=clean_email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password or "Password@123"),
        role_id=doctor_role.id,
        department_id=payload.department_id,
        is_active=True,
    )
    db.add(doc_user)
    db.flush()

    count = db.query(Doctor).count() + 101
    code = f"DOC-{count}"
    while db.query(Doctor).filter(Doctor.doctor_code == code).first():
        count += 1
        code = f"DOC-{count}"

    doc = Doctor(
        doctor_code=code,
        user_id=doc_user.id,
        full_name=payload.full_name.strip(),
        specialization=payload.specialization,
        department_id=payload.department_id,
        qualification=payload.qualification,
        experience_years=payload.experience_years,
        max_active_patients=payload.max_active_patients,
        consultation_fee=payload.consultation_fee,
        availability_status="available",
    )
    db.add(doc)
    db.flush()
    log_audit(db, user, "DOCTOR_ADDED", "Doctor", code, f"Added doctor {doc.full_name} with login {uname}")
    db.commit()
    return {
        "id": doc.id,
        "doctor_code": doc.doctor_code,
        "username": uname,
        "email": clean_email,
        "message": f"Doctor profile & login ({uname}) created.",
    }


@router.patch("/{doctor_id}/availability")
def update_doctor_availability(
    doctor_id: int,
    payload: DoctorAvailabilityUpdate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    doc = db.query(Doctor).filter(Doctor.id == doctor_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Doctor not found.")
    if get_user_role_name(user) == RoleName.DOCTOR and doc.user_id != user.id:
        raise HTTPException(status_code=403, detail="Doctors may only update their own availability status.")
    doc.availability_status = payload.availability_status
    if payload.availability_status == "off_duty":
        record_condition_event(db, user, "doctor_unavailable", f"{doc.full_name} ({doc.specialization}) marked off_duty.")
    log_audit(db, user, "DOCTOR_AVAILABILITY_UPDATED", "Doctor", doc.doctor_code, f"Status={payload.availability_status}")
    db.commit()
    return {"message": "Doctor availability updated."}


@router.get("/assignments")
def list_assignments(
    user: User = Depends(
        require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.RECEPTIONIST, RoleName.HOSPITAL_MANAGER)
    ),
    db: Session = Depends(get_db),
):
    q = db.query(DoctorAssignment)
    if get_user_role_name(user) == RoleName.DOCTOR:
        my_doc = get_current_doctor_profile(user, db)
        if not my_doc:
            return []
        q = q.filter(DoctorAssignment.doctor_id == my_doc.id)
    rows = q.order_by(DoctorAssignment.assigned_at.desc()).all()
    out = []
    for a in rows:
        patient = db.query(Patient).filter(Patient.id == a.patient_id).first()
        visit = db.query(Visit).filter(Visit.id == a.visit_id).first()
        out.append({
            "id": a.id,
            "visit_id": a.visit_id,
            "visit_code": visit.visit_code if visit else "",
            "patient_id": a.patient_id,
            "patient_name": patient.full_name if patient else "",
            "doctor_id": a.doctor_id,
            "doctor_name": a.doctor.full_name if a.doctor else "",
            "specialization": a.doctor.specialization if a.doctor else "",
            "assignment_reason": a.assignment_reason,
            "status": a.status,
            "assigned_at": a.assigned_at.isoformat() if a.assigned_at else None,
        })
    return out


@router.post("/assignments")
def assign_doctor(
    payload: AssignDoctorRequest,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    visit = db.query(Visit).filter(Visit.id == payload.visit_id).first()
    doctor = db.query(Doctor).filter(Doctor.id == payload.doctor_id).first()
    if not visit or not doctor:
        raise HTTPException(status_code=404, detail="Visit or Doctor not found.")
    if get_user_role_name(user) == RoleName.DOCTOR:
        my_doc = get_current_doctor_profile(user, db)
        if not my_doc or doctor.id != my_doc.id:
            raise HTTPException(status_code=403, detail="Doctors may not assign other doctors.")

    # Strict eligibility validation: off-duty, capacity, department alignment, and duplicate active checks
    if doctor.availability_status == "off_duty":
        raise HTTPException(status_code=400, detail=f"{doctor.full_name} is currently off duty and cannot be assigned.")
    active_load = (
        db.query(DoctorAssignment)
        .filter(DoctorAssignment.doctor_id == doctor.id, DoctorAssignment.status == "active")
        .count()
    )
    if active_load >= doctor.max_active_patients:
        raise HTTPException(
            status_code=400,
            detail=f"{doctor.full_name} is at full active capacity ({active_load}/{doctor.max_active_patients}).",
        )
    if visit.department_id and visit.department_id != doctor.department_id and not (payload.assignment_reason or "").strip():
        raise HTTPException(
            status_code=400,
            detail="Selected doctor belongs to a different department than the patient visit. Provide an explicit cross-department reason.",
        )
    duplicate = (
        db.query(DoctorAssignment)
        .filter(
            DoctorAssignment.visit_id == visit.id,
            DoctorAssignment.doctor_id == doctor.id,
            DoctorAssignment.status == "active",
        )
        .first()
    )
    if duplicate:
        raise HTTPException(status_code=409, detail=f"{doctor.full_name} is already actively assigned to visit {visit.visit_code}.")

    assignment = DoctorAssignment(
        visit_id=visit.id,
        patient_id=visit.patient_id,
        doctor_id=doctor.id,
        assignment_reason=payload.assignment_reason or "Assigned via Doctor Coordination",
        status="active",
        assigned_by_id=user.id,
    )
    db.add(assignment)
    create_notification(
        db,
        category="doctor",
        severity="normal",
        title=f"Doctor Assigned: {doctor.full_name}",
        message=f"Assigned to visit {visit.visit_code} ({visit.chief_complaint}).",
        user_id=doctor.user_id,
        target_role=None if doctor.user_id else RoleName.DOCTOR,
    )
    log_audit(db, user, "DOCTOR_ASSIGNED", "DoctorAssignment", visit.visit_code, f"Assigned {doctor.full_name}")
    db.commit()
    return {"id": assignment.id, "message": "Doctor assigned to visit."}


@router.get("/suggestions")
def get_doctor_suggestions(
    department_name: Optional[str] = Query(None),
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    result = run_doctor_assignment_agent(db, department_name=department_name)
    if get_user_role_name(user) == RoleName.DOCTOR:
        my_doc = get_current_doctor_profile(user, db)
        own_candidates = [
            c for c in result.get("candidates", []) if my_doc and c.get("doctor_id") == my_doc.id
        ]
        result["candidates"] = own_candidates
        rec = result.get("recommended_doctor")
        if not my_doc or not rec or rec.get("doctor_id") != my_doc.id:
            result["recommended_doctor"] = own_candidates[0] if own_candidates else None
        result["conflicts"] = [
            cf for cf in result.get("conflicts", []) if my_doc and my_doc.full_name in cf
        ]
    return result


@router.get("/registration-requests")
def list_doctor_registration_requests(
    status_filter: Optional[str] = Query(None),
    _admin: User = Depends(require_roles(RoleName.ADMIN)),
    db: Session = Depends(get_db),
):
    q = db.query(DoctorRegistrationRequest)
    if status_filter:
        q = q.filter(DoctorRegistrationRequest.status == status_filter)
    rows = q.order_by(DoctorRegistrationRequest.created_at.desc()).all()
    dept_map = {d.id: d.name for d in db.query(Department).all()}
    return [
        {
            "id": r.id,
            "requested_role": r.requested_role or RoleName.DOCTOR,
            "full_name": r.full_name,
            "username": r.username,
            "email": r.email,
            "specialization": r.specialization,
            "department_id": r.department_id,
            "department_name": dept_map.get(r.department_id, "General"),
            "qualification": r.qualification,
            "experience_years": r.experience_years,
            "contact_number": r.contact_number,
            "status": r.status,
            "review_notes": r.review_notes,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
        }
        for r in rows
    ]


@router.post("/registration-requests/{request_id}/approve")
def approve_doctor_registration_request(
    request_id: int,
    payload: Optional[ReviewDecisionRequest] = None,
    admin: User = Depends(require_roles(RoleName.ADMIN)),
    db: Session = Depends(get_db),
):
    req = db.query(DoctorRegistrationRequest).filter(DoctorRegistrationRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Registration request not found.")
    if req.status != "pending":
        raise HTTPException(status_code=400, detail=f"Request has already been {req.status}.")

    target_role_name = req.requested_role or RoleName.DOCTOR
    target_role = db.query(Role).filter(Role.name == target_role_name).first()
    if not target_role:
        raise HTTPException(status_code=500, detail=f"Role '{target_role_name}' is not configured.")

    if db.query(User).filter(or_(User.username == req.username, func.lower(User.email) == req.email.lower())).first():
        raise HTTPException(status_code=409, detail="Username or email already belongs to an active account.")

    new_user = User(
        username=req.username,
        email=req.email.lower(),
        full_name=req.full_name,
        hashed_password=req.hashed_password,
        role_id=target_role.id,
        department_id=req.department_id,
        is_active=True,
    )
    db.add(new_user)
    db.flush()

    stf_count = db.query(Staff).count() + 1
    stf_code = f"STF-{stf_count:03d}"
    while db.query(Staff).filter(Staff.staff_code == stf_code).first():
        stf_count += 1
        stf_code = f"STF-{stf_count:03d}"

    staff_rec = Staff(
        staff_code=stf_code,
        user_id=new_user.id,
        full_name=req.full_name,
        designation=req.specialization or target_role_name,
        department_id=req.department_id,
        phone=req.contact_number,
        email=req.email.lower(),
        availability_status="on_duty",
    )
    db.add(staff_rec)
    db.flush()

    profile_code = stf_code
    doc_code = None
    if target_role_name == RoleName.DOCTOR:
        d_count = db.query(Doctor).count() + 101
        doc_code = f"DOC-{d_count}"
        while db.query(Doctor).filter(Doctor.doctor_code == doc_code).first():
            d_count += 1
            doc_code = f"DOC-{d_count}"

        doc = Doctor(
            doctor_code=doc_code,
            staff_id=staff_rec.id,
            user_id=new_user.id,
            full_name=req.full_name,
            specialization=req.specialization or "General Medicine",
            department_id=req.department_id,
            qualification=req.qualification,
            experience_years=req.experience_years,
            availability_status="available",
            max_active_patients=8,
            consultation_fee=700.0,
        )
        db.add(doc)
        db.flush()
        req.created_doctor_id = doc.id
        profile_code = doc_code

    req.status = "approved"
    req.reviewed_by_id = admin.id
    req.reviewed_at = datetime.now(timezone.utc)
    req.review_notes = payload.notes if payload and payload.notes else "Approved by Hospital Admin"

    notif_cat = "Doctor Registration" if target_role_name == RoleName.DOCTOR else "Staff Registration"
    create_notification(
        db,
        category=notif_cat,
        title=f"{target_role_name} Account Approved",
        message=f"Welcome {req.full_name}! Your MEDIOPS {target_role_name} account ({profile_code}) is now active.",
        severity="normal",
        user_id=new_user.id,
        target_role=target_role_name,
    )
    log_audit(
        db,
        admin,
        "STAFF_REGISTRATION_APPROVED",
        "DoctorRegistrationRequest",
        str(req.id),
        f"Approved {target_role_name} {req.full_name} -> {profile_code} ({req.username}, {req.email})",
    )
    db.commit()

    email_result = send_doctor_approval_email_via_brevo(
        recipient_email=req.email,
        doctor_name=req.full_name,
        username=req.username,
        specialization=req.specialization or target_role_name,
        approved=True,
        doctor_code=profile_code,
        role_name=target_role_name,
    )
    return {
        "message": f"{target_role_name} account approved for {req.full_name} ({profile_code}). Email notification sent to {req.email}.",
        "requested_role": target_role_name,
        "profile_code": profile_code,
        "doctor_code": doc_code,
        "staff_code": stf_code,
        "username": new_user.username,
        "email": new_user.email,
        "email_notification": email_result,
    }


@router.post("/registration-requests/{request_id}/reject")
def reject_doctor_registration_request(
    request_id: int,
    payload: Optional[ReviewDecisionRequest] = None,
    admin: User = Depends(require_roles(RoleName.ADMIN)),
    db: Session = Depends(get_db),
):
    req = db.query(DoctorRegistrationRequest).filter(DoctorRegistrationRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Registration request not found.")
    if req.status != "pending":
        raise HTTPException(status_code=400, detail=f"Request has already been {req.status}.")

    target_role_name = req.requested_role or RoleName.DOCTOR
    req.status = "rejected"
    req.reviewed_by_id = admin.id
    req.reviewed_at = datetime.now(timezone.utc)
    req.review_notes = payload.notes if payload and payload.notes else "Declined by Hospital Admin"

    log_audit(
        db,
        admin,
        "STAFF_REGISTRATION_REJECTED",
        "DoctorRegistrationRequest",
        str(req.id),
        f"Rejected {target_role_name} {req.full_name} ({req.email}): {req.review_notes}",
    )
    db.commit()

    email_result = send_doctor_approval_email_via_brevo(
        recipient_email=req.email,
        doctor_name=req.full_name,
        username=req.username,
        specialization=req.specialization or target_role_name,
        approved=False,
        review_notes=req.review_notes,
        role_name=target_role_name,
    )
    return {
        "message": f"{target_role_name} registration request for {req.full_name} rejected.",
        "email_notification": email_result,
    }
