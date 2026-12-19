from typing import Optional
from pydantic import BaseModel, Field, field_validator, model_validator
from app.utils.validators import (
    normalize_and_validate_email,
    normalize_and_validate_phone,
    validate_strong_password,
)


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=2)
    password: str = Field(..., min_length=8)

    @field_validator("password")
    @classmethod
    def check_strong_pw(cls, v: str) -> str:
        return validate_strong_password(v, required=True)


class UserProfile(BaseModel):
    id: int
    username: str
    email: str
    full_name: str
    role: str
    department_id: Optional[int] = None
    is_active: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfile


class ForgotPasswordRequest(BaseModel):
    email: str

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return normalize_and_validate_email(v, required=True)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=8)
    new_password: str = Field(..., min_length=8)

    @field_validator("current_password", "new_password")
    @classmethod
    def check_strong_pw(cls, v: str) -> str:
        return validate_strong_password(v, required=True)


class CreateUserRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=80)
    email: str
    full_name: str = Field(..., min_length=2, max_length=150)
    password: str = Field(..., min_length=8)
    role_name: str
    department_id: Optional[int] = None

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return normalize_and_validate_email(v, required=True)

    @field_validator("password")
    @classmethod
    def check_strong_pw(cls, v: str) -> str:
        return validate_strong_password(v, required=True)


class PatientSelfRegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    username: str = Field(..., min_length=3, max_length=80)
    email: str
    password: str = Field(..., min_length=8)
    confirm_password: Optional[str] = None
    age: int = Field(..., ge=0, le=130)
    gender: str = Field(..., min_length=1, max_length=20)
    blood_group: Optional[str] = None
    contact_number: str = Field(..., min_length=10, max_length=15)
    address: str = Field(..., min_length=3)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return normalize_and_validate_email(v, required=True)

    @field_validator("password")
    @classmethod
    def check_strong_pw(cls, v: str) -> str:
        return validate_strong_password(v, required=True)

    @field_validator("contact_number")
    @classmethod
    def check_contact_number(cls, v: str) -> str:
        return normalize_and_validate_phone(v, required=True)

    @model_validator(mode="after")
    def check_passwords_match(self):
        if self.confirm_password is not None and self.confirm_password != self.password:
            raise ValueError("Password and Re-enter Password must match.")
        return self


class StaffSelfRegisterRequest(BaseModel):
    requested_role: str = Field(
        "Doctor",
        pattern="^(Doctor|Nurse|Receptionist|Pharmacist|Lab Staff|Hospital Manager)$",
    )
    full_name: str = Field(..., min_length=2, max_length=150)
    username: str = Field(..., min_length=3, max_length=80)
    email: str
    password: str = Field(..., min_length=8)
    confirm_password: Optional[str] = None
    specialization: Optional[str] = Field(default=None, max_length=120)
    department_id: Optional[int] = None
    qualification: Optional[str] = None
    experience_years: int = Field(1, ge=0, le=70)
    contact_number: Optional[str] = None

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return normalize_and_validate_email(v, required=True)

    @field_validator("password")
    @classmethod
    def check_strong_pw(cls, v: str) -> str:
        return validate_strong_password(v, required=True)

    @field_validator("contact_number")
    @classmethod
    def check_contact_number(cls, v: Optional[str]) -> Optional[str]:
        return normalize_and_validate_phone(v, required=False)

    @model_validator(mode="after")
    def check_passwords_and_specialty(self):
        if self.confirm_password is not None and self.confirm_password != self.password:
            raise ValueError("Password and Re-enter Password must match.")
        if self.requested_role == "Doctor" and not (self.specialization or "").strip():
            raise ValueError("Medical specialization is required for Doctor registration.")
        return self


DoctorSelfRegisterRequest = StaffSelfRegisterRequest


class OTPSendRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=150)
    purpose: str = Field("password_reset", pattern="^(login|password_reset|verification)$")

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return normalize_and_validate_email(v, required=True)


class OTPVerifyRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=150)
    otp: str = Field(..., pattern=r"^\d{6}$")
    purpose: str = Field("password_reset", pattern="^(login|password_reset|verification)$")

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return normalize_and_validate_email(v, required=True)


class OTPLoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=150)
    otp: str = Field(..., pattern=r"^\d{6}$")

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return normalize_and_validate_email(v, required=True)


class OTPResetPasswordRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=150)
    otp: str = Field(..., pattern=r"^\d{6}$")
    new_password: str = Field(..., min_length=8)
    confirm_password: Optional[str] = None

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return normalize_and_validate_email(v, required=True)

    @field_validator("new_password")
    @classmethod
    def check_strong_pw(cls, v: str) -> str:
        return validate_strong_password(v, required=True)

    @model_validator(mode="after")
    def check_passwords_match(self):
        if self.confirm_password is not None and self.confirm_password != self.new_password:
            raise ValueError("New Password and Re-enter Password must match.")
        return self
