from datetime import datetime, timedelta, timezone
import logging
import secrets
from typing import Optional
from fastapi import HTTPException
import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.security import hash_password, verify_password
from app.models.auth import OTPRecord

logger = logging.getLogger("mediops.otp")
BREVO_EMAIL_ENDPOINT = "https://api.brevo.com/v3/smtp/email"


def _purpose_label(purpose: str) -> str:
    return {
        "login": "Portal Sign-In",
        "password_reset": "Password Reset",
        "verification": "Email Verification",
    }.get(purpose, "Verification")


def _post_brevo_email(*, recipient_email: str, recipient_name: str, subject: str, html_content: str, text_content: str) -> dict:
    """Shared Brevo v3 SMTP transactional email sender."""
    settings = get_settings()
    if not settings.BREVO_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="Brevo API key is not configured on the server.",
        )

    payload = {
        "sender": {
            "name": settings.BREVO_SENDER_NAME or "MEDIOPS",
            "email": settings.BREVO_SENDER_EMAIL,
        },
        "to": [{"email": recipient_email, "name": recipient_name}],
        "subject": subject,
        "htmlContent": html_content,
        "textContent": text_content,
    }

    try:
        resp = httpx.post(
            BREVO_EMAIL_ENDPOINT,
            headers={
                "api-key": settings.BREVO_API_KEY,
                "accept": "application/json",
                "content-type": "application/json",
            },
            json=payload,
            timeout=15.0,
        )
    except httpx.HTTPError as exc:
        logger.error("Brevo network failure sending email to %s: %s", recipient_email, exc)
        raise HTTPException(status_code=502, detail="Unable to reach Brevo email service right now.") from exc

    if resp.status_code >= 400:
        logger.error("Brevo API rejected email (%s): %s", resp.status_code, resp.text)
        raise HTTPException(
            status_code=502,
            detail=f"Brevo email delivery failed ({resp.status_code}). Check sender verification or recipient address.",
        )

    return resp.json() if resp.content else {"status": "sent"}


def send_otp_email_via_brevo(
    *,
    recipient_email: str,
    otp_code: str,
    purpose: str,
    recipient_name: Optional[str] = None,
    expires_minutes: int = 10,
) -> dict:
    """Send a 6-digit OTP transactional email via the Brevo v3 SMTP API."""
    label = _purpose_label(purpose)
    display_name = recipient_name or recipient_email
    return _post_brevo_email(
        recipient_email=recipient_email,
        recipient_name=display_name,
        subject=f"MEDIOPS {label} OTP: {otp_code}",
        html_content=(
            f"<div style='font-family:Arial,sans-serif;max-width:520px;margin:auto;padding:24px;border:1px solid #e2e8f0;border-radius:12px;'>"
            f"<h2 style='color:#0B3A63;margin:0 0 8px;'>MEDIOPS Medical Center</h2>"
            f"<p style='color:#475569;font-size:14px;'>Hello <strong>{display_name}</strong>,</p>"
            f"<p style='color:#334155;font-size:14px;'>Your one-time verification code for <strong>{label}</strong> is:</p>"
            f"<div style='background:#f0fdfa;border:1px solid #99f6e4;border-radius:10px;padding:16px;text-align:center;margin:18px 0;'>"
            f"<span style='font-size:30px;letter-spacing:6px;font-weight:bold;color:#0f766e;'>{otp_code}</span>"
            f"</div>"
            f"<p style='color:#64748b;font-size:12px;'>This OTP expires in {expires_minutes} minutes. Do not share this code with anyone.</p>"
            f"</div>"
        ),
        text_content=(
            f"MEDIOPS {label} OTP: {otp_code}\n\n"
            f"This code expires in {expires_minutes} minutes. If you did not request this, ignore this message."
        ),
    )


