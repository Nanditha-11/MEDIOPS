from datetime import datetime, timezone
import secrets
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.permissions import RoleName, get_current_user, require_roles
from app.core.security import create_access_token, hash_password, verify_password
from app.database.connection import get_db
from app.models.auth import DoctorRegistrationRequest, Role, User
from app.schemas.auth import (
    ChangePasswordRequest,
    CreateUserRequest,
    DoctorSelfRegisterRequest,
    ForgotPasswordRequest,
    LoginRequest,
    OTPLoginRequest,
    OTPResetPasswordRequest,
    OTPSendRequest,
    OTPVerifyRequest,
    PatientSelfRegisterRequest,
    StaffSelfRegisterRequest,
    TokenResponse,
    UserProfile,
)
from app.services.notification_service import create_patient_notification
from app.services.otp_service import create_and_send_otp, verify_otp_code
from app.utils.audit import create_notification, log_audit
from app.utils.validators import ensure_email_is_unique

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _to_profile(user: User) -> UserProfile:
    return UserProfile(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        role=user.role.name if user.role else "",
        department_id=user.department_id,
        is_active=user.is_active,
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    clean_ident = payload.identifier.strip()
    user = (
        db.query(User)
        .filter(or_(User.username == clean_ident, func.lower(User.email) == clean_ident.lower()))
        .first()
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is not registered.",
        )
    if not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Contact Hospital Admin.",
        )

    user.last_login_at = datetime.now(timezone.utc)
    log_audit(db, user, "LOGIN", "User", str(user.id), f"Signed in as {user.role.name}")
    db.commit()

    token = create_access_token(subject=user.username, role=user.role.name)
    return TokenResponse(access_token=token, user=_to_profile(user))


@router.get("/me", response_model=UserProfile)
def get_me(current_user: User = Depends(get_current_user)):
    return _to_profile(current_user)


@router.post("/logout")
def logout(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    log_audit(db, current_user, "LOGOUT", "User", str(current_user.id), "User logged out")
    db.commit()
    return {"message": "Logged out successfully."}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).first()
    log_audit(
        db,
        user,
        "PASSWORD_RESET_REQUESTED",
        "User",
        str(user.id) if user else None,
        f"Reset request submitted for email: {payload.email}",
    )
    db.commit()
    return {
        "message": "If the email is registered, a password reset ticket has been logged for the System Administrator."
    }


@router.post("/otp/send")
def send_email_otp(payload: OTPSendRequest, db: Session = Depends(get_db)):
    clean_email = payload.email.strip().lower()
    if payload.purpose != "password_reset":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email OTP is enabled only for Forgot Password reset on the Login page.",
        )

    user = db.query(User).filter(func.lower(User.email) == clean_email).first()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active MEDIOPS account found with this email address.",
        )

    result = create_and_send_otp(
        db,
        email=clean_email,
        purpose="password_reset",
        recipient_name=user.full_name,
    )
    log_audit(db, user, "OTP_SENT", "OTPRecord", clean_email, "Purpose=password_reset via Brevo")
    db.commit()
    return result


@router.post("/otp/verify")
def verify_email_otp(payload: OTPVerifyRequest, db: Session = Depends(get_db)):
    verify_otp_code(
        db,
        email=payload.email,
        otp=payload.otp,
        purpose=payload.purpose,
        consume=False,
    )
    db.commit()
    return {"verified": True, "message": "6-digit OTP verified successfully."}


@router.post("/otp/login", response_model=TokenResponse)
def login_with_otp(_payload: OTPLoginRequest):
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Sign in using your email/username and password. Use Forgot Password to reset via OTP.",
    )


@router.post("/reset-password-otp")
def reset_password_with_otp(payload: OTPResetPasswordRequest, db: Session = Depends(get_db)):
    clean_email = payload.email.strip().lower()
    user = db.query(User).filter(func.lower(User.email) == clean_email).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=404, detail="No active MEDIOPS account found for this email.")

    verify_otp_code(db, email=clean_email, otp=payload.otp, purpose="password_reset", consume=True)
    user.hashed_password = hash_password(payload.new_password)
    log_audit(db, user, "PASSWORD_RESET_WITH_OTP", "User", str(user.id), "Password reset verified via Brevo Email OTP")
    db.commit()
    return {"message": "Password reset successfully via Email OTP. You may now sign in."}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    current_user.hashed_password = hash_password(payload.new_password)
    log_audit(db, current_user, "PASSWORD_CHANGED", "User", str(current_user.id), "User updated password")
    db.commit()
    return {"message": "Password updated successfully."}


