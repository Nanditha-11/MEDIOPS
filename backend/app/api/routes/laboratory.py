from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.permissions import (
    RoleName,
    ensure_patient_record_access,
    get_current_doctor_profile,
    get_doctor_allowed_patient_ids,
    get_user_role_name,
    require_roles,
)
from app.database.connection import get_db
from app.models import Department, DiagnosticOrder, DiagnosticResult, Doctor, DoctorAssignment, Equipment, Patient, PatientComplaint, Staff
from app.models.auth import User
from app.services.notification_service import create_patient_notification
from app.services.staff_availability import compute_staff_availability, is_lab_staff
from app.utils.audit import create_notification, log_audit

router = APIRouter(prefix="/laboratory", tags=["Laboratory Coordination"])

ALLOWED_REPORT_EXTENSIONS = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}
MAX_REPORT_BYTES = 10 * 1024 * 1024  # 10 MB


def _validate_lab_staff_member(db: Session, staff_id: int, category: Optional[str] = None) -> Staff:
    tech = db.query(Staff).filter(Staff.id == staff_id, Staff.is_active.is_(True)).first()
    if not tech:
        raise HTTPException(status_code=404, detail="Selected laboratory staff member not found.")
    if not is_lab_staff(tech, category=category):
        raise HTTPException(
            status_code=400,
            detail=f"{tech.full_name} ({tech.designation}) is not eligible Laboratory Staff for this diagnostic category.",
        )
    avail = compute_staff_availability(db, tech)
    if avail["effective_status"] == "on_leave" or tech.availability_status in {"on_leave", "off_duty"} or "absent" in avail["reason"].lower():
        raise HTTPException(
            status_code=400,
            detail=f"{tech.full_name} is currently {avail['effective_label']} ({avail['reason']}).",
        )
    return tech


def _detect_report_mime(filename: str, content: bytes) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_REPORT_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Only PDF, JPG, and PNG diagnostic report files are supported.")
    if ext == ".pdf" and not content.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="Uploaded PDF file signature is invalid.")
    if ext in {".jpg", ".jpeg"} and not content.startswith(b"\xff\xd8\xff"):
        raise HTTPException(status_code=400, detail="Uploaded JPG file signature is invalid.")
    if ext == ".png" and not content.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(status_code=400, detail="Uploaded PNG file signature is invalid.")
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="Uploaded report file cannot be empty.")
    if len(content) > MAX_REPORT_BYTES:
        raise HTTPException(status_code=400, detail="Uploaded report file exceeds the 10 MB limit.")
    return ALLOWED_REPORT_EXTENSIONS[ext]


class LabOrderCreate(BaseModel):
    patient_id: int
    visit_id: Optional[int] = None
    ordered_by_doctor_id: Optional[int] = None
    assigned_technician_id: Optional[int] = None
    test_name: str = Field(..., min_length=2)
    test_category: str = Field(..., min_length=2)
    priority: str = Field("normal", pattern="^(emergency|urgent|normal)$")
    notes: Optional[str] = None


class LabStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(pending|processing|completed|delayed)$")


class LabResultCreate(BaseModel):
    result_summary: str = Field(..., min_length=3)
    findings: Optional[str] = None
    report_reference: Optional[str] = None


class LabAssignRequest(BaseModel):
    technician_id: int
    equipment_id: Optional[int] = None
    scheduled_slot: Optional[datetime] = None


