from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import Any, Dict, Optional, Tuple
from zoneinfo import ZoneInfo
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.permissions import RoleName
from app.models import DiagnosticOrder, NursingTask, Staff, StaffShift


SHIFT_DEFAULT_HOURS = {
    "morning": ("08:00", "16:00"),
    "evening": ("14:00", "22:00"),
    "night": ("22:00", "06:00"),
}


def get_hospital_tz() -> tzinfo:
    tz_name = (get_settings().HOSPITAL_TIMEZONE or "Asia/Kolkata").strip()
    try:
        return ZoneInfo(tz_name)
    except Exception:
        if tz_name in {"Asia/Kolkata", "Asia/Calcutta", "IST"}:
            return timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")
        return timezone.utc


def hospital_now(reference_dt: Optional[datetime] = None) -> datetime:
    tz = get_hospital_tz()
    if reference_dt is None:
        return datetime.now(tz)
    return reference_dt.astimezone(tz) if reference_dt.tzinfo else reference_dt.replace(tzinfo=tz)


def parse_hhmm(value: str, fallback: str = "08:00") -> time:
    raw = (value or fallback).strip()
    parts = raw.split(":")
    try:
        hh = max(0, min(23, int(parts[0])))
        mm = max(0, min(59, int(parts[1]))) if len(parts) > 1 else 0
        return time(hh, mm)
    except Exception:
        f_parts = fallback.split(":")
        return time(int(f_parts[0]), int(f_parts[1]))


def shift_bounds(shift_date: date, start_time: str, end_time: str) -> Tuple[datetime, datetime]:
    tz = get_hospital_tz()
    st = parse_hhmm(start_time, "08:00")
    et = parse_hhmm(end_time, "16:00")
    start_dt = datetime.combine(shift_date, st, tzinfo=tz)
    end_dt = datetime.combine(shift_date, et, tzinfo=tz)
    if et <= st:
        end_dt += timedelta(days=1)
    return start_dt, end_dt


def find_overlapping_shift(
    db: Session,
    staff_id: int,
    shift_date: date,
    start_time: str,
    end_time: str,
    exclude_shift_id: Optional[int] = None,
) -> Optional[StaffShift]:
    new_start, new_end = shift_bounds(shift_date, start_time, end_time)
    window_dates = [shift_date - timedelta(days=1), shift_date, shift_date + timedelta(days=1)]
    candidates = (
        db.query(StaffShift)
        .filter(
            StaffShift.staff_id == staff_id,
            StaffShift.shift_date.in_(window_dates),
            StaffShift.attendance_status != "completed",
        )
        .all()
    )
    for sh in candidates:
        if exclude_shift_id and sh.id == exclude_shift_id:
            continue
        if sh.attendance_status == "absent":
            continue
        ex_start, ex_end = shift_bounds(sh.shift_date, sh.start_time, sh.end_time)
        if new_start < ex_end and new_end > ex_start:
            return sh
    return None


def get_staff_portal_role(staff: Staff) -> Optional[str]:
    if staff.user and staff.user.role:
        return staff.user.role.name
    return None


def is_nurse_staff(staff: Staff) -> bool:
    role_name = get_staff_portal_role(staff)
    if role_name:
        return role_name == RoleName.NURSE
    desig = (staff.designation or "").lower()
    return any(tok in desig for tok in ("nurse", "nursing", " rn")) or desig.endswith("rn")


def is_lab_staff(staff: Staff, category: Optional[str] = None) -> bool:
    role_name = get_staff_portal_role(staff)
    if role_name:
        if role_name != RoleName.LAB_STAFF:
            return False
    else:
        desig = (staff.designation or "").lower()
        if not any(tok in desig for tok in ("lab", "technologist", "technician", "pathology", "radiology", "microbiology", "biochemistry")):
            return False

    if category and category.strip():
        cat = category.strip().lower()
        desig = (staff.designation or "").lower()
        dept_name = (staff.department.name if staff.department else "").lower()
        # General laboratory technologists cover all categories unless staff holds a distinct non-matching subspecialty tag
        subspecialties = ("radiology", "hematology", "biochemistry", "microbiology")
        matched_sub = [sp for sp in subspecialties if sp in desig]
        if matched_sub and cat not in matched_sub and "pathology" not in dept_name:
            return False
    return True


