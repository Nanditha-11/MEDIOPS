from datetime import datetime, timezone
from sqlalchemy import (
    Boolean, Column, Date, DateTime, ForeignKey, Integer, String, Text, Numeric
)
from sqlalchemy.orm import relationship
from app.database.connection import Base


def utcnow():
    return datetime.now(timezone.utc)


class Department(Base):
    __tablename__ = "departments"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(20), unique=True, nullable=False, index=True)
    name = Column(String(120), unique=True, nullable=False)
    description = Column(Text, nullable=True)
    floor = Column(String(30), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    users = relationship("User", back_populates="department")
    staff_members = relationship("Staff", back_populates="department")
    doctors = relationship("Doctor", back_populates="department")
    wards = relationship("Ward", back_populates="department")


class Staff(Base):
    __tablename__ = "staff"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, unique=True)
    staff_code = Column(String(30), unique=True, nullable=False, index=True)
    full_name = Column(String(150), nullable=False)
    designation = Column(String(100), nullable=False)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True, index=True)
    phone = Column(String(30), nullable=True)
    email = Column(String(150), nullable=True)
    availability_status = Column(String(30), default="on_duty", nullable=False)  # on_duty, off_duty, on_leave
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="staff_profile")
    department = relationship("Department", back_populates="staff_members")
    shifts = relationship("StaffShift", back_populates="staff")