@router.get("/eligible-staff")
def list_eligible_lab_staff(
    category: Optional[str] = Query(None),
    _user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.LAB_STAFF, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    rows = db.query(Staff).filter(Staff.is_active.is_(True)).order_by(Staff.full_name.asc()).all()
    eligible = []
    for s in rows:
        if not is_lab_staff(s, category=category):
            continue
        avail = compute_staff_availability(db, s)
        eligible.append({
            "id": s.id,
            "staff_code": s.staff_code,
            "full_name": s.full_name,
            "designation": s.designation,
            "department_name": s.department.name if s.department else "",
            "effective_status": avail["effective_status"],
            "effective_label": avail["effective_label"],
            "can_assign_task": avail["can_assign_task"],
            "active_assignments": avail["active_assignments"],
        })
    return eligible


@router.get("")
def list_diagnostic_orders(
    status: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    user: User = Depends(
        require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.LAB_STAFF, RoleName.HOSPITAL_MANAGER)
    ),
    db: Session = Depends(get_db),
):
    q = db.query(DiagnosticOrder)
    allowed_ids = get_doctor_allowed_patient_ids(user, db)
    if allowed_ids is not None:
        q = q.filter(DiagnosticOrder.patient_id.in_(allowed_ids)) if allowed_ids else q.filter(DiagnosticOrder.id == -1)
    if status:
        q = q.filter(DiagnosticOrder.status == status)
    if category:
        q = q.filter(DiagnosticOrder.test_category == category)
    orders = q.order_by(DiagnosticOrder.created_at.desc()).all()

    is_doctor = get_user_role_name(user) == RoleName.DOCTOR
    my_doc = get_current_doctor_profile(user, db) if is_doctor else None

    out = []
    for o in orders:
        patient = db.query(Patient).filter(Patient.id == o.patient_id).first()
        doctor = db.query(Doctor).filter(Doctor.id == o.ordered_by_doctor_id).first() if o.ordered_by_doctor_id else None
        tech = db.query(Staff).filter(Staff.id == o.assigned_technician_id).first() if getattr(o, "assigned_technician_id", None) else None
        equip = db.query(Equipment).filter(Equipment.id == o.equipment_id).first() if getattr(o, "equipment_id", None) else None
        doctor_label = doctor.full_name if doctor else "Attending Physician"
        if is_doctor and doctor and (not my_doc or doctor.id != my_doc.id):
            doctor_label = "Attending Physician"
        latest_res = (
            db.query(DiagnosticResult)
            .filter(DiagnosticResult.order_id == o.id)
            .order_by(DiagnosticResult.recorded_at.desc())
            .first()
        )
        verifier = (
            db.query(User).filter(User.id == latest_res.verified_by_id).first()
            if latest_res and getattr(latest_res, "verified_by_id", None)
            else None
        )
        uploader = (
            db.query(User).filter(User.id == latest_res.uploaded_by_id).first()
            if latest_res and getattr(latest_res, "uploaded_by_id", None)
            else None
        )
        releaser = (
            db.query(User).filter(User.id == latest_res.released_by_id).first()
            if latest_res and getattr(latest_res, "released_by_id", None)
            else None
        )
        out.append({
            "id": o.id,
            "order_code": o.order_code,
            "patient_id": o.patient_id,
            "patient_code": patient.patient_code if patient else "",
            "patient_name": patient.full_name if patient else "",
            "visit_id": o.visit_id,
            "doctor_name": doctor_label,
            "assigned_technician_id": getattr(o, "assigned_technician_id", None),
            "assigned_technician_code": tech.staff_code if tech else None,
            "assigned_technician_name": f"{tech.full_name} ({tech.staff_code})" if tech else None,
            "equipment_id": getattr(o, "equipment_id", None),
            "equipment_name": equip.name if equip else None,
            "scheduled_slot": o.scheduled_slot.isoformat() if getattr(o, "scheduled_slot", None) else None,
            "test_name": o.test_name,
            "test_category": o.test_category,
            "priority": o.priority,
            "status": o.status,
            "notes": o.notes,
            "due_at": o.due_at.isoformat() if o.due_at else None,
            "created_at": o.created_at.isoformat() if o.created_at else None,
            "result": (
                {
                    "id": latest_res.id,
                    "result_summary": latest_res.result_summary,
                    "findings": latest_res.findings,
                    "report_reference": latest_res.report_reference,
                    "report_status": getattr(latest_res, "report_status", "released" if latest_res.verified_by_id else "report_uploaded"),
                    "report_file_name": getattr(latest_res, "report_file_name", None),
                    "uploaded_by_name": uploader.full_name if uploader else None,
                    "uploaded_at": latest_res.uploaded_at.isoformat() if getattr(latest_res, "uploaded_at", None) else None,
                    "recorded_at": latest_res.recorded_at.isoformat() if latest_res.recorded_at else None,
                    "verified_by_name": verifier.full_name if verifier else None,
                    "verified_at": latest_res.verified_at.isoformat() if getattr(latest_res, "verified_at", None) else None,
                    "released_by_name": releaser.full_name if releaser else None,
                    "released_at": latest_res.released_at.isoformat() if getattr(latest_res, "released_at", None) else None,
                }
                if latest_res
                else None
            ),
        })
    return out


