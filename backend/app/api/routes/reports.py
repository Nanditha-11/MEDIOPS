import csv
import io
from datetime import date, datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.permissions import RoleName, require_roles
from app.database.connection import get_db
from app.models import (
    Appointment, Bed, BillingRecord, Department, DiagnosticOrder, Doctor,
    Medicine, Patient, Staff, Ward,
)
from app.models.auth import User

router = APIRouter(prefix="/reports", tags=["Reports & Analytics"])


@router.get("/summary")
def get_analytics_report(
    department_id: Optional[int] = Query(None),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    _user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER, RoleName.PHARMACIST)),
    db: Session = Depends(get_db),
):
    patients_q = db.query(Patient).filter(Patient.is_archived.is_(False))
    appts_q = db.query(Appointment)
    doctors_q = db.query(Doctor).filter(Doctor.is_active.is_(True))
    beds_q = db.query(Bed)
    orders_q = db.query(DiagnosticOrder)
    bills_q = db.query(BillingRecord)
    staff_q = db.query(Staff).filter(Staff.is_active.is_(True))

    if department_id:
        appts_q = appts_q.filter(Appointment.department_id == department_id)
        doctors_q = doctors_q.filter(Doctor.department_id == department_id)
        ward_ids = [w.id for w in db.query(Ward).filter(Ward.department_id == department_id).all()]
        beds_q = beds_q.filter(Bed.ward_id.in_(ward_ids)) if ward_ids else beds_q.filter(Bed.id == -1)
        staff_q = staff_q.filter(Staff.department_id == department_id)

    if start_date:
        sdt = datetime.combine(start_date, datetime.min.time()).replace(tzinfo=timezone.utc)
        patients_q = patients_q.filter(Patient.created_at >= sdt)
        appts_q = appts_q.filter(Appointment.scheduled_at >= sdt)
        orders_q = orders_q.filter(DiagnosticOrder.created_at >= sdt)
        bills_q = bills_q.filter(BillingRecord.created_at >= sdt)

    if end_date:
        edt = datetime.combine(end_date, datetime.max.time()).replace(tzinfo=timezone.utc)
        patients_q = patients_q.filter(Patient.created_at <= edt)
        appts_q = appts_q.filter(Appointment.scheduled_at <= edt)
        orders_q = orders_q.filter(DiagnosticOrder.created_at <= edt)
        bills_q = bills_q.filter(BillingRecord.created_at <= edt)

    beds = beds_q.all()
    appts = appts_q.all()
    doctors = doctors_q.all()
    orders = orders_q.all()
    bills = bills_q.all()
    staff = staff_q.all()
    medicines = db.query(Medicine).all()
    today = date.today()

    return {
        "patient_registrations": {
            "total": patients_q.count(),
            "synthetic_demo_count": patients_q.filter(Patient.is_synthetic_demo.is_(True)).count(),
        },
        "appointments": {
            "total": len(appts),
            "scheduled": sum(1 for a in appts if a.status == "scheduled"),
            "completed": sum(1 for a in appts if a.status == "completed"),
            "cancelled": sum(1 for a in appts if a.status == "cancelled"),
        },
        "bed_occupancy": {
            "total": len(beds),
            "available": sum(1 for b in beds if b.status == "available"),
            "occupied": sum(1 for b in beds if b.status == "occupied"),
            "maintenance": sum(1 for b in beds if b.status == "maintenance"),
            "occupancy_rate_percent": round((sum(1 for b in beds if b.status == "occupied") / len(beds)) * 100, 1) if beds else 0.0,
        },
        "doctor_availability": {
            "total": len(doctors),
            "available": sum(1 for d in doctors if d.availability_status == "available"),
            "busy": sum(1 for d in doctors if d.availability_status == "busy"),
            "off_duty": sum(1 for d in doctors if d.availability_status == "off_duty"),
        },
        "pharmacy_inventory": {
            "total_medicines": len(medicines),
            "low_stock_count": sum(
                1 for m in medicines if sum(b.quantity for b in m.batches if b.expiry_date >= today) <= m.reorder_level
            ),
        },
        "diagnostics": {
            "total": len(orders),
            "pending": sum(1 for o in orders if o.status == "pending"),
            "processing": sum(1 for o in orders if o.status == "processing"),
            "completed": sum(1 for o in orders if o.status == "completed"),
            "delayed": sum(1 for o in orders if o.status == "delayed"),
        },
        "billing": {
            "total_bills": len(bills),
            "total_billed": round(sum(float(b.total_amount) for b in bills), 2),
            "insurance_covered": round(sum(float(b.insurance_covered) for b in bills), 2),
            "paid_count": sum(1 for b in bills if b.payment_status == "paid"),
        },
        "staff_availability": {
            "total": len(staff),
            "on_duty": sum(1 for s in staff if s.availability_status == "on_duty"),
            "off_duty": sum(1 for s in staff if s.availability_status != "on_duty"),
        },
        "departments": [{"id": d.id, "name": d.name} for d in db.query(Department).all()],
    }


@router.get("/export/{report_type}")
def export_report_csv(
    report_type: str,
    _user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER, RoleName.PHARMACIST)),
    db: Session = Depends(get_db),
):
    buf = io.StringIO()
    writer = csv.writer(buf)

    if report_type == "patients":
        writer.writerow(["Patient Code", "Full Name", "Age", "Gender", "Contact", "Insurance", "Demo Record"])
        for p in db.query(Patient).all():
            writer.writerow([p.patient_code, p.full_name, p.age, p.gender, p.contact_number, p.insurance_provider or "", p.is_synthetic_demo])
    elif report_type == "beds":
        writer.writerow(["Bed Number", "Ward", "Type", "Status", "Cleaning Status"])
        for b in db.query(Bed).all():
            writer.writerow([b.bed_number, b.ward.name if b.ward else "", b.bed_type, b.status, getattr(b, "cleaning_status", "clean")])
    elif report_type == "pharmacy":
        writer.writerow(["Medicine Code", "Name", "Category", "Reorder Level", "Unit Price"])
        for m in db.query(Medicine).all():
            writer.writerow([m.medicine_code, m.name, m.category, m.reorder_level, float(m.unit_price)])
    elif report_type == "billing":
        writer.writerow(["Bill Number", "Patient ID", "Subtotal", "Tax", "Insurance Covered", "Net Total", "Status", "Claim Status"])
        for b in db.query(BillingRecord).all():
            writer.writerow([b.bill_number, b.patient_id, float(b.subtotal), float(b.tax_amount), float(b.insurance_covered), float(b.total_amount), b.payment_status, getattr(b, "insurance_claim_status", "not_applicable")])
    elif report_type == "diagnostics":
        writer.writerow(["Order Code", "Patient ID", "Test Name", "Category", "Priority", "Status"])
        for o in db.query(DiagnosticOrder).all():
            writer.writerow([o.order_code, o.patient_id, o.test_name, o.test_category, o.priority, o.status])
    elif report_type == "staff":
        writer.writerow(["Staff Code", "Full Name", "Designation", "Availability", "Phone"])
        for s in db.query(Staff).all():
            writer.writerow([s.staff_code, s.full_name, s.designation, s.availability_status, s.phone or ""])
    else:
        raise HTTPException(status_code=400, detail="Unsupported report type.")

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=mediops_{report_type}_report.csv"},
    )
