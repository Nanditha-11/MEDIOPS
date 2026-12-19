from datetime import datetime, timezone
from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import relationship
from app.database.connection import Base


def utcnow():
    return datetime.now(timezone.utc)


class DiagnosticOrder(Base):
    __tablename__ = "diagnostic_orders"

    id = Column(Integer, primary_key=True, index=True)
    order_code = Column(String(30), unique=True, nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    visit_id = Column(Integer, ForeignKey("visits.id", ondelete="SET NULL"), nullable=True)
    ordered_by_doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="SET NULL"), nullable=True)
    assigned_technician_id = Column(Integer, ForeignKey("staff.id", ondelete="SET NULL"), nullable=True, index=True)
    equipment_id = Column(Integer, ForeignKey("equipment.id", ondelete="SET NULL"), nullable=True, index=True)
    scheduled_slot = Column(DateTime(timezone=True), nullable=True)
    test_name = Column(String(150), nullable=False)
    test_category = Column(String(80), nullable=False)  # Hematology, Biochemistry, Radiology, Microbiology
    priority = Column(String(30), default="normal", nullable=False)  # emergency, urgent, normal
    status = Column(String(30), default="pending", nullable=False, index=True)  # pending, processing, completed, delayed
    notes = Column(Text, nullable=True)
    due_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    results = relationship("DiagnosticResult", back_populates="order")


class DiagnosticResult(Base):
    __tablename__ = "diagnostic_results"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("diagnostic_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    result_summary = Column(Text, nullable=False)
    findings = Column(Text, nullable=True)
    report_reference = Column(String(255), nullable=True)
    report_status = Column(String(30), default="pending", nullable=False, index=True)  # pending, report_uploaded, under_doctor_review, verified, released
    report_file_name = Column(String(255), nullable=True)
    report_file_path = Column(String(500), nullable=True)
    report_mime_type = Column(String(100), nullable=True)
    uploaded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    uploaded_at = Column(DateTime(timezone=True), nullable=True)
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    recorded_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    verified_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    verified_at = Column(DateTime(timezone=True), nullable=True)
    released_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    released_at = Column(DateTime(timezone=True), nullable=True)

    order = relationship("DiagnosticOrder", back_populates="results")


class Medicine(Base):
    __tablename__ = "medicines"

    id = Column(Integer, primary_key=True, index=True)
    medicine_code = Column(String(30), unique=True, nullable=False, index=True)
    name = Column(String(150), nullable=False, index=True)
    category = Column(String(80), nullable=False)  # Antibiotic, Analgesic, Cardiac, IV Fluid, Emergency
    unit = Column(String(30), default="units", nullable=False)
    reorder_level = Column(Integer, default=50, nullable=False)
    unit_price = Column(Numeric(10, 2), default=10.00, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    batches = relationship("MedicineBatch", back_populates="medicine")


class MedicineBatch(Base):
    __tablename__ = "medicine_batches"

    id = Column(Integer, primary_key=True, index=True)
    medicine_id = Column(Integer, ForeignKey("medicines.id", ondelete="CASCADE"), nullable=False, index=True)
    batch_number = Column(String(60), nullable=False, index=True)
    quantity = Column(Integer, nullable=False, default=0)
    expiry_date = Column(Date, nullable=False, index=True)
    supplier_name = Column(String(150), nullable=False)
    received_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    medicine = relationship("Medicine", back_populates="batches")
    transactions = relationship("PharmacyTransaction", back_populates="batch")


class PharmacyTransaction(Base):
    __tablename__ = "pharmacy_transactions"

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, ForeignKey("medicine_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    transaction_type = Column(String(20), nullable=False)  # stock_in, stock_out
    quantity = Column(Integer, nullable=False)
    reference_note = Column(Text, nullable=True)
    performed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    batch = relationship("MedicineBatch", back_populates="transactions")


class BillingRecord(Base):
    __tablename__ = "billing_records"

    id = Column(Integer, primary_key=True, index=True)
    bill_number = Column(String(40), unique=True, nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    visit_id = Column(Integer, ForeignKey("visits.id", ondelete="SET NULL"), nullable=True)
    line_items_json = Column(Text, nullable=False)  # JSON list of {description, quantity, unit_price, amount}
    subtotal = Column(Numeric(12, 2), nullable=False)
    tax_amount = Column(Numeric(12, 2), default=0.00, nullable=False)
    insurance_covered = Column(Numeric(12, 2), default=0.00, nullable=False)
    total_amount = Column(Numeric(12, 2), nullable=False)
    amount_paid = Column(Numeric(12, 2), default=0.00, nullable=False)
    balance_due = Column(Numeric(12, 2), default=0.00, nullable=False)
    payment_status = Column(String(30), default="unpaid", nullable=False, index=True)  # unpaid, partially_paid, paid
    insurance_provider = Column(String(120), nullable=True)
    insurance_claim_id = Column(String(80), nullable=True)
    insurance_claim_status = Column(String(30), default="not_applicable", nullable=False)  # not_applicable, submitted, under_review, approved, rejected
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    paid_at = Column(DateTime(timezone=True), nullable=True)

    patient = relationship("Patient", back_populates="billing_records")
    payments = relationship("BillingPayment", back_populates="bill", cascade="all, delete-orphan", order_by="BillingPayment.paid_at.asc()")


class BillingPayment(Base):
    __tablename__ = "billing_payments"

    id = Column(Integer, primary_key=True, index=True)
    billing_record_id = Column(Integer, ForeignKey("billing_records.id", ondelete="CASCADE"), nullable=False, index=True)
    amount = Column(Numeric(12, 2), nullable=False)
    payment_mode = Column(String(30), nullable=False)  # UPI, Cash, Card, Bank Transfer
    payment_reference = Column(String(100), nullable=False)
    transaction_type = Column(String(20), default="payment", nullable=False)
    status = Column(String(30), default="completed", nullable=False)
    recorded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    paid_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    bill = relationship("BillingRecord", back_populates="payments")