@router.post("")
def create_diagnostic_order(
    payload: LabOrderCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.LAB_STAFF)),
    db: Session = Depends(get_db),
):
    ensure_patient_record_access(user, payload.patient_id, db)
    ordered_by_id = payload.ordered_by_doctor_id
    if get_user_role_name(user) == RoleName.DOCTOR:
        my_doc = get_current_doctor_profile(user, db)
        if not my_doc:
            raise HTTPException(status_code=403, detail="Doctor profile not found.")
        if ordered_by_id and ordered_by_id != my_doc.id:
            raise HTTPException(status_code=403, detail="Doctors may not place lab orders on behalf of another doctor.")
        ordered_by_id = my_doc.id

    patient = db.query(Patient).filter(Patient.id == payload.patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")

    assigned_tech = (
        _validate_lab_staff_member(db, payload.assigned_technician_id, category=payload.test_category)
        if payload.assigned_technician_id
        else None
    )

    count = db.query(DiagnosticOrder).count() + 1
    code = f"LAB-{datetime.now(timezone.utc).year}-{count:03d}"
    while db.query(DiagnosticOrder).filter(DiagnosticOrder.order_code == code).first():
        count += 1
        code = f"LAB-{datetime.now(timezone.utc).year}-{count:03d}"
    tat_hours = 1 if payload.priority == "emergency" else (2 if payload.priority == "urgent" else 6)
    order = DiagnosticOrder(
        order_code=code,
        patient_id=patient.id,
        visit_id=payload.visit_id,
        ordered_by_doctor_id=ordered_by_id,
        assigned_technician_id=assigned_tech.id if assigned_tech else None,
        test_name=payload.test_name,
        test_category=payload.test_category,
        priority=payload.priority,
        status="pending",
        notes=payload.notes,
        due_at=datetime.now(timezone.utc) + timedelta(hours=tat_hours),
    )
    db.add(order)
    create_notification(
        db,
        category="laboratory",
        severity="warning" if payload.priority != "normal" else "normal",
        title=f"New Lab Request: {code}",
        message=(
            f"{payload.test_name} ({payload.priority}) for {patient.full_name}"
            + (f" — assigned to {assigned_tech.full_name} ({assigned_tech.staff_code})." if assigned_tech else ".")
        ),
        user_id=assigned_tech.user_id if assigned_tech else None,
        target_role=None if (assigned_tech and assigned_tech.user_id) else RoleName.LAB_STAFF,
    )
    log_audit(
        db,
        user,
        "LAB_ORDER_CREATED",
        "DiagnosticOrder",
        code,
        f"Ordered {payload.test_name}" + (f" -> Tech={assigned_tech.staff_code}" if assigned_tech else ""),
    )
    db.commit()
    return {
        "id": order.id,
        "order_code": order.order_code,
        "assigned_technician_name": f"{assigned_tech.full_name} ({assigned_tech.staff_code})" if assigned_tech else None,
        "message": "Diagnostic request created.",
    }


def create_complaint_and_alerts_for_lab_delay(
    db: Session,
    order: DiagnosticOrder,
    actor_user_id: Optional[int] = None,
) -> Optional[PatientComplaint]:
    """Notify clinical/admin teams + patient and log an open PatientComplaint for a flagged lab report."""
    patient = db.query(Patient).filter(Patient.id == order.patient_id).first()
    ordering_doc = (
        db.query(Doctor).filter(Doctor.id == order.ordered_by_doctor_id).first()
        if order.ordered_by_doctor_id
        else None
    )
    lab_dept = (
        db.query(Department)
        .filter((Department.code == "LAB") | (Department.name.ilike("%Pathology%")) | (Department.name.ilike("%Lab%")))
        .first()
    )

    msg = f"{order.test_name} ({order.order_code}) has been flagged as delayed by Laboratory Staff."
    create_notification(
        db,
        category="laboratory",
        severity="warning",
        title=f"Diagnostic Delay Alert: {order.order_code}",
        message=msg,
        user_id=ordering_doc.user_id if ordering_doc else None,
        target_role=None if (ordering_doc and ordering_doc.user_id) else RoleName.DOCTOR,
    )
    for role_target in (RoleName.ADMIN, RoleName.HOSPITAL_MANAGER):
        create_notification(
            db,
            category="laboratory",
            severity="warning",
            title=f"Flagged Report / Delay Alert: {order.order_code}",
            message=f"{order.test_name} for {patient.full_name if patient else 'Patient'} flagged delayed. Logged in Patient Complaints for resolution.",
            target_role=role_target,
        )
    if patient:
        create_patient_notification(
            db,
            patient_id=patient.id,
            notification_type="Diagnostic Report",
            title=f"Diagnostic Report Delayed: {order.order_code}",
            message=f"Your test {order.test_name} ({order.order_code}) has been flagged as delayed and escalated for priority follow-up.",
            created_by=actor_user_id,
            source_module="laboratory_delay",
            reference_id=f"{order.order_code}-delayed",
        )

    existing_cmp = (
        db.query(PatientComplaint)
        .filter(
            PatientComplaint.patient_id == order.patient_id,
            PatientComplaint.subject.contains(order.order_code),
            PatientComplaint.status != "resolved",
        )
        .first()
    )
    if existing_cmp:
        return existing_cmp

    cnt = db.query(PatientComplaint).count() + 1
    yr = datetime.now(timezone.utc).year
    cmp_code = f"CMP-{yr}-{cnt:03d}"
    while db.query(PatientComplaint).filter(PatientComplaint.complaint_code == cmp_code).first():
        cnt += 1
        cmp_code = f"CMP-{yr}-{cnt:03d}"
    sla_hours = 4 if order.priority == "emergency" else 12
    complaint = PatientComplaint(
        complaint_code=cmp_code,
        patient_id=order.patient_id,
        department_id=lab_dept.id if lab_dept else None,
        subject=f"Flagged Diagnostic Delay: {order.test_name} ({order.order_code})",
        description=(
            f"Lab report/order {order.order_code} ({order.test_name} • {order.test_category}, priority: {order.priority}) "
            f"was flagged as delayed and requires administrative review and resolution."
        ),
        severity="critical" if order.priority == "emergency" else "urgent",
        status="open",
        sla_due_at=datetime.now(timezone.utc) + timedelta(hours=sla_hours),
        escalated=False,
    )
    db.add(complaint)
    db.flush()
    return complaint


@router.patch("/{order_id}/status")
def update_lab_status(
    order_id: int,
    payload: LabStatusUpdate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.LAB_STAFF)),
    db: Session = Depends(get_db),
):
    order = db.query(DiagnosticOrder).filter(DiagnosticOrder.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Diagnostic order not found.")
    order.status = payload.status
    complaint_code = None
    if payload.status == "delayed":
        cmp_obj = create_complaint_and_alerts_for_lab_delay(db, order, actor_user_id=user.id)
        complaint_code = cmp_obj.complaint_code if cmp_obj else None
    log_audit(db, user, "LAB_STATUS_UPDATED", "DiagnosticOrder", order.order_code, f"Status={payload.status}")
    db.commit()
    return {
        "message": (
            f"Order flagged delayed and logged in Patient Complaints ({complaint_code})."
            if payload.status == "delayed" and complaint_code
            else f"Order status updated to {payload.status}."
        ),
        "complaint_code": complaint_code,
    }


@router.post("/{order_id}/results")
def record_lab_result(
    order_id: int,
    payload: LabResultCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.LAB_STAFF)),
    db: Session = Depends(get_db),
):
    order = db.query(DiagnosticOrder).filter(DiagnosticOrder.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Diagnostic order not found.")

    res = DiagnosticResult(
        order_id=order.id,
        result_summary=payload.result_summary,
        findings=payload.findings,
        report_reference=payload.report_reference or f"REP-{order.order_code}",
        recorded_by_id=user.id,
    )
    order.status = "completed"
    db.add(res)
    open_delay_cmps = (
        db.query(PatientComplaint)
        .filter(
            PatientComplaint.patient_id == order.patient_id,
            PatientComplaint.subject.contains(order.order_code),
            PatientComplaint.status != "resolved",
        )
        .all()
    )
    for cmp_item in open_delay_cmps:
        cmp_item.status = "resolved"
        cmp_item.resolution_notes = f"Resolved automatically upon recording report {res.report_reference}."
    ordering_doc = db.query(Doctor).filter(Doctor.id == order.ordered_by_doctor_id).first() if order.ordered_by_doctor_id else None
    create_notification(
        db,
        category="laboratory",
        severity="normal",
        title=f"Lab Report Ready: {order.order_code}",
        message=f"Results recorded for {order.test_name}.",
        user_id=ordering_doc.user_id if ordering_doc else None,
        target_role=None if (ordering_doc and ordering_doc.user_id) else RoleName.DOCTOR,
    )
    create_patient_notification(
        db,
        patient_id=order.patient_id,
        notification_type="Diagnostic Report",
        title=f"Diagnostic Report Available: {order.order_code}",
        message=f"Your diagnostic report for {order.test_name} ({order.order_code}) is ready to view in Lab Tests & Reports.",
        created_by=user.id,
        source_module="laboratory",
        reference_id=order.order_code,
    )
    log_audit(db, user, "LAB_RESULT_RECORDED", "DiagnosticOrder", order.order_code, "Completed diagnostic report")
    db.commit()
    return {"id": res.id, "message": "Diagnostic result recorded and order marked completed."}


@router.post("/{order_id}/assign")
def assign_technician_and_equipment(
    order_id: int,
    payload: LabAssignRequest,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.LAB_STAFF, RoleName.HOSPITAL_MANAGER, RoleName.DOCTOR)),
    db: Session = Depends(get_db),
):
    order = db.query(DiagnosticOrder).filter(DiagnosticOrder.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Diagnostic order not found.")
    ensure_patient_record_access(user, order.patient_id, db)
    tech = _validate_lab_staff_member(db, payload.technician_id, category=order.test_category)

    slot = payload.scheduled_slot or datetime.now(timezone.utc)
    if slot.tzinfo is None:
        slot = slot.replace(tzinfo=timezone.utc)

    if payload.equipment_id:
        eq = db.query(Equipment).filter(Equipment.id == payload.equipment_id).first()
        if not eq:
            raise HTTPException(status_code=404, detail="Equipment not found.")
        if eq.status != "operational":
            raise HTTPException(status_code=400, detail=f"Equipment {eq.name} is currently {eq.status}.")
        existing_slots = (
            db.query(DiagnosticOrder)
            .filter(
                DiagnosticOrder.id != order.id,
                DiagnosticOrder.equipment_id == eq.id,
                DiagnosticOrder.status.in_(["pending", "processing"]),
                DiagnosticOrder.scheduled_slot.isnot(None),
            )
            .all()
        )
        for ex in existing_slots:
            ex_slot = ex.scheduled_slot if ex.scheduled_slot.tzinfo else ex.scheduled_slot.replace(tzinfo=timezone.utc)
            if abs((ex_slot - slot).total_seconds()) < 1800:
                raise HTTPException(status_code=409, detail=f"Equipment conflict on {eq.name} with {ex.order_code} at {ex_slot.isoformat()}.")
        order.equipment_id = eq.id

    order.assigned_technician_id = tech.id
    order.scheduled_slot = slot
    if order.status == "pending":
        order.status = "processing"
    create_notification(
        db,
        category="laboratory",
        severity="warning" if order.priority != "normal" else "normal",
        title=f"Diagnostic Request Assigned: {order.order_code}",
        message=f"You have been assigned to {order.test_name} ({order.order_code}).",
        user_id=tech.user_id,
        target_role=None if tech.user_id else RoleName.LAB_STAFF,
    )
    log_audit(db, user, "LAB_RESOURCES_ASSIGNED", "DiagnosticOrder", order.order_code, f"Technician={tech.full_name} ({tech.staff_code}), Equipment={order.equipment_id}")
    db.commit()
    return {"message": f"Assigned {tech.full_name} ({tech.staff_code}) to {order.order_code}."}


@router.post("/{order_id}/upload-report")
async def upload_diagnostic_report(
    order_id: int,
    file: UploadFile = File(...),
    result_summary: Optional[str] = Form(None),
    findings: Optional[str] = Form(None),
    report_reference: Optional[str] = Form(None),
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.LAB_STAFF)),
    db: Session = Depends(get_db),
):
    order = db.query(DiagnosticOrder).filter(DiagnosticOrder.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Diagnostic order not found.")

    content = await file.read()
    mime_type = _detect_report_mime(file.filename or "", content)
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(file.filename or "report.pdf").name)

    reports_dir = get_settings().resolved_upload_dir / "lab_reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    ts_token = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    stored_path = reports_dir / f"order_{order.id}_pat_{order.patient_id}_{ts_token}_{safe_name}"
    stored_path.write_bytes(content)

    now = datetime.now(timezone.utc)
    existing = (
        db.query(DiagnosticResult)
        .filter(DiagnosticResult.order_id == order.id)
        .order_by(DiagnosticResult.recorded_at.desc())
        .first()
    )
    summary_text = (result_summary or "").strip() or f"Diagnostic report file uploaded: {safe_name}"
    ref_text = (report_reference or "").strip() or f"REP-{order.order_code}"

    if existing:
        existing.result_summary = summary_text
        if findings is not None:
            existing.findings = findings.strip() or existing.findings
        existing.report_reference = ref_text
        existing.report_status = "report_uploaded"
        existing.report_file_name = safe_name
        existing.report_file_path = str(stored_path)
        existing.report_mime_type = mime_type
        existing.uploaded_by_id = user.id
        existing.uploaded_at = now
        existing.recorded_by_id = user.id
        existing.recorded_at = now
        existing.verified_by_id = None
        existing.verified_at = None
        existing.released_by_id = None
        existing.released_at = None
        res = existing
    else:
        res = DiagnosticResult(
            order_id=order.id,
            result_summary=summary_text,
            findings=(findings or "").strip() or None,
            report_reference=ref_text,
            report_status="report_uploaded",
            report_file_name=safe_name,
            report_file_path=str(stored_path),
            report_mime_type=mime_type,
            uploaded_by_id=user.id,
            uploaded_at=now,
            recorded_by_id=user.id,
            recorded_at=now,
        )
        db.add(res)

    order.status = "processing"
    db.flush()

    # Notify ONLY the Doctor on report upload (Patient is notified ONLY when released by Doctor!)
    ordering_doc = db.query(Doctor).filter(Doctor.id == order.ordered_by_doctor_id).first() if order.ordered_by_doctor_id else None
    doc_user_id = ordering_doc.user_id if ordering_doc else None
    if not doc_user_id:
        active_assign = (
            db.query(DoctorAssignment)
            .filter(DoctorAssignment.patient_id == order.patient_id, DoctorAssignment.status == "active")
            .first()
        )
        if active_assign and active_assign.doctor:
            doc_user_id = active_assign.doctor.user_id

    create_notification(
        db,
        category="laboratory",
        severity="normal",
        title=f"Diagnostic Report Uploaded: {order.order_code}",
        message=f"Lab technician {user.full_name} uploaded report '{safe_name}' for {order.test_name}. Pending doctor verification & release.",
        user_id=doc_user_id,
        target_role=None if doc_user_id else RoleName.DOCTOR,
    )
    log_audit(
        db,
        user,
        "LAB_REPORT_UPLOADED",
        "DiagnosticResult",
        str(res.id),
        f"Uploaded {safe_name} ({mime_type}) for {order.order_code}",
    )
    db.commit()
    return {
        "id": res.id,
        "order_id": order.id,
        "order_code": order.order_code,
        "report_status": res.report_status,
        "report_file_name": res.report_file_name,
        "uploaded_at": res.uploaded_at.isoformat() if res.uploaded_at else None,
        "message": f"Report '{safe_name}' uploaded and awaiting doctor verification/release.",
    }


