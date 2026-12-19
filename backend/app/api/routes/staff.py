from datetime import date, datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.core.security import hash_password
from app.utils.validators import (
    ensure_email_is_unique,
    normalize_and_validate_email,
    normalize_and_validate_phone,
    validate_strong_password,
)

from app.agents.specialized.operational_agents import run_staff_scheduling_agent
from app.agents.supervisor.supervisor_graph import record_condition_event
from app.config import get_settings
from app.core.permissions import RoleName, get_user_role_name, require_roles
from app.database.connection import get_db
from app.models import Department, Doctor, NursingTask, Staff, StaffShift
from app.models.auth import Role, User
from app.services.staff_availability import (
    SHIFT_DEFAULT_HOURS,
    compute_staff_availability,
    find_overlapping_shift,
    hospital_now,
    shift_bounds,
)
from app.utils.audit import create_notification, log_audit

router = APIRouter(prefix="/staff", tags=["Staff & Shifts"])


class StaffCreate(BaseModel):
    full_name: str = Field(..., min_length=2)
    designation: str = Field(..., min_length=2)
    role_name: Optional[str] = Field(
        default=None,
        pattern="^(Nurse|Receptionist|Pharmacist|Lab Staff|Hospital Manager)$",
    )
    department_id: Optional[int] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    username: Optional[str] = Field(default=None, min_length=3, max_length=80)
    password: Optional[str] = Field(default=None, min_length=8)

    @field_validator("phone")
    @classmethod
    def check_phone(cls, v: Optional[str]) -> Optional[str]:
        return normalize_and_validate_phone(v, required=False)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: Optional[str]) -> Optional[str]:
        return normalize_and_validate_email(v, required=False)

    @field_validator("password")
    @classmethod
    def check_password(cls, v: Optional[str]) -> Optional[str]:
        return validate_strong_password(v, required=False)


class ShiftCreate(BaseModel):
    staff_id: int
    department_id: Optional[int] = None
    shift_date: date
    shift_type: str = Field(..., pattern="^(morning|evening|night|custom)$")
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    notes: Optional[str] = None


class ShiftAttendanceUpdate(BaseModel):
    attendance_status: str = Field(..., pattern="^(scheduled|present|absent|completed)$")


class StaffAvailabilityManualUpdate(BaseModel):
    availability_status: str = Field(..., pattern="^(on_duty|off_duty|on_leave)$")


def _serialize_staff_with_availability(db: Session, s: Staff, is_admin_or_mgr: bool, user_map: dict, reference_dt: Optional[datetime] = None) -> dict:
    avail = compute_staff_availability(db, s, reference_dt=reference_dt)
    return {
        "id": s.id,
        "staff_code": s.staff_code,
        "full_name": s.full_name,
        "designation": s.designation,
        "department_id": s.department_id,
        "department_name": s.department.name if s.department else "",
        "phone": s.phone,
        "email": s.email,
        "availability_status": s.availability_status,
        "effective_status": avail["effective_status"],
        "effective_label": avail["effective_label"],
        "availability_reason": avail["reason"],
        "conflicting_shift": avail["conflicting_shift"],
        "can_assign_task": avail["can_assign_task"],
        "active_assignments": avail["active_assignments"],
        "current_shift": avail["current_shift"],
        "next_shift": avail["next_shift"],
        "evaluated_at": avail["evaluated_at"],
        "login_username": user_map[s.user_id].username if (is_admin_or_mgr and s.user_id in user_map) else None,
        "login_role": (user_map[s.user_id].role.name if user_map[s.user_id].role else None) if (is_admin_or_mgr and s.user_id in user_map) else None,
    }