class Doctor(Base):
    __tablename__ = "doctors"

    id = Column(Integer, primary_key=True, index=True)
    staff_id = Column(Integer, ForeignKey("staff.id", ondelete="SET NULL"), nullable=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    doctor_code = Column(String(30), unique=True, nullable=False, index=True)
    full_name = Column(String(150), nullable=False)
    specialization = Column(String(120), nullable=False, index=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False, index=True)
    qualification = Column(String(150), nullable=True)
    experience_years = Column(Integer, default=1, nullable=False)
    availability_status = Column(String(30), default="available", nullable=False, index=True)  # available, busy, off_duty
    max_active_patients = Column(Integer, default=8, nullable=False)
    consultation_fee = Column(Numeric(10, 2), default=500.00, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    department = relationship("Department", back_populates="doctors")
    assignments = relationship("DoctorAssignment", back_populates="doctor")
    appointments = relationship("Appointment", back_populates="doctor")


class StaffShift(Base):
    __tablename__ = "staff_shifts"

    id = Column(Integer, primary_key=True, index=True)
    staff_id = Column(Integer, ForeignKey("staff.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    shift_date = Column(Date, nullable=False, index=True)
    shift_type = Column(String(30), nullable=False)  # morning, evening, night
    start_time = Column(String(10), nullable=False)  # HH:MM
    end_time = Column(String(10), nullable=False)    # HH:MM
    attendance_status = Column(String(30), default="scheduled", nullable=False)  # scheduled, present, absent, completed
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    staff = relationship("Staff", back_populates="shifts")


class Patient(Base):
    __tablename__ = "patients"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, unique=True)
    patient_code = Column(String(30), unique=True, nullable=False, index=True)
    full_name = Column(String(150), nullable=False, index=True)
    age = Column(Integer, nullable=False)
    gender = Column(String(20), nullable=False)
    blood_group = Column(String(10), nullable=True)
    contact_number = Column(String(30), nullable=False)
    email = Column(String(150), nullable=True)
    address = Column(Text, nullable=False)
    emergency_contact_name = Column(String(120), nullable=True)
    emergency_contact_phone = Column(String(30), nullable=True)
    insurance_provider = Column(String(120), nullable=True)
    insurance_policy_number = Column(String(80), nullable=True)
    is_synthetic_demo = Column(Boolean, default=True, nullable=False)
    is_archived = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    visits = relationship("Visit", back_populates="patient")
    appointments = relationship("Appointment", back_populates="patient")
    billing_records = relationship("BillingRecord", back_populates="patient")


class Visit(Base):
    __tablename__ = "visits"

    id = Column(Integer, primary_key=True, index=True)
    visit_code = Column(String(30), unique=True, nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True, index=True)
    visit_type = Column(String(30), default="outpatient", nullable=False)  # outpatient, inpatient, emergency
    chief_complaint = Column(Text, nullable=False)
    diagnosis_summary = Column(Text, nullable=True)
    prescribed_medicines_json = Column(Text, nullable=True)
    status = Column(String(30), default="active", nullable=False, index=True)  # active, admitted, discharged, cancelled
    discharge_status = Column(String(40), default="admitted", nullable=False, index=True)  # admitted, discharge_approval_pending, ready_for_discharge, discharge_processing, discharged
    discharge_requested_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    discharge_requested_at = Column(DateTime(timezone=True), nullable=True)
    discharge_approved_by_doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="SET NULL"), nullable=True)
    discharge_approved_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    discharge_approved_at = Column(DateTime(timezone=True), nullable=True)
    discharge_approval_notes = Column(Text, nullable=True)
    admitted_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    discharged_at = Column(DateTime(timezone=True), nullable=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    patient = relationship("Patient", back_populates="visits")
    department = relationship("Department")
    intake = relationship("PatientIntake", back_populates="visit", uselist=False)
    triage_records = relationship("TriageRecord", back_populates="visit")
    doctor_assignments = relationship("DoctorAssignment", back_populates="visit")


class PatientIntake(Base):
    __tablename__ = "patient_intake"

    id = Column(Integer, primary_key=True, index=True)
    visit_id = Column(Integer, ForeignKey("visits.id", ondelete="CASCADE"), nullable=False, unique=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    arrival_mode = Column(String(40), default="walk_in", nullable=False)  # walk_in, ambulance, referral
    allergies = Column(Text, nullable=True)
    medical_history_notes = Column(Text, nullable=True)
    current_medications = Column(Text, nullable=True)
    intake_complete = Column(Boolean, default=False, nullable=False)
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    visit = relationship("Visit", back_populates="intake")


class TriageRecord(Base):
    __tablename__ = "triage_records"

    id = Column(Integer, primary_key=True, index=True)
    visit_id = Column(Integer, ForeignKey("visits.id", ondelete="CASCADE"), nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    temperature_c = Column(String(20), nullable=True)
    blood_pressure = Column(String(20), nullable=True)
    heart_rate = Column(Integer, nullable=True)
    spo2 = Column(Integer, nullable=True)
    respiratory_rate = Column(Integer, nullable=True)
    observations = Column(Text, nullable=False)
    staff_priority = Column(String(30), nullable=False, index=True)  # critical, urgent, standard, non_urgent
    assessment_status = Column(String(30), default="pending", nullable=False)  # pending, confirmed
    confirmed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    confirmed_at = Column(DateTime(timezone=True), nullable=True)
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    visit = relationship("Visit", back_populates="triage_records")


class DoctorAssignment(Base):
    __tablename__ = "doctor_assignments"

    id = Column(Integer, primary_key=True, index=True)
    visit_id = Column(Integer, ForeignKey("visits.id", ondelete="CASCADE"), nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False, index=True)
    assignment_reason = Column(Text, nullable=True)
    status = Column(String(30), default="active", nullable=False)  # active, completed, reassigned
    assigned_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    assigned_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    ended_at = Column(DateTime(timezone=True), nullable=True)

    visit = relationship("Visit", back_populates="doctor_assignments")
    doctor = relationship("Doctor", back_populates="assignments")


class Appointment(Base):
    __tablename__ = "appointments"

    id = Column(Integer, primary_key=True, index=True)
    appointment_code = Column(String(30), unique=True, nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    scheduled_at = Column(DateTime(timezone=True), nullable=False, index=True)
    duration_minutes = Column(Integer, default=30, nullable=False)
    reason = Column(Text, nullable=False)
    status = Column(String(30), default="scheduled", nullable=False, index=True)  # scheduled, completed, cancelled, no_show
    notes = Column(Text, nullable=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    patient = relationship("Patient", back_populates="appointments")
    doctor = relationship("Doctor", back_populates="appointments")


class DischargeRecord(Base):
    __tablename__ = "discharge_records"

    id = Column(Integer, primary_key=True, index=True)
    visit_id = Column(Integer, ForeignKey("visits.id", ondelete="CASCADE"), nullable=False, unique=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    discharge_summary = Column(Text, nullable=False)
    follow_up_instructions = Column(Text, nullable=True)
    approved_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_by_doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="SET NULL"), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    discharge_status = Column(String(40), default="discharged", nullable=False)
    discharged_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class PatientDocument(Base):
    __tablename__ = "patient_documents"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    visit_id = Column(Integer, ForeignKey("visits.id", ondelete="SET NULL"), nullable=True, index=True)
    category = Column(String(60), nullable=False, index=True)  # Lab Report, Referral, Prescription, ID / Insurance, Clinical Note
    title = Column(String(180), nullable=False)
    filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    version = Column(Integer, default=1, nullable=False)
    allowed_roles_json = Column(Text, nullable=False, default='["Admin","Doctor","Nurse","Receptionist","Patient"]')
    is_archived = Column(Boolean, default=False, nullable=False)
    uploaded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
