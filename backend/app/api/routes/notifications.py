from datetime import date, datetime, time, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.permissions import RoleName, get_current_user, get_user_role_name, require_roles
from app.core.security import decode_access_token
from app.database.connection import SessionLocal, get_db
from app.models import Notification, Patient
from app.models.auth import User
from app.services.notification_service import (
    NOTIFICATION_CATEGORIES,
    send_notifications_to_patients,
    serialize_notification,
    sync_due_appointment_reminders,
    ws_manager,
)
from app.utils.audit import log_audit

router = APIRouter(prefix="/notifications", tags=["Notifications"])
ws_router = APIRouter(tags=["Notifications WebSocket"])

ALLOWED_NOTIFICATION_SENDERS = (RoleName.ADMIN, RoleName.HOSPITAL_MANAGER)


class SendSingleNotificationRequest(BaseModel):
    patient_id: int
    title: str = Field(..., min_length=2, max_length=200)
    message: str = Field(..., min_length=3, max_length=4000)
    notification_type: str = Field("General Announcement", min_length=2, max_length=60)
    severity: str = Field("normal", pattern="^(normal|warning|critical)$")


class SendBulkNotificationRequest(BaseModel):
    patient_ids: List[int] = Field(default_factory=list)
    send_to_all: bool = False
    title: str = Field(..., min_length=2, max_length=200)
    message: str = Field(..., min_length=3, max_length=4000)
    notification_type: str = Field("General Announcement", min_length=2, max_length=60)
    severity: str = Field("normal", pattern="^(normal|warning|critical)$")


def _get_patient_for_user(db: Session, user: User) -> Optional[Patient]:
    return db.query(Patient).filter(Patient.user_id == user.id).first()


def _visible_query(db: Session, user: User):
    role = get_user_role_name(user)
    q = db.query(Notification).filter(Notification.is_archived.is_(False))
    if role == RoleName.PATIENT:
        patient = _get_patient_for_user(db, user)
        if patient:
            return q.filter(
                or_(
                    Notification.recipient_patient_id == patient.id,
                    Notification.user_id == user.id,
                )
            )
        return q.filter(Notification.user_id == user.id)
    if role != RoleName.ADMIN:
        return q.filter(
            or_(
                Notification.user_id == user.id,
                Notification.target_role == role,
            )
        )
    return q


def _ensure_notification_owner(db: Session, user: User, notif: Notification) -> None:
    role = get_user_role_name(user)
    if role == RoleName.ADMIN:
        return
    if role == RoleName.PATIENT:
        patient = _get_patient_for_user(db, user)
        owns = (notif.user_id == user.id) or (
            patient is not None and notif.recipient_patient_id == patient.id
        )
        if not owns or notif.is_archived:
            raise HTTPException(status_code=403, detail="You may only manage your own notifications.")
        return
    if notif.user_id == user.id or notif.target_role == role:
        return
    raise HTTPException(status_code=403, detail="Not authorized to modify this notification.")


@router.get("/categories")
def list_notification_categories(
    _user: User = Depends(get_current_user),
):
    return NOTIFICATION_CATEGORIES