@router.post("/results/{result_id}/review")
def mark_report_under_review(
    result_id: int,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.LAB_STAFF)),
    db: Session = Depends(get_db),
):
    res = db.query(DiagnosticResult).filter(DiagnosticResult.id == result_id).first()
    if not res:
        raise HTTPException(status_code=404, detail="Diagnostic result not found.")
    order = db.query(DiagnosticOrder).filter(DiagnosticOrder.id == res.order_id).first()
    if order:
        ensure_patient_record_access(user, order.patient_id, db)
    res.report_status = "under_doctor_review"
    log_audit(db, user, "LAB_REPORT_REVIEW_STARTED", "DiagnosticResult", str(res.id), "Moved to Under Doctor Review")
    db.commit()
    return {"message": "Report marked Under Doctor Review.", "report_status": res.report_status}


@router.post("/results/{result_id}/verify")
def verify_lab_result(
    result_id: int,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR)),
    db: Session = Depends(get_db),
):
    res = db.query(DiagnosticResult).filter(DiagnosticResult.id == result_id).first()
    if not res:
        raise HTTPException(status_code=404, detail="Diagnostic result not found.")
    order = db.query(DiagnosticOrder).filter(DiagnosticOrder.id == res.order_id).first()
    if order:
        ensure_patient_record_access(user, order.patient_id, db)
    now = datetime.now(timezone.utc)
    res.verified_by_id = user.id
    res.verified_at = now
    if getattr(res, "report_status", None) != "released":
        res.report_status = "verified"
    log_audit(db, user, "LAB_RESULT_VERIFIED", "DiagnosticResult", str(res.id), f"Verified by {user.full_name}")
    db.commit()
    return {"message": "Diagnostic report verified.", "report_status": res.report_status}