@router.get("")
def list_staff_and_shifts(
    reference_time: Optional[datetime] = Query(None),
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.NURSE, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    now = hospital_now(reference_time)
    staff_rows = db.query(Staff).filter(Staff.is_active.is_(True)).order_by(Staff.id.asc()).all()
    is_admin_or_mgr = get_user_role_name(user) in {RoleName.ADMIN, RoleName.HOSPITAL_MANAGER}
    user_map = {}
    if is_admin_or_mgr:
        uids = [s.user_id for s in staff_rows if s.user_id]
        if uids:
            user_map = {u.id: u for u in db.query(User).filter(User.id.in_(uids)).all()}

    # Keep at most 1 current/latest shift row per active staff so Shift Schedule never displays duplicate names
    all_shifts = db.query(StaffShift).order_by(StaffShift.shift_date.desc(), StaffShift.id.desc()).all()
    active_staff_ids = {s.id for s in staff_rows}
    today_d = now.date()
    latest_by_staff = {}
    for sh in all_shifts:
        if sh.staff_id not in active_staff_ids:
            continue
        prev = latest_by_staff.get(sh.staff_id)
        if prev is None:
            latest_by_staff[sh.staff_id] = sh
        elif sh.shift_date == today_d and prev.shift_date != today_d:
            latest_by_staff[sh.staff_id] = sh

    serialized_shifts = []
    for sh in sorted(latest_by_staff.values(), key=lambda x: x.staff_id):
        s_start, s_end = shift_bounds(sh.shift_date, sh.start_time, sh.end_time)
        if sh.attendance_status == "absent":
            shift_state = "absent"
        elif sh.attendance_status == "completed" or now >= s_end:
            shift_state = "completed"
        elif s_start <= now < s_end:
            shift_state = "active"
        else:
            shift_state = "upcoming"
        serialized_shifts.append({
            "id": sh.id,
            "staff_id": sh.staff_id,
            "staff_name": sh.staff.full_name if sh.staff else "",
            "designation": sh.staff.designation if sh.staff else "",
            "department_name": (db.query(Department).filter(Department.id == sh.department_id).first().name if sh.department_id else ""),
            "shift_date": str(sh.shift_date),
            "shift_type": sh.shift_type,
            "start_time": sh.start_time,
            "end_time": sh.end_time,
            "attendance_status": sh.attendance_status,
            "shift_state": shift_state,
            "notes": sh.notes,
        })

    return {
        "hospital_timezone": get_settings().HOSPITAL_TIMEZONE,
        "evaluated_at": now.isoformat(),
        "staff": [
            _serialize_staff_with_availability(db, s, is_admin_or_mgr, user_map, reference_dt=now)
            for s in staff_rows
        ],
        "shifts": serialized_shifts,
    }


@router.get("/availability")
def get_live_staff_availability(
    reference_time: Optional[datetime] = Query(None),
    _user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.LAB_STAFF, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    now = hospital_now(reference_time)
    staff_rows = db.query(Staff).filter(Staff.is_active.is_(True)).order_by(Staff.id.asc()).all()
    return {
        "hospital_timezone": get_settings().HOSPITAL_TIMEZONE,
        "evaluated_at": now.isoformat(),
        "staff": [_serialize_staff_with_availability(db, s, False, {}, reference_dt=now) for s in staff_rows],
    }


@router.patch("/{staff_id}/availability")
def set_manual_staff_availability(
    staff_id: int,
    payload: StaffAvailabilityManualUpdate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    s = db.query(Staff).filter(Staff.id == staff_id, Staff.is_active.is_(True)).first()
    if not s:
        raise HTTPException(status_code=404, detail="Staff member not found.")
    s.availability_status = payload.availability_status
    linked_doc = db.query(Doctor).filter(Doctor.staff_id == s.id).first()
    if linked_doc:
        linked_doc.availability_status = "available" if payload.availability_status == "on_duty" else "off_duty"
    log_audit(db, user, "STAFF_AVAILABILITY_UPDATED", "Staff", s.staff_code, f"Status={payload.availability_status}")
    db.commit()
    return _serialize_staff_with_availability(db, s, True, {})


@router.post("")
def create_staff_member(
    payload: StaffCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    from app.database.seed import _infer_staff_role

    target_role_name = payload.role_name or _infer_staff_role(payload.designation)
    if target_role_name == RoleName.DOCTOR:
        target_role_name = RoleName.NURSE
    role_obj = db.query(Role).filter(Role.name == target_role_name).first()
    if not role_obj:
        raise HTTPException(status_code=500, detail=f"Role '{target_role_name}' not configured.")

    if payload.username:
        uname = payload.username.strip()
        if db.query(User).filter(User.username == uname).first():
            raise HTTPException(status_code=400, detail="Username already exists.")
    else:
        token = "".join(ch for ch in (payload.full_name.split()[-1].lower() if payload.full_name else "staff") if ch.isalnum()) or "staff"
        prefix = {
            RoleName.NURSE: "nurse",
            RoleName.RECEPTIONIST: "reception",
            RoleName.PHARMACIST: "pharma",
            RoleName.LAB_STAFF: "lab",
            RoleName.HOSPITAL_MANAGER: "manager",
        }.get(target_role_name, "staff")
        base_uname = f"{prefix}.{token}"
        uname = base_uname
        suffix = 1
        while db.query(User).filter(User.username == uname).first():
            suffix += 1
            uname = f"{base_uname}{suffix}"

    clean_email = (payload.email or f"{uname}@mediops.local").strip().lower()
    ensure_email_is_unique(db, clean_email)

    staff_user = User(
        username=uname,
        email=clean_email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password or "Password@123"),
        role_id=role_obj.id,
        department_id=payload.department_id,
        is_active=True,
    )
    db.add(staff_user)
    db.flush()

    count = db.query(Staff).count() + 1
    code = f"STF-{count:03d}"
    while db.query(Staff).filter(Staff.staff_code == code).first():
        count += 1
        code = f"STF-{count:03d}"

    s = Staff(
        staff_code=code,
        user_id=staff_user.id,
        full_name=payload.full_name.strip(),
        designation=payload.designation.strip(),
        department_id=payload.department_id,
        phone=payload.phone,
        email=clean_email,
        availability_status="on_duty",
    )
    db.add(s)
    db.flush()
    log_audit(db, user, "STAFF_ADDED", "Staff", code, f"Added {s.full_name} ({target_role_name}) with login {uname}")
    db.commit()
    return {
        "id": s.id,
        "staff_code": code,
        "username": uname,
        "email": clean_email,
        "role": target_role_name,
        "message": f"Staff profile & {target_role_name} login ({uname}) created.",
    }


@router.post("/shifts")
def schedule_shift(
    payload: ShiftCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    staff = db.query(Staff).filter(Staff.id == payload.staff_id, Staff.is_active.is_(True)).first()
    if not staff:
        raise HTTPException(status_code=404, detail="Staff member not found.")
    if staff.availability_status == "on_leave":
        raise HTTPException(status_code=400, detail=f"{staff.full_name} is currently on leave and cannot be scheduled.")

    default_start, default_end = SHIFT_DEFAULT_HOURS.get(payload.shift_type, ("08:00", "16:00"))
    start_time = (payload.start_time or default_start).strip()
    end_time = (payload.end_time or default_end).strip()
    if start_time == end_time:
        raise HTTPException(status_code=400, detail="Shift start time and end time cannot be identical.")

    conflict = find_overlapping_shift(db, payload.staff_id, payload.shift_date, start_time, end_time)
    if conflict:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Shift conflict: {staff.full_name} already has an overlapping {conflict.shift_type} shift "
                f"({conflict.start_time}–{conflict.end_time}) on {conflict.shift_date}."
            ),
        )

    shift = StaffShift(
        staff_id=payload.staff_id,
        department_id=payload.department_id or staff.department_id,
        shift_date=payload.shift_date,
        shift_type=payload.shift_type,
        start_time=start_time,
        end_time=end_time,
        notes=payload.notes,
    )
    db.add(shift)
    db.flush()
    log_audit(db, user, "SHIFT_SCHEDULED", "StaffShift", str(shift.id), f"{staff.full_name} on {payload.shift_date} ({start_time}-{end_time})")
    db.commit()
    avail = compute_staff_availability(db, staff)
    return {"id": shift.id, "message": "Shift scheduled successfully.", "staff_availability": avail}


@router.patch("/shifts/{shift_id}")
def update_shift_attendance(
    shift_id: int,
    payload: ShiftAttendanceUpdate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER, RoleName.NURSE)),
    db: Session = Depends(get_db),
):
    shift = db.query(StaffShift).filter(StaffShift.id == shift_id).first()
    if not shift:
        raise HTTPException(status_code=404, detail="Shift not found.")
    shift.attendance_status = payload.attendance_status
    # Keep any other shift entries for this staff on the same date synced so duplicate shifts never conflict
    other_same_day = (
        db.query(StaffShift)
        .filter(StaffShift.staff_id == shift.staff_id, StaffShift.shift_date == shift.shift_date, StaffShift.id != shift.id)
        .all()
    )
    for osh in other_same_day:
        osh.attendance_status = payload.attendance_status
    if shift.staff:
        if payload.attendance_status == "present":
            shift.staff.availability_status = "on_duty"
        elif payload.attendance_status in {"absent", "completed"}:
            shift.staff.availability_status = "off_duty"
        else:
            shift.staff.availability_status = "on_duty"

        linked_doc = db.query(Doctor).filter(Doctor.staff_id == shift.staff.id).first()
        if linked_doc:
            if payload.attendance_status in {"present", "scheduled"}:
                linked_doc.availability_status = "available"
            elif payload.attendance_status in {"absent", "completed"}:
                linked_doc.availability_status = "off_duty"
    if payload.attendance_status == "absent" and shift.staff:
        record_condition_event(
            db,
            user,
            "staff_shortage",
            f"{shift.staff.full_name} marked absent for {shift.shift_type} shift on {shift.shift_date}.",
        )
    log_audit(db, user, "SHIFT_ATTENDANCE_UPDATED", "StaffShift", str(shift.id), f"Attendance={payload.attendance_status}")
    db.commit()
    return {"message": "Shift attendance updated."}


