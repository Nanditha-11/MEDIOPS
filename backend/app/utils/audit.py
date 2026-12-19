from typing import Optional
from sqlalchemy.orm import Session
from app.models.ai_governance import AuditLog, Notification
from app.models.auth import User


def log_audit(
    db: Session,
    user: Optional[User],
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    details: Optional[str] = None,
) -> AuditLog:
    entry = AuditLog(
        user_id=user.id if user else None,
        username=user.username if user else "system",
        user_role=user.role.name if (user and user.role) else "System",
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        details=details,
    )
    db.add(entry)
    return entry


def create_notification(
    db: Session,
    category: str,
    title: str,
    message: str,
    severity: str = "normal",
    target_role: Optional[str] = None,
    user_id: Optional[int] = None,
) -> Notification:
    notif = Notification(
        user_id=user_id,
        target_role=target_role,
        category=category,
        severity=severity,
        title=title,
        message=message,
    )
    db.add(notif)
    return notif
