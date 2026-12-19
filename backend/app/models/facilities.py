from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from app.database.connection import Base


def utcnow():
    return datetime.now(timezone.utc)


class Ward(Base):
    __tablename__ = "wards"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(20), unique=True, nullable=False, index=True)
    name = Column(String(120), nullable=False)
    ward_type = Column(String(40), nullable=False)  # ICU, Emergency, General, Surgical, Pediatric, Maternity
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    floor = Column(String(30), nullable=True)
    total_capacity = Column(Integer, default=10, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    department = relationship("Department", back_populates="wards")
    beds = relationship("Bed", back_populates="ward")


class Bed(Base):
    __tablename__ = "beds"

    id = Column(Integer, primary_key=True, index=True)
    bed_number = Column(String(30), unique=True, nullable=False, index=True)
    ward_id = Column(Integer, ForeignKey("wards.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(30), default="available", nullable=False, index=True)  # available, occupied, cleaning, maintenance
    bed_type = Column(String(40), default="standard", nullable=False)  # standard, icu_monitored, isolation
    cleaning_status = Column(String(30), default="clean", nullable=False)  # clean, cleaning_required
    cleaned_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    cleaned_at = Column(DateTime(timezone=True), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    ward = relationship("Ward", back_populates="beds")
    allocations = relationship("BedAllocation", back_populates="bed")


class BedAllocation(Base):
    __tablename__ = "bed_allocations"

    id = Column(Integer, primary_key=True, index=True)
    bed_id = Column(Integer, ForeignKey("beds.id", ondelete="CASCADE"), nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    visit_id = Column(Integer, ForeignKey("visits.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(30), default="active", nullable=False, index=True)  # active, released
    allocated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    allocated_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    released_at = Column(DateTime(timezone=True), nullable=True)
    notes = Column(Text, nullable=True)

    bed = relationship("Bed", back_populates="allocations")


class Ambulance(Base):
    __tablename__ = "ambulances"

    id = Column(Integer, primary_key=True, index=True)
    vehicle_number = Column(String(40), unique=True, nullable=False, index=True)
    ambulance_type = Column(String(40), default="ALS", nullable=False)  # ALS, BLS, Patient Transport
    driver_name = Column(String(120), nullable=False)
    driver_phone = Column(String(30), nullable=False)
    availability_status = Column(String(30), default="available", nullable=False, index=True)  # available, dispatched, maintenance
    current_location = Column(String(150), nullable=True)
    latitude = Column(String(30), nullable=True)
    longitude = Column(String(30), nullable=True)
    eta_minutes = Column(Integer, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    requests = relationship("AmbulanceRequest", back_populates="ambulance")


class AmbulanceRequest(Base):
    __tablename__ = "ambulance_requests"

    id = Column(Integer, primary_key=True, index=True)
    request_code = Column(String(30), unique=True, nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="SET NULL"), nullable=True)
    ambulance_id = Column(Integer, ForeignKey("ambulances.id", ondelete="SET NULL"), nullable=True, index=True)
    pickup_location = Column(Text, nullable=False)
    destination = Column(Text, default="MEDIOPS Emergency Bay", nullable=False)
    priority = Column(String(30), default="urgent", nullable=False)  # emergency, urgent, standard
    status = Column(String(30), default="requested", nullable=False, index=True)  # requested, dispatched, completed, cancelled
    requested_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    requested_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    notes = Column(Text, nullable=True)

    ambulance = relationship("Ambulance", back_populates="requests")