@router.post("/results/{result_id}/release")
def release_lab_report_to_patient(
    result_id: int,
    user: User = Depends(require_roles(RoleName.DOCTOR)),
    db: Session = Depends(get_db),
):
    res = db.query(DiagnosticResult).filter(DiagnosticResult.id == result_id).first()
    if not res:
        raise HTTPException(status_code=404, detail="Diagnostic result not found.")
    order = db.query(DiagnosticOrder).filter(DiagnosticOrder.id == res.order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Diagnostic order not found.")
    ensure_patient_record_access(user, order.patient_id, db)

    now = datetime.now(timezone.utc)
    if not res.verified_by_id:
        res.verified_by_id = user.id
        res.verified_at = now
    res.report_status = "released"
    res.released_by_id = user.id
    res.released_at = now
    order.status = "completed"

    open_delay_cmps = (
        db.query(PatientComplaint)
        .filter(
            PatientComplaint.patient_id == order.patient_id,
            PatientComplaint.subject.contains(order.order_code),
            PatientComplaint.status != "resolved",
        )
        .all()
    )
    for cmp_item in open_delay_cmps:
        cmp_item.status = "resolved"
        cmp_item.resolution_notes = f"Resolved automatically upon doctor release of report {res.report_reference}."

    create_patient_notification(
        db,
        patient_id=order.patient_id,
        notification_type="Diagnostic Report",
        title=f"Diagnostic Report Released: {order.order_code}",
        message=f"Your verified diagnostic report for {order.test_name} ({order.order_code}) has been released by {user.full_name}.",
        created_by=user.id,
        source_module="laboratory_release",
        reference_id=f"{order.order_code}-released",
    )
    log_audit(db, user, "LAB_REPORT_RELEASED", "DiagnosticResult", str(res.id), f"Released to patient for {order.order_code}")
    db.commit()
    return {"message": "Diagnostic report verified & released to patient.", "report_status": res.report_status}


@router.get("/results/{result_id}/report-file")
def download_diagnostic_report_file(
    result_id: int,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.LAB_STAFF, RoleName.PATIENT)),
    db: Session = Depends(get_db),
):
    res = db.query(DiagnosticResult).filter(DiagnosticResult.id == result_id).first()
    if not res or not res.report_file_path:
        raise HTTPException(status_code=404, detail="Diagnostic report file not found.")
    order = db.query(DiagnosticOrder).filter(DiagnosticOrder.id == res.order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Diagnostic order not found.")

    role = get_user_role_name(user)
    if role == RoleName.PATIENT:
        own = db.query(Patient).filter(Patient.user_id == user.id).first()
        if not own or own.id != order.patient_id:
            raise HTTPException(status_code=403, detail="Unauthorized access to another patient's report.")
        if getattr(res, "report_status", "pending") != "released":
            raise HTTPException(status_code=403, detail="This diagnostic report has not been released by your doctor yet.")
    elif role == RoleName.DOCTOR:
        ensure_patient_record_access(user, order.patient_id, db)

    fpath = Path(res.report_file_path)
    if not fpath.exists():
        raise HTTPException(status_code=404, detail="Stored diagnostic report file is missing.")
    log_audit(db, user, "LAB_REPORT_DOWNLOADED", "DiagnosticResult", str(res.id), res.report_file_name or order.order_code)
    db.commit()
    return FileResponse(
        path=str(fpath),
        filename=res.report_file_name or f"{order.order_code}.pdf",
        media_type=res.report_mime_type or "application/octet-stream",
    )
