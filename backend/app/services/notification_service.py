import asyncio
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional, Set
from fastapi import HTTPException, WebSocket
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.permissions import RoleName
from app.models import Appointment, FollowUpAppointment, Patient
from app.models.ai_governance import Notification
from app.models.auth import User
from app.utils.audit import log_audit

logger = logging.getLogger("mediops.notifications")

NOTIFICATION_CATEGORIES = [
    "General Announcement",
    "Appointment",
    "Diagnostic Report",
    "Admission",
    "Bed Allocation",
    "Pharmacy",
    "Billing",
    "Discharge",
    "Follow-up",
    "Hospital Emergency",
]

CATEGORY_TO_SLUG = {
    "General Announcement": "general_announcement",
    "Appointment": "appointment",
    "Diagnostic Report": "diagnostic_report",
    "Admission": "admission",
    "Bed Allocation": "bed_allocation",
    "Pharmacy": "pharmacy",
    "Billing": "billing",
    "Discharge": "discharge",
    "Follow-up": "follow_up",
    "Hospital Emergency": "hospital_emergency",
}

SLUG_TO_CATEGORY = {v: k for k, v in CATEGORY_TO_SLUG.items()}


def normalize_notification_type(value: str) -> tuple[str, str]:
    """Return (display_notification_type, slug_category) for a category name or slug."""
    raw = (value or "").strip()
    if raw in CATEGORY_TO_SLUG:
        return raw, CATEGORY_TO_SLUG[raw]
    lowered = raw.lower().replace("-", "_").replace(" ", "_")
    if lowered in SLUG_TO_CATEGORY:
        return SLUG_TO_CATEGORY[lowered], lowered
    # Fallback mapping for legacy staff categories
    legacy_map = {
        "laboratory": ("Diagnostic Report", "diagnostic_report"),
        "bed": ("Bed Allocation", "bed_allocation"),
        "followup": ("Follow-up", "follow_up"),
    }
    if lowered in legacy_map:
        return legacy_map[lowered]
    raise HTTPException(
        status_code=422,
        detail=f"Invalid notification category '{value}'. Allowed: {', '.join(NOTIFICATION_CATEGORIES)}.",
    )


class NotificationConnectionManager:
    """Tracks live WebSocket clients by user_id and pushes notifications in real time."""

    def __init__(self) -> None:
        self._connections: Dict[int, Set[WebSocket]] = {}
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def capture_loop(self) -> None:
        try:
            self._loop = asyncio.get_running_loop()
        except RuntimeError:
            pass

    async def connect(self, user_id: int, websocket: WebSocket) -> None:
        self.capture_loop()
        await websocket.accept()
        self._connections.setdefault(user_id, set()).add(websocket)

    def disconnect(self, user_id: int, websocket: WebSocket) -> None:
        sockets = self._connections.get(user_id)
        if not sockets:
            return
        sockets.discard(websocket)
        if not sockets:
            self._connections.pop(user_id, None)

    async def _send_to_user(self, user_id: int, payload: dict) -> None:
        sockets = list(self._connections.get(user_id, ()))
        for ws in sockets:
            try:
                await ws.send_json(payload)
            except Exception:
                self.disconnect(user_id, ws)

    def push_to_user_sync(self, user_id: Optional[int], payload: dict) -> None:
        if not user_id or not self._connections.get(user_id):
            return
        if not self._loop or self._loop.is_closed():
            return
        try:
            asyncio.run_coroutine_threadsafe(self._send_to_user(user_id, payload), self._loop)
        except Exception as exc:
            logger.debug("WebSocket push skipped for user_id=%s: %s", user_id, exc)


ws_manager = NotificationConnectionManager()