@router.get("")
def list_notifications(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if get_user_role_name(user) == RoleName.PATIENT:
        patient = _get_patient_for_user(db, user)
        if patient:
            sync_due_appointment_reminders(db, patient_id=patient.id)
    rows = _visible_query(db, user).order_by(Notification.created_at.desc()).limit(100).all()
    return [serialize_notification(n) for n in rows]


@router.get("/my")
def list_my_patient_notifications(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Patient-focused notification feed strictly scoped to the authenticated account."""
    role = get_user_role_name(user)
    if role == RoleName.PATIENT:
        patient = _get_patient_for_user(db, user)
        if patient:
            sync_due_appointment_reminders(db, patient_id=patient.id)
        q = db.query(Notification).filter(Notification.is_archived.is_(False))
        if patient:
            q = q.filter(
                or_(
                    Notification.recipient_patient_id == patient.id,
                    Notification.user_id == user.id,
                )
            )
        else:
            q = q.filter(Notification.user_id == user.id)
    else:
        q = _visible_query(db, user)
    rows = q.order_by(Notification.created_at.desc()).limit(150).all()
    return [serialize_notification(n) for n in rows]


@router.get("/unread-count")
def get_unread_count(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if get_user_role_name(user) == RoleName.PATIENT:
        patient = _get_patient_for_user(db, user)
        if patient:
            sync_due_appointment_reminders(db, patient_id=patient.id)
    count = _visible_query(db, user).filter(Notification.is_read.is_(False)).count()
    return {"unread_count": count}


@router.get("/admin/patients")
def search_patients_for_notifications(
    search: Optional[str] = Query(None),
    _user: User = Depends(require_roles(*ALLOWED_NOTIFICATION_SENDERS)),
    db: Session = Depends(get_db),
):
    q = db.query(Patient).filter(Patient.is_archived.is_(False))
    if search and search.strip():
        like = f"%{search.strip()}%"
        q = q.filter(
            or_(
                Patient.patient_code.ilike(like),
                Patient.full_name.ilike(like),
                Patient.contact_number.ilike(like),
            )
        )
    rows = q.order_by(Patient.id.asc()).limit(100).all()
    return [
        {
            "id": p.id,
            "patient_code": p.patient_code,
            "full_name": p.full_name,
            "contact_number": p.contact_number,
            "email": p.email,
            "has_portal_account": bool(p.user_id),
        }
        for p in rows
    ]


@router.get("/admin")
def list_admin_sent_notifications(
    category: Optional[str] = Query(None),
    patient_id: Optional[int] = Query(None),
    search: Optional[str] = Query(None),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    include_archived: bool = Query(False),
    _user: User = Depends(require_roles(*ALLOWED_NOTIFICATION_SENDERS)),
    db: Session = Depends(get_db),
):
    q = db.query(Notification).filter(Notification.recipient_patient_id.isnot(None))
    if not include_archived:
        q = q.filter(Notification.is_archived.is_(False))
    if category and category != "all":
        q = q.filter(
            or_(
                Notification.notification_type == category,
                Notification.category == category,
            )
        )
    if patient_id:
        q = q.filter(Notification.recipient_patient_id == patient_id)
    if date_from:
        start_dt = datetime.combine(date_from, time.min).replace(tzinfo=timezone.utc)
        q = q.filter(Notification.created_at >= start_dt)
    if date_to:
        end_dt = datetime.combine(date_to, time.max).replace(tzinfo=timezone.utc)
        q = q.filter(Notification.created_at <= end_dt)
    if search and search.strip():
        like = f"%{search.strip()}%"
        matching_pids = [
            p.id
            for p in db.query(Patient)
            .filter(
                or_(
                    Patient.patient_code.ilike(like),
                    Patient.full_name.ilike(like),
                    Patient.contact_number.ilike(like),
                )
            )
            .all()
        ]
        q = q.filter(
            or_(
                Notification.title.ilike(like),
                Notification.message.ilike(like),
                Notification.recipient_patient_id.in_(matching_pids or [-1]),
            )
        )

    rows = q.order_by(Notification.created_at.desc()).limit(250).all()
    return [serialize_notification(n, include_recipient=True) for n in rows]


@router.post("/send")
def send_single_patient_notification(
    payload: SendSingleNotificationRequest,
    user: User = Depends(require_roles(*ALLOWED_NOTIFICATION_SENDERS)),
    db: Session = Depends(get_db),
):
    created = send_notifications_to_patients(
        db,
        sender=user,
        patient_ids=[payload.patient_id],
        send_to_all=False,
        notification_type=payload.notification_type,
        title=payload.title,
        message=payload.message,
        severity=payload.severity,
    )
    return {
        "message": "Notification sent to patient.",
        "count": len(created),
        "notification": serialize_notification(created[0], include_recipient=True),
    }


@router.post("/send-bulk")
def send_bulk_patient_notifications(
    payload: SendBulkNotificationRequest,
    user: User = Depends(require_roles(*ALLOWED_NOTIFICATION_SENDERS)),
    db: Session = Depends(get_db),
):
    created = send_notifications_to_patients(
        db,
        sender=user,
        patient_ids=payload.patient_ids,
        send_to_all=payload.send_to_all,
        notification_type=payload.notification_type,
        title=payload.title,
        message=payload.message,
        severity=payload.severity,
    )
    return {
        "message": f"Delivered internal notification to {len(created)} patient(s).",
        "count": len(created),
        "notifications": [serialize_notification(n, include_recipient=True) for n in created],
    }


def _set_read_state(db: Session, user: User, notif_id: int, is_read: bool) -> dict:
    notif = db.query(Notification).filter(Notification.id == notif_id).first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found.")
    _ensure_notification_owner(db, user, notif)
    notif.is_read = is_read
    notif.read_at = datetime.now(timezone.utc) if is_read else None
    db.commit()
    db.refresh(notif)
    return {
        "message": "Marked as read." if is_read else "Marked as unread.",
        "notification": serialize_notification(notif),
    }


@router.post("/{notif_id}/read")
@router.patch("/{notif_id}/read")
def mark_notification_read(
    notif_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _set_read_state(db, user, notif_id, True)


@router.patch("/{notif_id}/unread")
def mark_notification_unread(
    notif_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _set_read_state(db, user, notif_id, False)


@router.post("/read-all")
@router.patch("/mark-all-read")
def mark_all_read(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    rows = _visible_query(db, user).filter(Notification.is_read.is_(False)).all()
    for r in rows:
        r.is_read = True
        r.read_at = now
    db.commit()
    return {"message": f"Marked {len(rows)} notification(s) as read.", "count": len(rows)}


@router.patch("/{notif_id}/archive")
def archive_notification(
    notif_id: int,
    user: User = Depends(require_roles(*ALLOWED_NOTIFICATION_SENDERS)),
    db: Session = Depends(get_db),
):
    notif = db.query(Notification).filter(Notification.id == notif_id).first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found.")
    notif.is_archived = True
    log_audit(db, user, "NOTIFICATION_ARCHIVED", "Notification", str(notif.id), f"Archived '{notif.title}'")
    db.commit()
    return {"message": "Notification archived."}


@router.delete("/{notif_id}")
def delete_notification(
    notif_id: int,
    user: User = Depends(require_roles(*ALLOWED_NOTIFICATION_SENDERS)),
    db: Session = Depends(get_db),
):
    notif = db.query(Notification).filter(Notification.id == notif_id).first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found.")
    title = notif.title
    db.delete(notif)
    log_audit(db, user, "NOTIFICATION_DELETED", "Notification", str(notif_id), f"Deleted '{title}'")
    db.commit()
    return {"message": "Notification deleted."}


@ws_router.websocket("/ws/notifications")
async def notifications_websocket(websocket: WebSocket, token: Optional[str] = Query(None)):
    if not token:
        await websocket.close(code=1008)
        return
    try:
        payload = decode_access_token(token)
        username = payload.get("sub")
    except Exception:
        await websocket.close(code=1008)
        return

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == username, User.is_active.is_(True)).first()
        if not user:
            await websocket.close(code=1008)
            return
        user_id = user.id
    finally:
        db.close()

    await ws_manager.connect(user_id, websocket)
    try:
        await websocket.send_json({"event": "connected", "user_id": user_id})
        while True:
            # Keep connection open and handle lightweight heartbeat pings
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_json({"event": "pong"})
    except WebSocketDisconnect:
        ws_manager.disconnect(user_id, websocket)
    except Exception:
        ws_manager.disconnect(user_id, websocket)
