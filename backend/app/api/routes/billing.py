from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import json
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.permissions import RoleName, get_user_role_name, require_roles
from app.database.connection import get_db
from app.models import BedAllocation, BillingPayment, BillingRecord, DoctorAssignment, Patient, Visit
from app.models.auth import User
from app.services.notification_service import create_patient_notification
from app.utils.audit import log_audit

router = APIRouter(prefix="/billing", tags=["Billing & Insurance"])
TWO_DP = Decimal("0.01")


def _money(val: Any) -> Decimal:
    if val is None or val == "":
        return Decimal("0.00")
    return Decimal(str(val)).quantize(TWO_DP, rounding=ROUND_HALF_UP)


def serialize_bill(db: Session, b: BillingRecord) -> Dict[str, Any]:
    patient = db.query(Patient).filter(Patient.id == b.patient_id).first()
    try:
        items = json.loads(b.line_items_json)
    except Exception:
        items = []

    payments = (
        db.query(BillingPayment)
        .filter(BillingPayment.billing_record_id == b.id)
        .order_by(BillingPayment.paid_at.asc(), BillingPayment.id.asc())
        .all()
    )

    total = _money(b.total_amount)
    if payments:
        paid = sum((_money(p.amount) for p in payments), Decimal("0.00"))
    elif b.payment_status == "paid":
        paid = total
    else:
        paid = _money(getattr(b, "amount_paid", 0))

    due = max(Decimal("0.00"), (total - paid).quantize(TWO_DP, rounding=ROUND_HALF_UP))
    if due == Decimal("0.00") and (total == Decimal("0.00") or paid > Decimal("0.00") or b.payment_status == "paid"):
        status = "paid"
    elif paid > Decimal("0.00"):
        status = "partially_paid"
    else:
        status = "unpaid"

    return {
        "id": b.id,
        "bill_number": b.bill_number,
        "patient_id": b.patient_id,
        "patient_name": patient.full_name if patient else "",
        "patient_code": patient.patient_code if patient else "",
        "visit_id": b.visit_id,
        "line_items": items,
        "subtotal": float(_money(b.subtotal)),
        "tax_amount": float(_money(b.tax_amount)),
        "insurance_covered": float(_money(b.insurance_covered)),
        "total_amount": float(total),
        "amount_paid": float(paid),
        "balance_due": float(due),
        "payment_status": status,
        "payments": [
            {
                "id": p.id,
                "amount": float(_money(p.amount)),
                "payment_mode": p.payment_mode,
                "payment_reference": p.payment_reference,
                "paid_at": p.paid_at.isoformat() if p.paid_at else None,
            }
            for p in payments
        ],
        "insurance_provider": b.insurance_provider,
        "insurance_claim_id": b.insurance_claim_id,
        "insurance_claim_status": getattr(b, "insurance_claim_status", "not_applicable"),
        "created_at": b.created_at.isoformat() if b.created_at else None,
        "paid_at": b.paid_at.isoformat() if b.paid_at else None,
    }


def _recompute_bill(db: Session, b: BillingRecord) -> None:
    payments = (
        db.query(BillingPayment)
        .filter(BillingPayment.billing_record_id == b.id)
        .order_by(BillingPayment.paid_at.asc())
        .all()
    )
    total = _money(b.total_amount)
    paid = sum((_money(p.amount) for p in payments), Decimal("0.00"))
    due = max(Decimal("0.00"), (total - paid).quantize(TWO_DP, rounding=ROUND_HALF_UP))
    b.amount_paid = paid
    b.balance_due = due
    if due == Decimal("0.00") and (total == Decimal("0.00") or paid > Decimal("0.00")):
        b.payment_status = "paid"
        b.paid_at = payments[-1].paid_at if payments else (b.paid_at or datetime.now(timezone.utc))
    elif paid > Decimal("0.00"):
        b.payment_status = "partially_paid"
    else:
        b.payment_status = "unpaid"


class LineItemInput(BaseModel):
    description: str = Field(..., min_length=2)
    quantity: int = Field(..., ge=1, le=500)
    unit_price: float = Field(..., ge=0)


class BillCreate(BaseModel):
    patient_id: int
    visit_id: Optional[int] = None
    line_items: List[LineItemInput] = Field(..., min_length=1)
    tax_rate_percent: float = Field(5.0, ge=0, le=30)
    insurance_covered: float = Field(0.0, ge=0)
    insurance_provider: Optional[str] = None
    insurance_claim_id: Optional[str] = None