def serialize_notification(n: Notification, include_recipient: bool = False) -> dict:
    data = {
        "id": n.id,
        "user_id": n.user_id,
        "recipient_patient_id": n.recipient_patient_id,
        "target_role": n.target_role,
        "category": n.category,
        "notification_type": n.notification_type or SLUG_TO_CATEGORY.get(n.category, n.category.replace("_", " ").title()),
        "severity": n.severity,
        "title": n.title,
        "message": n.message,
        "is_read": n.is_read,
        "is_archived": n.is_archived,
        "created_at": n.created_at.isoformat() if n.created_at else None,
        "read_at": n.read_at.isoformat() if n.read_at else None,
        "created_by": n.created_by,
        "source_module": n.source_module,
        "reference_id": n.reference_id,
    }
    if include_recipient:
        p = n.recipient_patient
        s = n.sender
        data["patient_code"] = p.patient_code if p else None
        data["patient_name"] = p.full_name if p else None
        data["patient_phone"] = p.contact_number if p else None
        data["sender_name"] = s.full_name if s else "System Automation"
        data["delivery_status"] = "read" if n.is_read else "delivered"
    return data


def _push_live_notification(notif: Notification) -> None:
    if notif.user_id:
        ws_manager.push_to_user_sync(
            notif.user_id,
            {"event": "new_notification", "notification": serialize_notification(notif)},
        )


def _queue_ws_push(db: Session, notif: Notification) -> None:
    if notif.user_id:
        db.info.setdefault("_pending_ws_notifs", []).append(notif)


@event.listens_for(Session, "after_commit")
def _dispatch_ws_after_commit(session: Session) -> None:
    pending = session.info.pop("_pending_ws_notifs", None) or []
    for notif in pending:
        try:
            _push_live_notification(notif)
        except Exception as exc:
            logger.debug("Post-commit WS push failed: %s", exc)


@event.listens_for(Session, "after_rollback")
def _clear_ws_on_rollback(session: Session) -> None:
    session.info.pop("_pending_ws_notifs", None)


def create_patient_notification(
    db: Session,
    *,
    patient_id: int,
    notification_type: str,
    title: str,
    message: str,
    severity: str = "normal",
    created_by: Optional[int] = None,
    source_module: Optional[str] = None,
    reference_id: Optional[str] = None,
    deduplicate: bool = True,
    commit_and_push: bool = False,
) -> Optional[Notification]:
    """Create a patient-scoped internal notification with optional deduplication."""
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        return None

    display_type, slug = normalize_notification_type(notification_type)
    clean_title = title.strip()[:200]
    clean_message = message.strip()

    if deduplicate and source_module and reference_id:
        existing = (
            db.query(Notification)
            .filter(
                Notification.recipient_patient_id == patient.id,
                Notification.source_module == source_module,
                Notification.reference_id == str(reference_id),
                Notification.title == clean_title,
                Notification.is_archived.is_(False),
            )
            .first()
        )
        if existing:
            return existing

    notif = Notification(
        user_id=patient.user_id,
        recipient_patient_id=patient.id,
        target_role=RoleName.PATIENT,
        category=slug,
        notification_type=display_type,
        severity=severity,
        title=clean_title,
        message=clean_message,
        created_by=created_by,
        source_module=source_module,
        reference_id=str(reference_id) if reference_id is not None else None,
        is_read=False,
        is_archived=False,
    )
    db.add(notif)
    db.flush()
    _queue_ws_push(db, notif)
    if commit_and_push:
        db.commit()
        db.refresh(notif)
    return notif


