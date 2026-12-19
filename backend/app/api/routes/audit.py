from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.permissions import RoleName, get_current_user, require_roles
from app.database.connection import get_db
from app.models import AuditLog, Department
from app.models.auth import User

router = APIRouter(prefix="/system", tags=["System & Audit"])


@router.get("/departments")
def list_departments(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return [
        {"id": d.id, "code": d.code, "name": d.name, "floor": d.floor}
        for d in db.query(Department).order_by(Department.id.asc()).all()
    ]


@router.get("/audit-logs")
def list_audit_logs(
    action: Optional[str] = Query(None),
    user_role: Optional[str] = Query(None),
    resource_type: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    _admin: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog)
    if action:
        q = q.filter(AuditLog.action.ilike(f"%{action.strip()}%"))
    if user_role and user_role != "all":
        q = q.filter(AuditLog.user_role == user_role)
    if resource_type and resource_type != "all":
        q = q.filter(AuditLog.resource_type == resource_type)
    if search and search.strip():
        like = f"%{search.strip()}%"
        q = q.filter(
            or_(
                AuditLog.username.ilike(like),
                AuditLog.action.ilike(like),
                AuditLog.resource_id.ilike(like),
                AuditLog.details.ilike(like),
            )
        )
    logs = q.order_by(AuditLog.created_at.desc()).limit(200).all()
    return [
        {
            "id": l.id,
            "username": l.username,
            "user_role": l.user_role,
            "action": l.action,
            "resource_type": l.resource_type,
            "resource_id": l.resource_id,
            "details": l.details,
            "created_at": l.created_at.isoformat() if l.created_at else None,
        }
        for l in logs
    ]