def send_doctor_approval_email_via_brevo(
    *,
    recipient_email: str,
    doctor_name: str,
    username: str,
    specialization: str,
    approved: bool,
    doctor_code: Optional[str] = None,
    review_notes: Optional[str] = None,
    role_name: str = "Doctor",
) -> dict:
    """Send staff/doctor registration approval or rejection notice via Brevo without failing DB workflow on offline transport."""
    if approved:
        subject = f"MEDIOPS {role_name} Account Approved ({doctor_code or username})"
        html_content = (
            f"<div style='font-family:Arial,sans-serif;max-width:540px;margin:auto;padding:24px;border:1px solid #e2e8f0;border-radius:12px;'>"
            f"<h2 style='color:#0B3A63;margin:0 0 8px;'>MEDIOPS Medical Center</h2>"
            f"<p style='color:#334155;font-size:14px;'>Dear <strong>{doctor_name}</strong>,</p>"
            f"<p style='color:#334155;font-size:14px;'>Your <strong>{role_name}</strong> ({specialization}) account registration has been <strong>approved</strong> by the Hospital Administrator.</p>"
            f"<div style='background:#f0fdfa;border:1px solid #99f6e4;border-radius:10px;padding:14px;margin:16px 0;font-size:13px;color:#0f766e;'>"
            f"<div><strong>Assigned Role:</strong> {role_name}</div>"
            f"<div><strong>Profile Code:</strong> {doctor_code or 'Assigned'}</div>"
            f"<div><strong>Username:</strong> {username}</div>"
            f"<div><strong>Email:</strong> {recipient_email}</div>"
            f"</div>"
            f"<p style='color:#475569;font-size:13px;'>You can now sign in to MEDIOPS by selecting the <strong>{role_name}</strong> role on the Login page and entering your registered email/username and password.</p>"
            f"</div>"
        )
        text_content = (
            f"Dear {doctor_name},\n\n"
            f"Your MEDIOPS {role_name} account ({doctor_code or ''}) for {specialization} has been approved by the Hospital Admin.\n"
            f"Username: {username}\nEmail: {recipient_email}\n\nYou may now sign in on the MEDIOPS Login page."
        )
    else:
        subject = f"MEDIOPS {role_name} Registration Update"
        reason_line = f"Reason: {review_notes}" if review_notes else "Please contact Hospital Administration for details."
        html_content = (
            f"<div style='font-family:Arial,sans-serif;max-width:540px;margin:auto;padding:24px;border:1px solid #e2e8f0;border-radius:12px;'>"
            f"<h2 style='color:#0B3A63;margin:0 0 8px;'>MEDIOPS Medical Center</h2>"
            f"<p style='color:#334155;font-size:14px;'>Dear <strong>{doctor_name}</strong>,</p>"
            f"<p style='color:#b91c1c;font-size:14px;'>Your {role_name} registration request ({specialization}) was not approved at this time.</p>"
            f"<p style='color:#475569;font-size:13px;'>{reason_line}</p>"
            f"</div>"
        )
        text_content = f"Dear {doctor_name},\n\nYour {role_name} registration request ({specialization}) was not approved.\n{reason_line}"

    try:
        resp = _post_brevo_email(
            recipient_email=recipient_email,
            recipient_name=doctor_name,
            subject=subject,
            html_content=html_content,
            text_content=text_content,
        )
        return {"sent": True, "provider": "brevo", "message_id": resp.get("messageId")}
    except HTTPException as exc:
        logger.warning("Doctor approval email not delivered to %s: %s", recipient_email, exc.detail)
        return {"sent": False, "provider": "brevo", "detail": exc.detail}


def create_and_send_otp(
    db: Session,
    *,
    email: str,
    purpose: str,
    recipient_name: Optional[str] = None,
) -> dict:
    """Invalidate previous unused OTPs for (email, purpose), store hashed OTP, and send via Brevo."""
    settings = get_settings()
    clean_email = email.strip().lower()
    if "@" not in clean_email or "." not in clean_email.split("@")[-1]:
        raise HTTPException(status_code=422, detail="Please enter a valid email address.")

    db.query(OTPRecord).filter(
        OTPRecord.email == clean_email,
        OTPRecord.purpose == purpose,
        OTPRecord.is_used.is_(False),
    ).update({"is_used": True})

    otp_code = f"{secrets.randbelow(900000) + 100000}"
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.OTP_EXPIRE_MINUTES)
    record = OTPRecord(
        email=clean_email,
        purpose=purpose,
        otp_hash=hash_password(otp_code),
        attempts=0,
        is_used=False,
        expires_at=expires_at,
    )
    db.add(record)
    db.flush()

    brevo_resp = send_otp_email_via_brevo(
        recipient_email=clean_email,
        otp_code=otp_code,
        purpose=purpose,
        recipient_name=recipient_name,
        expires_minutes=settings.OTP_EXPIRE_MINUTES,
    )
    return {
        "message": f"6-digit OTP sent to {clean_email} via Brevo.",
        "expires_in_minutes": settings.OTP_EXPIRE_MINUTES,
        "provider": "brevo",
        "message_id": brevo_resp.get("messageId"),
    }


def verify_otp_code(
    db: Session,
    *,
    email: str,
    otp: str,
    purpose: str,
    consume: bool = True,
) -> OTPRecord:
    clean_email = email.strip().lower()
    rec = (
        db.query(OTPRecord)
        .filter(
            OTPRecord.email == clean_email,
            OTPRecord.purpose == purpose,
            OTPRecord.is_used.is_(False),
        )
        .order_by(OTPRecord.created_at.desc())
        .first()
    )
    if not rec:
        raise HTTPException(status_code=400, detail="No active OTP found. Please request a new code.")

    now = datetime.now(timezone.utc)
    exp = rec.expires_at if rec.expires_at.tzinfo else rec.expires_at.replace(tzinfo=timezone.utc)
    if exp < now:
        rec.is_used = True
        db.commit()
        raise HTTPException(status_code=400, detail="OTP has expired. Please request a new code.")

    if rec.attempts >= 5:
        rec.is_used = True
        db.commit()
        raise HTTPException(status_code=429, detail="Maximum OTP attempts exceeded. Please request a new code.")

    if not verify_password(otp.strip(), rec.otp_hash):
        rec.attempts += 1
        db.commit()
        raise HTTPException(status_code=400, detail="Invalid 6-digit OTP code.")

    if consume:
        rec.is_used = True
    return rec