def compute_staff_availability(
    db: Session,
    staff: Staff,
    reference_dt: Optional[datetime] = None,
) -> Dict[str, Any]:
    now = hospital_now(reference_dt)
    today = now.date()

    # Check active shift(s) spanning right now (including yesterday's overnight shift)
    relevant_dates = [today - timedelta(days=1), today]
    shifts = (
        db.query(StaffShift)
        .filter(StaffShift.staff_id == staff.id, StaffShift.shift_date >= relevant_dates[0])
        .order_by(StaffShift.shift_date.asc(), StaffShift.start_time.asc())
        .all()
    )
    latest_shift = (
        db.query(StaffShift)
        .filter(StaffShift.staff_id == staff.id)
        .order_by(StaffShift.shift_date.desc(), StaffShift.id.desc())
        .first()
    )
    has_present_attendance = (
        reference_dt is None and latest_shift is not None and latest_shift.attendance_status == "present"
    )
    has_absent_latest = (
        reference_dt is None and latest_shift is not None and latest_shift.attendance_status in {"absent", "completed"}
    )

    active_nursing = (
        db.query(NursingTask)
        .filter(NursingTask.assigned_nurse_id == staff.id, NursingTask.status.in_(["pending", "in_progress"]))
        .count()
    )
    active_lab = (
        db.query(DiagnosticOrder)
        .filter(DiagnosticOrder.assigned_technician_id == staff.id, DiagnosticOrder.status.in_(["pending", "processing", "delayed"]))
        .count()
    )
    active_tasks_count = active_nursing + active_lab

    current_shift = None
    upcoming_shift = None
    recent_absent_today = False
    ended_shift_today = False

    for sh in shifts:
        s_start, s_end = shift_bounds(sh.shift_date, sh.start_time, sh.end_time)
        if sh.shift_date == today and sh.attendance_status == "absent":
            recent_absent_today = True
            continue
        if sh.attendance_status == "completed":
            if sh.shift_date == today:
                ended_shift_today = True
            continue
        if s_start <= now < s_end:
            current_shift = sh
            break
        if s_start > now and upcoming_shift is None:
            upcoming_shift = sh
        elif s_end <= now and sh.shift_date == today:
            ended_shift_today = True

    def _shift_dict(sh: Optional[StaffShift]) -> Optional[Dict[str, Any]]:
        if not sh:
            return None
        return {
            "id": sh.id,
            "shift_date": str(sh.shift_date),
            "shift_type": sh.shift_type,
            "start_time": sh.start_time,
            "end_time": sh.end_time,
            "attendance_status": sh.attendance_status,
        }

    if not staff.is_active or staff.availability_status == "on_leave":
        return {
            "effective_status": "on_leave",
            "effective_label": "On Leave",
            "reason": "Marked on leave",
            "conflicting_shift": True,
            "can_assign_task": False,
            "active_assignments": active_tasks_count,
            "current_shift": _shift_dict(current_shift),
            "next_shift": _shift_dict(upcoming_shift),
            "evaluated_at": now.isoformat(),
        }

    if recent_absent_today and not current_shift:
        return {
            "effective_status": "unavailable",
            "effective_label": "Unavailable",
            "reason": "Marked absent for today's shift",
            "conflicting_shift": True,
            "can_assign_task": False,
            "active_assignments": active_tasks_count,
            "current_shift": None,
            "next_shift": _shift_dict(upcoming_shift),
            "evaluated_at": now.isoformat(),
        }

    if staff.availability_status == "off_duty" or has_absent_latest:
        return {
            "effective_status": "unavailable",
            "effective_label": "Unavailable",
            "reason": "Marked absent / off duty",
            "conflicting_shift": True,
            "can_assign_task": False,
            "active_assignments": active_tasks_count,
            "current_shift": None,
            "next_shift": _shift_dict(upcoming_shift),
            "evaluated_at": now.isoformat(),
        }

    if current_shift:
        return {
            "effective_status": "on_shift",
            "effective_label": "Available",
            "reason": f"On active shift ({current_shift.start_time}–{current_shift.end_time})",
            "conflicting_shift": True,
            "can_assign_task": True,
            "active_assignments": active_tasks_count,
            "current_shift": _shift_dict(current_shift),
            "next_shift": _shift_dict(upcoming_shift),
            "evaluated_at": now.isoformat(),
        }

    if reference_dt is None and has_present_attendance:
        return {
            "effective_status": "available",
            "effective_label": "Available",
            "reason": "Present on duty",
            "conflicting_shift": False,
            "can_assign_task": True,
            "active_assignments": active_tasks_count,
            "current_shift": None,
            "next_shift": _shift_dict(upcoming_shift),
            "evaluated_at": now.isoformat(),
        }

    if upcoming_shift and upcoming_shift.shift_date == today:
        if active_tasks_count > 0:
            return {
                "effective_status": "unavailable",
                "effective_label": "Unavailable",
                "reason": f"{active_tasks_count} active assignment(s) before upcoming shift ({upcoming_shift.start_time}–{upcoming_shift.end_time})",
                "conflicting_shift": False,
                "can_assign_task": False,
                "active_assignments": active_tasks_count,
                "current_shift": None,
                "next_shift": _shift_dict(upcoming_shift),
                "evaluated_at": now.isoformat(),
            }
        return {
            "effective_status": "scheduled_upcoming",
            "effective_label": "Scheduled / Upcoming",
            "reason": f"Shift scheduled today {upcoming_shift.start_time}–{upcoming_shift.end_time}",
            "conflicting_shift": False,
            "can_assign_task": True,
            "active_assignments": active_tasks_count,
            "current_shift": None,
            "next_shift": _shift_dict(upcoming_shift),
            "evaluated_at": now.isoformat(),
        }

    if active_tasks_count > 0:
        return {
            "effective_status": "unavailable",
            "effective_label": "Unavailable",
            "reason": (
                f"Post-shift restriction: {active_tasks_count} active assignment(s) still open"
                if ended_shift_today
                else f"{active_tasks_count} active assignment(s) still open"
            ),
            "conflicting_shift": False,
            "can_assign_task": False,
            "active_assignments": active_tasks_count,
            "current_shift": None,
            "next_shift": _shift_dict(upcoming_shift),
            "evaluated_at": now.isoformat(),
        }

    return {
        "effective_status": "available",
        "effective_label": "Available",
        "reason": (
            "Shift completed and no active assignments remaining"
            if ended_shift_today
            else "Available with no active conflicts"
        ),
        "conflicting_shift": False,
        "can_assign_task": True,
        "active_assignments": 0,
        "current_shift": None,
        "next_shift": _shift_dict(upcoming_shift),
        "evaluated_at": now.isoformat(),
    }
