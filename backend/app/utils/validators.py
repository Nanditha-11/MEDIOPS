import re
from typing import Optional

_EMAIL_RE = re.compile(r"^[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}$")


def normalize_and_validate_phone(value: Optional[str], required: bool = True) -> Optional[str]:
    if value is None or not str(value).strip():
        if required:
            raise ValueError("Phone number is required and must be exactly 10 digits.")
        return None
    digits = re.sub(r"[\s\-]+", "", str(value).strip())
    if not re.fullmatch(r"\d{10}", digits):
        raise ValueError("Phone number must be exactly 10 digits.")
    return digits


def normalize_and_validate_email(value: Optional[str], required: bool = True) -> Optional[str]:
    if value is None or not str(value).strip():
        if required:
            raise ValueError("Email address is required.")
        return None
    cleaned = str(value).strip().lower()
    if (
        not _EMAIL_RE.fullmatch(cleaned)
        or ".." in cleaned
        or cleaned.startswith(".")
        or "@." in cleaned
        or ".@" in cleaned
    ):
        raise ValueError("Please enter a valid email address (e.g. name@example.com).")
    return cleaned


def validate_strong_password(value: Optional[str], required: bool = True) -> Optional[str]:
    if value is None or value == "":
        if required:
            raise ValueError(
                "Password must be at least 8 characters and include letters, numbers, and a special character."
            )
        return None
    pw = str(value)
    if (
        len(pw) < 8
        or not re.search(r"[A-Za-z]", pw)
        or not re.search(r"\d", pw)
        or not re.search(r"[^A-Za-z0-9\s]", pw)
    ):
        raise ValueError(
            "Password must be at least 8 characters and include letters, numbers, and at least one special character."
        )
    return pw


def ensure_email_is_unique(
    db,
    email: Optional[str],
    exclude_patient_id: Optional[int] = None,
    exclude_user_id: Optional[int] = None,
) -> Optional[str]:
    if not email:
        return None
    clean_email = email.strip().lower()
    if not clean_email:
        return None

    from fastapi import HTTPException
    from sqlalchemy import func
    from app.models import DoctorRegistrationRequest, Patient, Staff, User

    uq = db.query(User).filter(func.lower(User.email) == clean_email)
    if exclude_user_id is not None:
        uq = uq.filter(User.id != exclude_user_id)
    if uq.first():
        raise HTTPException(
            status_code=400,
            detail="This email address is already registered. Please use a different email.",
        )

    pq = db.query(Patient).filter(Patient.email.isnot(None), func.lower(Patient.email) == clean_email)
    if exclude_patient_id is not None:
        pq = pq.filter(Patient.id != exclude_patient_id)
    if pq.first():
        raise HTTPException(
            status_code=400,
            detail="This email address is already registered to a patient. Please use a different email.",
        )

    sq = db.query(Staff).filter(Staff.email.isnot(None), func.lower(Staff.email) == clean_email)
    if exclude_user_id is not None:
        sq = sq.filter(Staff.user_id != exclude_user_id)
    if sq.first():
        raise HTTPException(
            status_code=400,
            detail="This email address is already registered to a staff member. Please use a different email.",
        )

    pending_req = (
        db.query(DoctorRegistrationRequest)
        .filter(
            DoctorRegistrationRequest.status == "pending",
            func.lower(DoctorRegistrationRequest.email) == clean_email,
        )
        .first()
    )
    if pending_req:
        raise HTTPException(
            status_code=400,
            detail="A pending registration already exists with this email address.",
        )
    return clean_email
