from datetime import date, datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.permissions import RoleName, require_roles
from app.database.connection import get_db
from app.models import Medicine, MedicineBatch, PharmacyTransaction
from app.models.auth import User
from app.utils.audit import create_notification, log_audit

router = APIRouter(prefix="/pharmacy", tags=["Pharmacy & Inventory"])


class MedicineCreate(BaseModel):
    name: str = Field(..., min_length=2)
    category: str = Field(..., min_length=2)
    unit: str = "units"
    reorder_level: int = Field(30, ge=1)
    unit_price: float = Field(10.0, ge=0)


class BatchCreate(BaseModel):
    medicine_id: int
    batch_number: str = Field(..., min_length=2)
    quantity: int = Field(..., ge=1)
    expiry_date: date
    supplier_name: str = Field(..., min_length=2)


class StockTransactionCreate(BaseModel):
    batch_id: int
    transaction_type: str = Field(..., pattern="^(stock_in|stock_out)$")
    quantity: int = Field(..., ge=1)
    reference_note: Optional[str] = None


@router.get("")
def list_inventory(
    _user: User = Depends(
        require_roles(RoleName.ADMIN, RoleName.PHARMACIST, RoleName.HOSPITAL_MANAGER, RoleName.DOCTOR, RoleName.NURSE)
    ),
    db: Session = Depends(get_db),
):
    today = date.today()
    near_cutoff = today + timedelta(days=45)
    medicines = db.query(Medicine).order_by(Medicine.name.asc()).all()

    catalogue = []
    alerts = []
    for med in medicines:
        usable_qty = sum(b.quantity for b in med.batches if b.expiry_date >= today)
        is_low_stock = usable_qty <= med.reorder_level
        batch_list = []
        for b in med.batches:
            exp_status = "expired" if b.expiry_date < today else ("near_expiry" if b.expiry_date <= near_cutoff else "normal")
            if b.quantity > 0 and exp_status in {"expired", "near_expiry"}:
                alerts.append({
                    "medicine_name": med.name,
                    "batch_number": b.batch_number,
                    "quantity": b.quantity,
                    "expiry_date": str(b.expiry_date),
                    "alert_type": exp_status,
                })
            batch_list.append({
                "id": b.id,
                "batch_number": b.batch_number,
                "quantity": b.quantity,
                "expiry_date": str(b.expiry_date),
                "supplier_name": b.supplier_name,
                "expiry_status": exp_status,
            })

        if is_low_stock:
            alerts.append({
                "medicine_name": med.name,
                "batch_number": "ALL",
                "quantity": usable_qty,
                "expiry_date": "-",
                "alert_type": "low_stock",
            })

        catalogue.append({
            "id": med.id,
            "medicine_code": med.medicine_code,
            "name": med.name,
            "category": med.category,
            "unit": med.unit,
            "reorder_level": med.reorder_level,
            "unit_price": float(med.unit_price),
            "usable_quantity": usable_qty,
            "is_low_stock": is_low_stock,
            "batches": batch_list,
        })

    txns = db.query(PharmacyTransaction).order_by(PharmacyTransaction.created_at.desc()).limit(25).all()
    txn_list = [
        {
            "id": t.id,
            "medicine_name": t.batch.medicine.name if (t.batch and t.batch.medicine) else "",
            "batch_number": t.batch.batch_number if t.batch else "",
            "transaction_type": t.transaction_type,
            "quantity": t.quantity,
            "reference_note": t.reference_note,
            "created_at": t.created_at.isoformat() if t.created_at else None,
        }
        for t in txns
    ]

    return {"medicines": catalogue, "alerts": alerts, "transactions": txn_list}


@router.post("/medicines")
def add_medicine(
    payload: MedicineCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PHARMACIST)),
    db: Session = Depends(get_db),
):
    count = db.query(Medicine).count() + 1
    code = f"MED-{count:03d}"
    med = Medicine(medicine_code=code, **payload.model_dump())
    db.add(med)
    db.flush()
    log_audit(db, user, "MEDICINE_ADDED", "Medicine", code, f"Added {med.name}")
    db.commit()
    return {"id": med.id, "medicine_code": code, "message": "Medicine added to catalogue."}


