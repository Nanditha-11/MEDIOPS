from typing import Optional
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.database.connection import get_db
from app.models.auth import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


class RoleName:
    ADMIN = "Admin"
    DOCTOR = "Doctor"
    NURSE = "Nurse"
    RECEPTIONIST = "Receptionist"
    PHARMACIST = "Pharmacist"
    LAB_STAFF = "Lab Staff"
    HOSPITAL_MANAGER = "Hospital Manager"
    PATIENT = "Patient"


ALL_ROLES = [
    RoleName.ADMIN,
    RoleName.DOCTOR,
    RoleName.NURSE,
    RoleName.RECEPTIONIST,
    RoleName.PHARMACIST,
    RoleName.LAB_STAFF,
    RoleName.HOSPITAL_MANAGER,
    RoleName.PATIENT,
]


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
        )
    user = db.query(User).filter(User.username == payload["sub"]).first()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or not found",
        )
    return user


def require_roles(*allowed_roles: str):
    allowed_set = set(allowed_roles)

    def _dependency(current_user: User = Depends(get_current_user)) -> User:
        role_name = current_user.role.name if current_user.role else None
        if role_name not in allowed_set:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{role_name}' is not authorized for this operation.",
            )
        return current_user

    return _dependency


def get_user_role_name(user: User) -> str:
    return user.role.name if user.role else ""


def is_clinical_staff(user: User) -> bool:
    return get_user_role_name(user) in {RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE}


def get_current_doctor_profile(user: User, db: Session):
    """Return the Doctor profile linked to the authenticated Doctor user, or None for non-Doctor roles."""
    if get_user_role_name(user) != RoleName.DOCTOR:
        return None
    from app.models.clinical import Doctor

    return db.query(Doctor).filter(Doctor.user_id == user.id).first()


def get_doctor_allowed_patient_ids(user: User, db: Session) -> Optional[set[int]]:
    """Return allowed patient IDs for a Doctor, or None if user is not restricted as a Doctor."""
    role = get_user_role_name(user)
    if role != RoleName.DOCTOR:
        return None
    from app.models.clinical import Appointment, DoctorAssignment

    doctor = get_current_doctor_profile(user, db)
    if not doctor:
        return set()
    assigned_ids = {
        row.patient_id
        for row in db.query(DoctorAssignment).filter(DoctorAssignment.doctor_id == doctor.id).all()
    }
    appt_ids = {
        row.patient_id
        for row in db.query(Appointment).filter(Appointment.doctor_id == doctor.id).all()
    }
    return assigned_ids | appt_ids


def ensure_patient_record_access(user: User, patient_id: int, db: Session) -> None:
    """Enforce record-level access control for patient records."""
    role = get_user_role_name(user)
    if role in {RoleName.ADMIN, RoleName.RECEPTIONIST, RoleName.NURSE, RoleName.LAB_STAFF}:
        return
    if role == RoleName.DOCTOR:
        allowed_ids = get_doctor_allowed_patient_ids(user, db) or set()
        if patient_id not in allowed_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Doctors may only access records of assigned or scheduled patients.",
            )
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=f"Role '{role}' cannot access individual clinical patient records.",
    )