class PayBillRequest(BaseModel):
    payment_option: str = Field("total", pattern="^(partial|total)$")
    amount: Optional[float] = Field(None, gt=0)
    payment_mode: str = Field("UPI", pattern="^(UPI|Cash|Card|Bank Transfer)$")
    transaction_reference: Optional[str] = None


class PaymentStatusUpdate(BaseModel):
    payment_status: str = Field(..., pattern="^(unpaid|partial|partially_paid|paid)$")
    amount: Optional[float] = Field(None, gt=0)
    payment_mode: Optional[str] = "Cash"
    transaction_reference: Optional[str] = None


class InsuranceClaimUpdate(BaseModel):
    insurance_claim_status: str = Field(..., pattern="^(not_applicable|submitted|under_review|approved|rejected)$")
    insurance_claim_id: Optional[str] = None


@router.get("")
def list_bills(
    _user: User = Depends(require_roles(RoleName.ADMIN, RoleName.RECEPTIONIST, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    rows = db.query(BillingRecord).order_by(BillingRecord.created_at.desc()).all()
    return [serialize_bill(db, b) for b in rows]


@router.post("")
def create_bill(
    payload: BillCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.RECEPTIONIST)),
    db: Session = Depends(get_db),
):
    patient = db.query(Patient).filter(Patient.id == payload.patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")

    computed_items = []
    subtotal_dec = Decimal("0.00")
    for item in payload.line_items:
        unit = _money(item.unit_price)
        amt = (unit * int(item.quantity)).quantize(TWO_DP, rounding=ROUND_HALF_UP)
        subtotal_dec += amt
        computed_items.append({
            "description": item.description,
            "quantity": item.quantity,
            "unit_price": float(unit),
            "amount": float(amt),
        })

    tax_dec = (subtotal_dec * Decimal(str(payload.tax_rate_percent)) / Decimal("100")).quantize(TWO_DP, rounding=ROUND_HALF_UP)
    gross_dec = (subtotal_dec + tax_dec).quantize(TWO_DP, rounding=ROUND_HALF_UP)
    ins_dec = _money(payload.insurance_covered)
    if ins_dec > gross_dec:
        raise HTTPException(status_code=400, detail="Insurance coverage cannot exceed gross bill amount.")
    net_dec = (gross_dec - ins_dec).quantize(TWO_DP, rounding=ROUND_HALF_UP)

    count = db.query(BillingRecord).count() + 1
    yr = datetime.now(timezone.utc).year
    bill_number = f"BILL-{yr}-{count:03d}"
    while db.query(BillingRecord).filter(BillingRecord.bill_number == bill_number).first():
        count += 1
        bill_number = f"BILL-{yr}-{count:03d}"

    bill = BillingRecord(
        bill_number=bill_number,
        patient_id=patient.id,
        visit_id=payload.visit_id,
        line_items_json=json.dumps(computed_items),
        subtotal=subtotal_dec,
        tax_amount=tax_dec,
        insurance_covered=ins_dec,
        total_amount=net_dec,
        amount_paid=Decimal("0.00"),
        balance_due=net_dec,
        payment_status="paid" if net_dec == Decimal("0.00") else "unpaid",
        insurance_provider=payload.insurance_provider or patient.insurance_provider,
        insurance_claim_id=payload.insurance_claim_id,
        insurance_claim_status="submitted" if payload.insurance_claim_id else "not_applicable",
        created_by_id=user.id,
    )
    db.add(bill)
    db.flush()
    create_patient_notification(
        db,
        patient_id=patient.id,
        notification_type="Billing",
        title=f"New Hospital Invoice: {bill_number}",
        message=f"Invoice {bill_number} for Rs. {float(net_dec):.2f} has been generated (Due: Rs. {float(net_dec):.2f}).",
        created_by=user.id,
        source_module="billing",
        reference_id=f"{bill_number}-created",
    )
    log_audit(db, user, "BILL_CREATED", "BillingRecord", bill_number, f"Net total={net_dec} for {patient.full_name}")
    db.commit()
    db.refresh(bill)
    return {"id": bill.id, "bill_number": bill_number, "total_amount": float(net_dec), "message": "Bill generated."}


@router.get("/{bill_id}")
def get_bill_detail(
    bill_id: int,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.RECEPTIONIST, RoleName.HOSPITAL_MANAGER, RoleName.PATIENT)),
    db: Session = Depends(get_db),
):
    bill = db.query(BillingRecord).filter(BillingRecord.id == bill_id).first()
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found.")
    if get_user_role_name(user) == RoleName.PATIENT:
        own = db.query(Patient).filter(Patient.user_id == user.id).first()
        if not own or own.id != bill.patient_id:
            raise HTTPException(status_code=403, detail="Patients can only view their own hospital bills.")

    patient = db.query(Patient).filter(Patient.id == bill.patient_id).first()
    visit = None
    if bill.visit_id:
        visit = db.query(Visit).filter(Visit.id == bill.visit_id).first()
    elif patient:
        visit = db.query(Visit).filter(Visit.patient_id == patient.id).order_by(Visit.admitted_at.desc()).first()

    treating_doc = None
    room_bed = None
    if visit:
        assign = db.query(DoctorAssignment).filter(DoctorAssignment.visit_id == visit.id).order_by(DoctorAssignment.assigned_at.desc()).first()
        treating_doc = assign.doctor if assign else None
        bed_alloc = db.query(BedAllocation).filter(BedAllocation.visit_id == visit.id).order_by(BedAllocation.allocated_at.desc()).first()
        if bed_alloc and bed_alloc.bed:
            w = bed_alloc.bed.ward.name if bed_alloc.bed.ward else ""
            room_bed = f"{w} / {bed_alloc.bed.bed_number}" if w else bed_alloc.bed.bed_number

    return {
        "bill": serialize_bill(db, bill),
        "patient": {
            "patient_code": patient.patient_code if patient else "",
            "full_name": patient.full_name if patient else "",
            "age": patient.age if patient else None,
            "gender": patient.gender if patient else "",
            "contact_number": patient.contact_number if patient else "",
            "address": patient.address if patient else "",
        },
        "admission": {
            "visit_code": visit.visit_code if visit else None,
            "department": visit.department.name if (visit and visit.department) else None,
            "treating_doctor": treating_doc.full_name if treating_doc else None,
            "room_bed": room_bed,
            "admitted_at": visit.admitted_at.isoformat() if (visit and visit.admitted_at) else None,
            "discharged_at": visit.discharged_at.isoformat() if (visit and visit.discharged_at) else None,
        },
    }