def send_notifications_to_patients(
    db: Session,
    *,
    sender: User,
    patient_ids: Optional[List[int]] = None,
    send_to_all: bool = False,
    notification_type: str,
    title: str,
    message: str,
    severity: str = "normal",
) -> List[Notification]:
    """Send internal notifications from authorized hospital administration to selected or all patients."""
    display_type, slug = normalize_notification_type(notification_type)

    if send_to_all:
        patients = (
            db.query(Patient)
            .filter(Patient.is_archived.is_(False))
            .order_by(Patient.id.asc())
            .all()
        )
        if not patients:
            raise HTTPException(status_code=404, detail="No active patient accounts found.")
    else:
        unique_ids = list(dict.fromkeys(patient_ids or []))
        if not unique_ids:
            raise HTTPException(status_code=400, detail="Select at least one patient recipient.")
        patients = db.query(Patient).filter(Patient.id.in_(unique_ids)).all()
        found_ids = {p.id for p in patients}
        missing = [pid for pid in unique_ids if pid not in found_ids]
        if missing:
            raise HTTPException(status_code=404, detail=f"Patient recipient(s) not found: {missing}")

    created: List[Notification] = []
    batch_ref = f"ADM-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}"
    source = "admin_announcement" if send_to_all else "admin_portal"
    for p in patients:
        notif = Notification(
            user_id=p.user_id,
            recipient_patient_id=p.id,
            target_role=RoleName.PATIENT,
            category=slug,
            notification_type=display_type,
            severity=severity,
            title=title.strip()[:200],
            message=message.strip(),
            created_by=sender.id,
            source_module=source,
            reference_id=batch_ref,
            is_read=False,
            is_archived=False,
        )
        db.add(notif)
        created.append(notif)

    log_audit(
        db,
        sender,
        "PATIENT_NOTIFICATION_SENT",
        "Notification",
        batch_ref,
        f"Sent '{display_type}' notification '{title.strip()}' to {len(created)} patient(s) (all={send_to_all})",
    )
    db.commit()
    for n in created:
        db.refresh(n)
        _push_live_notification(n)

    logger.info(
        "Admin notification batch %s sent by %s (%s) to %d patient(s).",
        batch_ref,
        sender.username,
        display_type,
        len(created),
    )
    return created


def sync_due_appointment_reminders(db: Session, patient_id: Optional[int] = None) -> int:
    """Create deduplicated reminders for appointments due within 24h and follow-ups due within 48h."""
    now = datetime.now(timezone.utc)
    horizon_appt = now + timedelta(hours=24)
    today = date.today()
    horizon_fu = today + timedelta(days=2)

    created_count = 0

    q_appt = db.query(Appointment).filter(Appointment.status == "scheduled")
    if patient_id is not None:
        q_appt = q_appt.filter(Appointment.patient_id == patient_id)
    for appt in q_appt.all():
        sched = appt.scheduled_at
        if not sched:
            continue
        if sched.tzinfo is None:
            sched = sched.replace(tzinfo=timezone.utc)
        if now - timedelta(hours=1) <= sched <= horizon_appt:
            doc_name = appt.doctor.full_name if appt.doctor else "your assigned doctor"
            before = db.query(Notification).filter(
                Notification.recipient_patient_id == appt.patient_id,
                Notification.source_module == "appointment_reminder",
                Notification.reference_id == appt.appointment_code,
                Notification.is_archived.is_(False),
            ).first()
            if not before:
                create_patient_notification(
                    db,
                    patient_id=appt.patient_id,
                    notification_type="Appointment",
                    title=f"Appointment Reminder: {appt.appointment_code}",
                    message=f"Reminder: You have an upcoming appointment with {doc_name} at {sched.strftime('%d %b %Y, %I:%M %p')} UTC.",
                    severity="normal",
                    source_module="appointment_reminder",
                    reference_id=appt.appointment_code,
                    deduplicate=True,
                )
                created_count += 1

    q_fu = db.query(FollowUpAppointment).filter(FollowUpAppointment.status == "scheduled")
    if patient_id is not None:
        q_fu = q_fu.filter(FollowUpAppointment.patient_id == patient_id)
    for fu in q_fu.all():
        if fu.follow_up_date and today <= fu.follow_up_date <= horizon_fu:
            ref = f"FU-REM-{fu.id}"
            before = db.query(Notification).filter(
                Notification.recipient_patient_id == fu.patient_id,
                Notification.source_module == "followup_reminder",
                Notification.reference_id == ref,
                Notification.is_archived.is_(False),
            ).first()
            if not before:
                create_patient_notification(
                    db,
                    patient_id=fu.patient_id,
                    notification_type="Follow-up",
                    title="Follow-up Visit Reminder",
                    message=f"Your scheduled hospital follow-up is due on {fu.follow_up_date}. {fu.notes or ''}".strip(),
                    severity="normal",
                    source_module="followup_reminder",
                    reference_id=ref,
                    deduplicate=True,
                )
                created_count += 1

    if created_count > 0:
        db.commit()
    return created_count
