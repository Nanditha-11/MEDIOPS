from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import relationship
from app.database.connection import Base


def utcnow():
    return datetime.now(timezone.utc)


class DepartmentRouting(Base):
    __tablename__ = "department_routing"

    id = Column(Integer, primary_key=True, index=True)
    visit_id = Column(Integer, ForeignKey("visits.id", ondelete="CASCADE"), nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    recommended_department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    confirmed_department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    routing_reason = Column(Text, nullable=False)
    status = Column(String(30), default="suggested", nullable=False)  # suggested, confirmed
    confirmed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class OPDToken(Base):
    __tablename__ = "opd_queue"

    id = Column(Integer, primary_key=True, index=True)
    token_number = Column(String(20), unique=True, nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="SET NULL"), nullable=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    priority = Column(String(20), default="routine", nullable=False)  # emergency, urgent, routine
    status = Column(String(30), default="waiting", nullable=False, index=True)  # waiting, consulting, completed, skipped
    issued_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    called_at = Column(DateTime(timezone=True), nullable=True)


class NursingTask(Base):
    __tablename__ = "nursing_tasks"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    visit_id = Column(Integer, ForeignKey("visits.id", ondelete="SET NULL"), nullable=True)
    assigned_nurse_id = Column(Integer, ForeignKey("staff.id", ondelete="SET NULL"), nullable=True)
    task_title = Column(String(160), nullable=False)
    nursing_notes = Column(Text, nullable=True)
    priority = Column(String(20), default="routine", nullable=False)
    status = Column(String(30), default="pending", nullable=False)  # pending, in_progress, completed
    vital_bp = Column(String(30), nullable=True)
    vital_hr = Column(Integer, nullable=True)
    vital_temp = Column(String(20), nullable=True)
    vital_spo2 = Column(Integer, nullable=True)
    intake_output_ml = Column(String(60), nullable=True)
    due_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class MedicalConsent(Base):
    __tablename__ = "medical_consents"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    visit_id = Column(Integer, ForeignKey("visits.id", ondelete="SET NULL"), nullable=True)
    consent_type = Column(String(80), nullable=False)  # Treatment, Surgery, Data Sharing, ICU Care
    scope_details = Column(Text, nullable=False)
    status = Column(String(30), default="granted", nullable=False)  # granted, revoked
    signed_by = Column(String(150), nullable=False)
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class Equipment(Base):
    __tablename__ = "equipment"

    id = Column(Integer, primary_key=True, index=True)
    equipment_code = Column(String(30), unique=True, nullable=False, index=True)
    name = Column(String(150), nullable=False)
    category = Column(String(80), nullable=False)  # Diagnostic Lab, Radiology, ICU Support, OT
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(30), default="operational", nullable=False, index=True)  # operational, maintenance, faulty
    last_service_date = Column(Date, nullable=True)
    next_service_date = Column(Date, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class MaintenanceRecord(Base):
    __tablename__ = "maintenance_records"

    id = Column(Integer, primary_key=True, index=True)
    equipment_id = Column(Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True)
    issue_description = Column(Text, nullable=False)
    status = Column(String(30), default="scheduled", nullable=False)  # scheduled, in_progress, resolved
    technician_name = Column(String(120), nullable=True)
    scheduled_date = Column(Date, nullable=True)
    resolution_notes = Column(Text, nullable=True)
    reported_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    resolved_at = Column(DateTime(timezone=True), nullable=True)


class BloodBankUnit(Base):
    __tablename__ = "blood_bank_inventory"

    id = Column(Integer, primary_key=True, index=True)
    blood_group = Column(String(10), unique=True, nullable=False, index=True)
    units_available = Column(Integer, default=10, nullable=False)
    reorder_threshold = Column(Integer, default=5, nullable=False)
    last_updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class BloodDonationRecord(Base):
    __tablename__ = "blood_donations"

    id = Column(Integer, primary_key=True, index=True)
    unit_code = Column(String(30), unique=True, nullable=False, index=True)
    blood_group = Column(String(10), nullable=False, index=True)
    donor_name = Column(String(120), nullable=False)
    donor_phone = Column(String(20), nullable=False)
    units = Column(Integer, default=1, nullable=False)
    expiry_date = Column(Date, nullable=False)
    cross_match_patient_id = Column(Integer, ForeignKey("patients.id", ondelete="SET NULL"), nullable=True)
    cross_match_status = Column(String(30), default="available", nullable=False)  # available, cross_matched, issued
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class OperationTheatreBooking(Base):
    __tablename__ = "operation_theatre_bookings"

    id = Column(Integer, primary_key=True, index=True)
    ot_room = Column(String(40), nullable=False)  # OT-1, OT-2, Cardiac-OT
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    lead_doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="SET NULL"), nullable=True)
    procedure_name = Column(String(180), nullable=False)
    scheduled_start = Column(DateTime(timezone=True), nullable=False)
    duration_minutes = Column(Integer, default=90, nullable=False)
    status = Column(String(30), default="scheduled", nullable=False)  # scheduled, in_progress, completed, cancelled
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class ProcurementOrder(Base):
    __tablename__ = "procurement_orders"

    id = Column(Integer, primary_key=True, index=True)
    po_number = Column(String(30), unique=True, nullable=False, index=True)
    supplier_name = Column(String(150), nullable=False)
    vendor_phone = Column(String(20), nullable=True)
    vendor_email = Column(String(150), nullable=True)
    item_category = Column(String(60), nullable=False)  # Medicine, Equipment, Consumables
    item_summary = Column(Text, nullable=False)
    estimated_cost = Column(Numeric(12, 2), default=0.00, nullable=False)
    received_quantity = Column(Integer, default=0, nullable=False)
    status = Column(String(30), default="requested", nullable=False)  # requested, approved, ordered, received
    requested_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class FollowUpAppointment(Base):
    __tablename__ = "follow_up_appointments"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    visit_id = Column(Integer, ForeignKey("visits.id", ondelete="SET NULL"), nullable=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="SET NULL"), nullable=True)
    follow_up_date = Column(Date, nullable=False, index=True)
    notes = Column(Text, nullable=True)
    status = Column(String(30), default="scheduled", nullable=False)  # scheduled, completed, missed
    reminder_sent = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class PatientFeedback(Base):
    __tablename__ = "patient_feedback"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    visit_id = Column(Integer, ForeignKey("visits.id", ondelete="SET NULL"), nullable=True)
    rating = Column(Integer, nullable=False)  # 1-5
    comments = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class PatientComplaint(Base):
    __tablename__ = "patient_complaints"

    id = Column(Integer, primary_key=True, index=True)
    complaint_code = Column(String(30), unique=True, nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="SET NULL"), nullable=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    subject = Column(String(180), nullable=False)
    description = Column(Text, nullable=False)
    severity = Column(String(20), default="normal", nullable=False)
    status = Column(String(30), default="open", nullable=False)  # open, in_review, escalated, resolved
    assigned_to_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    sla_due_at = Column(DateTime(timezone=True), nullable=True)
    escalated = Column(Boolean, default=False, nullable=False)
    resolution_notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class ResourceEvent(Base):
    __tablename__ = "resource_events"

    id = Column(Integer, primary_key=True, index=True)
    event_type = Column(String(60), nullable=False)  # doctor_unavailable, icu_full, equipment_faulty, staff_shortage
    severity = Column(String(20), default="warning", nullable=False)
    description = Column(Text, nullable=False)
    resolved = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