@router.post("/{bill_id}/pay")
def pay_bill(
    bill_id: int,
    payload: PayBillRequest,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.RECEPTIONIST, RoleName.PATIENT)),
    db: Session = Depends(get_db),
):
    bill = db.query(BillingRecord).filter(BillingRecord.id == bill_id).first()
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found.")

    role = get_user_role_name(user)
    if role == RoleName.PATIENT:
        own = db.query(Patient).filter(Patient.user_id == user.id).first()
        if not own or own.id != bill.patient_id:
            raise HTTPException(status_code=403, detail="Patients can only pay their own hospital bills.")
        if payload.payment_mode != "UPI":
            raise HTTPException(status_code=400, detail="Online patient portal payments must use UPI QR.")

    current = serialize_bill(db, bill)
    due_before = _money(current["balance_due"])
    if due_before <= Decimal("0.00"):
        raise HTTPException(status_code=400, detail="This bill is already fully paid.")

    if payload.payment_option == "total":
        pay_amt = due_before
    else:
        if payload.amount is None:
            raise HTTPException(status_code=400, detail="Please enter the partial amount to pay.")
        pay_amt = _money(payload.amount)
        if pay_amt <= Decimal("0.00"):
            raise HTTPException(status_code=400, detail="Payment amount must be greater than zero.")
        if pay_amt > due_before:
            raise HTTPException(status_code=400, detail=f"Amount cannot exceed balance due (Rs. {float(due_before):.2f}).")

    seq = len(current["payments"]) + 1
    ref = (payload.transaction_reference or "").strip() or f"{payload.payment_mode[:3].upper()}-{bill.bill_number}-{seq:02d}"
    tx = BillingPayment(
        billing_record_id=bill.id,
        amount=pay_amt,
        payment_mode=payload.payment_mode,
        payment_reference=ref,
        transaction_type="payment",
        status="completed",
        recorded_by_id=user.id,
    )
    db.add(tx)
    db.flush()
    _recompute_bill(db, bill)

    updated = serialize_bill(db, bill)
    status_label = "Paid" if updated["payment_status"] == "paid" else "Partially Paid"
    create_patient_notification(
        db,
        patient_id=bill.patient_id,
        notification_type="Billing",
        title=f"Payment Received ({status_label}): {bill.bill_number}",
        message=(
            f"Received Rs. {float(pay_amt):.2f} via {payload.payment_mode} (Ref: {ref}). "
            f"Amount Paid: Rs. {updated['amount_paid']:.2f}, Balance Due: Rs. {updated['balance_due']:.2f}."
        ),
        created_by=user.id,
        source_module="billing",
        reference_id=f"{bill.bill_number}-pay-{tx.id}",
    )
    log_audit(
        db,
        user,
        "BILL_PAYMENT_RECORDED",
        "BillingRecord",
        bill.bill_number,
        f"Paid={pay_amt} via {payload.payment_mode} ({updated['payment_status']}, Due={updated['balance_due']})",
    )
    db.commit()
    return {"message": f"Payment of Rs. {float(pay_amt):.2f} recorded ({status_label}).", "bill": serialize_bill(db, bill)}