class ShiftReplacementRequest(BaseModel):
    replacement_staff_id: int
    reason: Optional[str] = None


class WorkloadRedistributeRequest(BaseModel):
    from_staff_id: int
    to_staff_id: int
    max_tasks: int = Field(2, ge=1, le=20)


@router.post("/shifts/{shift_id}/replace")
def replace_shift_staff(
    shift_id: int,
    payload: ShiftReplacementRequest,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    shift = db.query(StaffShift).filter(StaffShift.id == shift_id).first()
    rep = db.query(Staff).filter(Staff.id == payload.replacement_staff_id, Staff.is_active.is_(True)).first()
    if not shift or not rep:
        raise HTTPException(status_code=404, detail="Shift or replacement staff not found.")
    conflict = find_overlapping_shift(
        db, rep.id, shift.shift_date, shift.start_time, shift.end_time, exclude_shift_id=shift.id
    )
    if conflict:
        raise HTTPException(
            status_code=409,
            detail=f"{rep.full_name} already has an overlapping shift ({conflict.start_time}–{conflict.end_time}) on {conflict.shift_date}.",
        )
    prev_name = shift.staff.full_name if shift.staff else f"Staff #{shift.staff_id}"
    shift.staff_id = rep.id
    shift.attendance_status = "scheduled"
    shift.notes = f"Replacement for {prev_name}. {payload.reason or ''}".strip()
    create_notification(
        db,
        category="doctor",
        severity="normal",
        title=f"Shift Replacement Assigned: {rep.full_name}",
        message=f"Assigned to {shift.shift_type} shift on {shift.shift_date} replacing {prev_name}.",
        target_role=RoleName.NURSE,
    )
    log_audit(db, user, "SHIFT_STAFF_REPLACED", "StaffShift", str(shift.id), f"{prev_name} -> {rep.full_name}")
    db.commit()
    return {"message": f"Shift reassigned from {prev_name} to {rep.full_name}."}


@router.post("/workload/redistribute")
def redistribute_staff_workload(
    payload: WorkloadRedistributeRequest,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    if payload.from_staff_id == payload.to_staff_id:
        raise HTTPException(status_code=400, detail="Source and target staff must differ.")
    src = db.query(Staff).filter(Staff.id == payload.from_staff_id).first()
    dst = db.query(Staff).filter(Staff.id == payload.to_staff_id, Staff.is_active.is_(True)).first()
    if not src or not dst:
        raise HTTPException(status_code=404, detail="Source or target staff not found.")
    tasks = (
        db.query(NursingTask)
        .filter(NursingTask.assigned_nurse_id == src.id, NursingTask.status != "completed")
        .order_by(NursingTask.created_at.asc())
        .limit(payload.max_tasks)
        .all()
    )
    for t in tasks:
        t.assigned_nurse_id = dst.id
    log_audit(db, user, "STAFF_WORKLOAD_REDISTRIBUTED", "Staff", dst.staff_code, f"Transferred {len(tasks)} task(s) from {src.full_name} to {dst.full_name}")
    db.commit()
    return {"reassigned_count": len(tasks), "message": f"Transferred {len(tasks)} pending task(s) to {dst.full_name}."}


@router.get("/suggestions")
def get_shift_suggestions(
    target_date: Optional[date] = Query(None),
    _user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER, RoleName.NURSE)),
    db: Session = Depends(get_db),
):
    return run_staff_scheduling_agent(db, target_date=target_date)