@router.get("/users")
def list_users(
    _admin: User = Depends(require_roles(RoleName.ADMIN)),
    db: Session = Depends(get_db),
):
    users = db.query(User).order_by(User.id.asc()).all()
    return [_to_profile(u) for u in users]


@router.post("/users", response_model=UserProfile)
def create_user(
    payload: CreateUserRequest,
    admin: User = Depends(require_roles(RoleName.ADMIN)),
    db: Session = Depends(get_db),
):
    role = db.query(Role).filter(Role.name == payload.role_name).first()
    if not role:
        raise HTTPException(status_code=400, detail="Invalid role specified.")
    clean_email = payload.email.strip().lower()
    clean_username = payload.username.strip()
    if db.query(User).filter(User.username == clean_username).first():
        raise HTTPException(status_code=400, detail="Username already exists.")
    ensure_email_is_unique(db, clean_email)

    new_user = User(
        username=clean_username,
        email=clean_email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role_id=role.id,
        department_id=payload.department_id,
    )
    db.add(new_user)
    db.flush()
    log_audit(db, admin, "USER_CREATED", "User", str(new_user.id), f"Created user {new_user.username} ({role.name})")
    db.commit()
    db.refresh(new_user)
    return _to_profile(new_user)


@router.get("/departments")
def list_public_departments(db: Session = Depends(get_db)):
    from app.models import Department

    return [
        {"id": d.id, "code": d.code, "name": d.name, "floor": d.floor}
        for d in db.query(Department).order_by(Department.id.asc()).all()
    ]


def _create_staff_registration_request(payload: StaffSelfRegisterRequest, db: Session) -> dict:
    from app.models import Department
    from app.models.clinical import Patient

    clean_email = payload.email.strip().lower()
    clean_username = payload.username.strip()
    role_label = payload.requested_role or RoleName.DOCTOR

    if db.query(User).filter(User.username == clean_username).first():
        raise HTTPException(status_code=400, detail="Username is already taken.")
    ensure_email_is_unique(db, clean_email)

    dup_req = (
        db.query(DoctorRegistrationRequest)
        .filter(
            DoctorRegistrationRequest.status == "pending",
            or_(
                DoctorRegistrationRequest.username == clean_username,
                func.lower(DoctorRegistrationRequest.email) == clean_email,
            ),
        )
        .first()
    )
    if dup_req:
        raise HTTPException(status_code=400, detail="A pending staff/doctor registration already exists for this username or email.")

    dept_name = "General"
    if payload.department_id is not None:
        dept = db.query(Department).filter(Department.id == payload.department_id).first()
        if not dept:
            raise HTTPException(status_code=400, detail="Selected department does not exist.")
        dept_name = dept.name

    spec_text = (payload.specialization or "").strip() or role_label
    req = DoctorRegistrationRequest(
        requested_role=role_label,
        full_name=payload.full_name.strip(),
        username=clean_username,
        email=clean_email,
        hashed_password=hash_password(payload.password),
        specialization=spec_text,
        department_id=payload.department_id,
        qualification=payload.qualification.strip() if payload.qualification else None,
        experience_years=payload.experience_years,
        contact_number=payload.contact_number,
        status="pending",
    )
    db.add(req)
    db.flush()

    notif_cat = "Doctor Registration" if role_label == RoleName.DOCTOR else "Staff Registration"
    create_notification(
        db,
        category=notif_cat,
        title=f"{role_label} Registration Approval Needed: {req.full_name}",
        message=(
            f"{req.full_name} ({role_label} • {spec_text} • {dept_name}) submitted an account request "
            f"with email {req.email}. Approve or reject in Staff Directory or Doctors Directory."
        ),
        severity="warning",
        target_role=RoleName.ADMIN,
    )
    log_audit(
        db,
        None,
        "STAFF_REGISTRATION_REQUESTED",
        "DoctorRegistrationRequest",
        str(req.id),
        f"{req.full_name} ({role_label}, {req.username}, {req.email}) pending Admin approval",
    )
    db.commit()
    db.refresh(req)
    return {
        "id": req.id,
        "requested_role": req.requested_role,
        "status": req.status,
        "message": (
            f"{req.requested_role} registration submitted to Hospital Admin for approval. "
            f"Your account will be activated and an email notification sent to {req.email} once approved."
        ),
    }


@router.post("/register-staff")
def register_staff_request(
    payload: StaffSelfRegisterRequest,
    db: Session = Depends(get_db),
):
    return _create_staff_registration_request(payload, db)


@router.post("/register-doctor")
def register_doctor_request(
    payload: DoctorSelfRegisterRequest,
    db: Session = Depends(get_db),
):
    return _create_staff_registration_request(payload, db)