@router.patch("/{bill_id}/payment")
def update_payment_status(
    bill_id: int,
    payload: PaymentStatusUpdate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.RECEPTIONIST)),
    db: Session = Depends(get_db),
):
    bill = db.query(BillingRecord).filter(BillingRecord.id == bill_id).first()
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found.")

    target = "partially_paid" if payload.payment_status == "partial" else payload.payment_status
    if target in {"paid", "partially_paid"}:
        current = serialize_bill(db, bill)
        due = _money(current["balance_due"])
        pay_amt = _money(payload.amount) if payload.amount is not None else due
        if pay_amt > Decimal("0.00") and due > Decimal("0.00"):
            pay_amt = min(pay_amt, due)
            seq = len(current["payments"]) + 1
            mode = payload.payment_mode or "Cash"
            ref = (payload.transaction_reference or "").strip() or f"{mode[:3].upper()}-{bill.bill_number}-{seq:02d}"
            db.add(
                BillingPayment(
                    billing_record_id=bill.id,
                    amount=pay_amt,
                    payment_mode=mode,
                    payment_reference=ref,
                    transaction_type="payment",
                    status="completed",
                    recorded_by_id=user.id,
                )
            )
            db.flush()
        _recompute_bill(db, bill)
    else:
        bill.payment_status = "unpaid"

    create_patient_notification(
        db,
        patient_id=bill.patient_id,
        notification_type="Billing",
        title=f"Billing Payment Updated: {bill.bill_number}",
        message=f"Payment status for invoice {bill.bill_number} (Rs. {float(bill.total_amount):.2f}) is now '{bill.payment_status}'.",
        created_by=user.id,
        source_module="billing",
        reference_id=f"{bill.bill_number}-{bill.payment_status}",
    )
    log_audit(db, user, "BILL_PAYMENT_UPDATED", "BillingRecord", bill.bill_number, f"Status={bill.payment_status}")
    db.commit()
    return {"message": f"Bill marked {bill.payment_status}.", "bill": serialize_bill(db, bill)}


@router.patch("/{bill_id}/insurance-claim")
def update_insurance_claim(
    bill_id: int,
    payload: InsuranceClaimUpdate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.RECEPTIONIST, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    bill = db.query(BillingRecord).filter(BillingRecord.id == bill_id).first()
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found.")
    bill.insurance_claim_status = payload.insurance_claim_status
    if payload.insurance_claim_id is not None:
        bill.insurance_claim_id = payload.insurance_claim_id
    create_patient_notification(
        db,
        patient_id=bill.patient_id,
        notification_type="Billing",
        title=f"Insurance Claim Update: {bill.bill_number}",
        message=f"Insurance claim status for {bill.bill_number} is now '{payload.insurance_claim_status}'.",
        created_by=user.id,
        source_module="billing_claim",
        reference_id=f"{bill.bill_number}-{payload.insurance_claim_status}",
    )
    log_audit(db, user, "BILL_INSURANCE_UPDATED", "BillingRecord", bill.bill_number, f"ClaimStatus={payload.insurance_claim_status}")
    db.commit()
    return {"message": f"Insurance claim marked {payload.insurance_claim_status}."}