@router.post("/batches")
def add_batch(
    payload: BatchCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PHARMACIST)),
    db: Session = Depends(get_db),
):
    med = db.query(Medicine).filter(Medicine.id == payload.medicine_id).first()
    if not med:
        raise HTTPException(status_code=404, detail="Medicine not found.")
    batch = MedicineBatch(**payload.model_dump())
    db.add(batch)
    db.flush()
    db.add(
        PharmacyTransaction(
            batch_id=batch.id,
            transaction_type="stock_in",
            quantity=payload.quantity,
            reference_note=f"New batch received from {payload.supplier_name}",
            performed_by_id=user.id,
        )
    )
    log_audit(db, user, "PHARMACY_BATCH_ADDED", "MedicineBatch", payload.batch_number, f"Stocked {payload.quantity} {med.unit} of {med.name}")
    db.commit()
    return {"id": batch.id, "message": "Batch added and stock-in recorded."}


@router.post("/transactions")
def record_transaction(
    payload: StockTransactionCreate,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PHARMACIST)),
    db: Session = Depends(get_db),
):
    batch = db.query(MedicineBatch).filter(MedicineBatch.id == payload.batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found.")

    if payload.transaction_type == "stock_out":
        if batch.expiry_date < date.today():
            raise HTTPException(status_code=400, detail="Cannot dispense from an expired batch.")
        if batch.quantity < payload.quantity:
            raise HTTPException(status_code=400, detail=f"Insufficient stock in batch {batch.batch_number} (available: {batch.quantity}).")
        batch.quantity -= payload.quantity
    else:
        batch.quantity += payload.quantity

    txn = PharmacyTransaction(
        batch_id=batch.id,
        transaction_type=payload.transaction_type,
        quantity=payload.quantity,
        reference_note=payload.reference_note,
        performed_by_id=user.id,
    )
    db.add(txn)

    med = batch.medicine
    usable = sum(b.quantity for b in med.batches if b.expiry_date >= date.today())
    if usable <= med.reorder_level:
        for role in (RoleName.PHARMACIST, RoleName.HOSPITAL_MANAGER):
            create_notification(
                db,
                category="pharmacy",
                severity="warning",
                title=f"Low Stock Alert: {med.name}",
                message=f"Usable stock ({usable} {med.unit}) is at or below reorder threshold ({med.reorder_level}).",
                target_role=role,
            )

    log_audit(db, user, f"PHARMACY_{payload.transaction_type.upper()}", "MedicineBatch", batch.batch_number, f"Qty={payload.quantity}")
    db.commit()
    return {"message": "Pharmacy transaction recorded."}


class BatchReconcileRequest(BaseModel):
    batch_id: int
    physical_quantity: int = Field(..., ge=0)
    reason: str = Field(..., min_length=3)


@router.post("/reconcile")
def reconcile_batch_stock(
    payload: BatchReconcileRequest,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PHARMACIST)),
    db: Session = Depends(get_db),
):
    batch = db.query(MedicineBatch).filter(MedicineBatch.id == payload.batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found.")

    ledger_sum = 0
    for t in db.query(PharmacyTransaction).filter(PharmacyTransaction.batch_id == batch.id).all():
        ledger_sum += t.quantity if t.transaction_type in {"stock_in", "reconciliation_in"} else -t.quantity

    variance = payload.physical_quantity - batch.quantity
    batch.quantity = payload.physical_quantity
    txn_type = "stock_in" if variance >= 0 else "stock_out"
    db.add(
        PharmacyTransaction(
            batch_id=batch.id,
            transaction_type=txn_type,
            quantity=abs(variance),
            reference_note=f"Batch reconciliation (ledger={ledger_sum}, variance={variance:+d}): {payload.reason}",
            performed_by_id=user.id,
        )
    )
    med = batch.medicine
    usable = sum(b.quantity for b in med.batches if b.expiry_date >= date.today())
    if usable <= med.reorder_level:
        create_notification(
            db,
            category="pharmacy",
            severity="warning",
            title=f"Low Stock After Reconciliation: {med.name}",
            message=f"Physical count reconciled to {usable} {med.unit} (reorder threshold: {med.reorder_level}).",
            target_role=RoleName.PHARMACIST,
        )
    log_audit(db, user, "PHARMACY_RECONCILED", "MedicineBatch", batch.batch_number, f"Physical={payload.physical_quantity}, Variance={variance:+d}")
    db.commit()
    return {
        "batch_number": batch.batch_number,
        "physical_quantity": payload.physical_quantity,
        "variance": variance,
        "ledger_expected": ledger_sum,
        "message": f"Batch {batch.batch_number} reconciled (variance {variance:+d}).",
    }