@router.get("/doctor-accounts")
def list_doctor_login_options(db: Session = Depends(get_db)):
    from app.models import Doctor

    docs = (
        db.query(Doctor)
        .filter(Doctor.is_active.is_(True), Doctor.user_id.isnot(None))
        .order_by(Doctor.id.asc())
        .all()
    )
    uids = [d.user_id for d in docs if d.user_id]
    users_by_id = (
        {u.id: u for u in db.query(User).filter(User.id.in_(uids), User.is_active.is_(True)).all()}
        if uids
        else {}
    )
    out = []
    for d in docs:
        u = users_by_id.get(d.user_id)
        if not u:
            continue
        out.append({
            "id": d.id,
            "doctor_code": d.doctor_code,
            "full_name": d.full_name,
            "specialization": d.specialization,
            "username": u.username,
            "email": u.email,
        })
    return out


@router.get("/role-accounts")
def list_role_login_options(role: str, db: Session = Depends(get_db)):
    """Return active login accounts for any selected portal role (Nurse, Receptionist, Pharmacist, Doctor, etc.)."""
    from app.models import Doctor, Staff

    role_obj = db.query(Role).filter(Role.name == role).first()
    if not role_obj:
        return []

    users = (
        db.query(User)
        .filter(User.role_id == role_obj.id, User.is_active.is_(True))
        .order_by(User.id.asc())
        .all()
    )
    uids = [u.id for u in users]
    doc_by_uid = (
        {d.user_id: d for d in db.query(Doctor).filter(Doctor.user_id.in_(uids)).all()}
        if uids and role == RoleName.DOCTOR
        else {}
    )
    staff_by_uid = (
        {s.user_id: s for s in db.query(Staff).filter(Staff.user_id.in_(uids)).all()}
        if uids
        else {}
    )

    out = []
    for u in users:
        doc = doc_by_uid.get(u.id)
        stf = staff_by_uid.get(u.id)
        subtitle = (
            doc.specialization
            if doc
            else (stf.designation if stf else role)
        )
        code = doc.doctor_code if doc else (stf.staff_code if stf else f"USR-{u.id}")
        out.append({
            "id": u.id,
            "code": code,
            "full_name": u.full_name,
            "username": u.username,
            "email": u.email,
            "role": role,
            "subtitle": subtitle,
        })
    return out


@router.post("/register-patient", response_model=TokenResponse)
def register_patient_portal_account(
    payload: PatientSelfRegisterRequest,
    db: Session = Depends(get_db),
):
    from app.models.clinical import Patient

    clean_email = payload.email.strip().lower()
    clean_username = payload.username.strip()

    role = db.query(Role).filter(Role.name == RoleName.PATIENT).first()
    if not role:
        raise HTTPException(status_code=500, detail="Patient role not configured.")
    if db.query(User).filter(User.username == clean_username).first():
        raise HTTPException(status_code=400, detail="Username is already taken.")
    ensure_email_is_unique(db, clean_email)

    new_user = User(
        username=clean_username,
        email=clean_email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role_id=role.id,
        is_active=True,
    )
    db.add(new_user)
    db.flush()

    count = db.query(Patient).count() + 1
    code = f"PAT-{datetime.now(timezone.utc).year}-{count:03d}"
    while db.query(Patient).filter(Patient.patient_code == code).first():
        count += 1
        code = f"PAT-{datetime.now(timezone.utc).year}-{count:03d}"

    patient = Patient(
        user_id=new_user.id,
        patient_code=code,
        full_name=payload.full_name.strip(),
        age=payload.age,
        gender=payload.gender,
        blood_group=payload.blood_group,
        contact_number=payload.contact_number.strip(),
        email=clean_email,
        address=payload.address.strip(),
        is_synthetic_demo=True,
    )
    db.add(patient)
    db.flush()
    create_patient_notification(
        db,
        patient_id=patient.id,
        notification_type="General Announcement",
        title="Welcome to MEDIOPS Patient Portal",
        message=f"Your MEDIOPS portal account ({code}) is now active. Track appointments, lab reports, prescriptions, and bills here.",
        created_by=new_user.id,
        source_module="patient_registration",
        reference_id=code,
    )
    log_audit(db, new_user, "PATIENT_PORTAL_REGISTERED", "Patient", code, f"Self-registered portal account {new_user.username}")
    db.commit()
    db.refresh(new_user)

    token = create_access_token(subject=new_user.username, role=RoleName.PATIENT)
    return TokenResponse(access_token=token, user=_to_profile(new_user))
