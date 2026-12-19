import os
from pathlib import Path

_TEST_DB = Path(__file__).resolve().parent.parent / "test_partial_billing.db"
if _TEST_DB.exists():
    _TEST_DB.unlink()
os.environ["DATABASE_URL"] = "sqlite:///./test_partial_billing.db"
os.environ["SQLITE_DEV_PATH"] = "./test_partial_billing.db"

from fastapi.testclient import TestClient
import pytest

from app.config import get_settings
from app.database.connection import Base, SessionLocal, engine
from app.database.seed import ensure_extended_operations_seed, ensure_patient_portal_seed, seed_database
from app.main import app


@pytest.fixture(scope="module")
def client():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db, get_settings().resolved_upload_dir)
        ensure_patient_portal_seed(db)
        ensure_extended_operations_seed(db)
    finally:
        db.close()
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
    if _TEST_DB.exists():
        _TEST_DB.unlink()


def hdr(client: TestClient, username: str) -> dict:
    res = client.post("/api/auth/login", json={"identifier": username, "password": "Password@123"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_partial_and_total_bill_payment_with_upi_and_receipt_dates(client: TestClient):
    rec = hdr(client, "reception.rao")
    pat1 = hdr(client, "patient.ramesh")

    # Register another patient to verify cross-patient isolation
    reg = client.post(
        "/api/auth/register-patient",
        json={
            "full_name": "Other Patient",
            "username": "patient.otherbill",
            "email": "otherbill@mediops.local",
            "password": "Password@123",
            "confirm_password": "Password@123",
            "age": 34,
            "gender": "Female",
            "blood_group": "O+",
            "contact_number": "9811223344",
            "address": "Pune",
        },
    )
    assert reg.status_code == 200
    pat2 = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # Create a 5000 INR bill (0% tax) for patient 1
    b_res = client.post(
        "/api/billing",
        headers=rec,
        json={
            "patient_id": 1,
            "visit_id": 1,
            "line_items": [{"description": "ICU & Consultation Package", "quantity": 1, "unit_price": 5000}],
            "tax_rate_percent": 0,
            "insurance_covered": 0,
        },
    )
    assert b_res.status_code == 200, b_res.text
    bill_id = b_res.json()["id"]

    # Over-due partial payment must fail
    bad_pay = client.post(
        f"/api/billing/{bill_id}/pay",
        headers=pat1,
        json={"payment_option": "partial", "amount": 6000, "payment_mode": "UPI"},
    )
    assert bad_pay.status_code == 400

    # Cross-patient payment & A4 bill access must fail with 403
    assert client.post(
        f"/api/billing/{bill_id}/pay",
        headers=pat2,
        json={"payment_option": "partial", "amount": 2000, "payment_mode": "UPI"},
    ).status_code == 403
    assert client.get(f"/api/billing/{bill_id}", headers=pat2).status_code == 403

    # Patient pays partial amount 2000 via UPI QR -> paid=2000, due=3000, status='partially_paid'
    p1 = client.post(
        f"/api/billing/{bill_id}/pay",
        headers=pat1,
        json={"payment_option": "partial", "amount": 2000, "payment_mode": "UPI", "transaction_reference": "UTR-2000-01"},
    )
    assert p1.status_code == 200, p1.text
    bill1 = p1.json()["bill"]
    assert bill1["total_amount"] == 5000.0
    assert bill1["amount_paid"] == 2000.0
    assert bill1["balance_due"] == 3000.0
    assert bill1["payment_status"] == "partially_paid"
    assert len(bill1["payments"]) == 1
    assert bill1["payments"][0]["paid_at"] is not None

    # Patient Portal & A4 Bill detail reflect amount_paid=2000, balance_due=3000, and dated payment
    portal = client.get("/api/patient-portal/my-record", headers=pat1).json()
    matched = next(b for b in portal["bills"] if b["id"] == bill_id)
    assert matched["amount_paid"] == 2000.0
    assert matched["balance_due"] == 3000.0
    assert matched["payment_status"] == "partially_paid"

    a4 = client.get(f"/api/billing/{bill_id}", headers=pat1)
    assert a4.status_code == 200
    assert a4.json()["bill"]["payments"][0]["amount"] == 2000.0

    # Patient/Staff pays remaining 3000 via total option -> paid=5000, due=0, status='paid'
    p2 = client.post(
        f"/api/billing/{bill_id}/pay",
        headers=rec,
        json={"payment_option": "total", "payment_mode": "UPI", "transaction_reference": "UTR-3000-02"},
    )
    assert p2.status_code == 200, p2.text
    bill2 = p2.json()["bill"]
    assert bill2["amount_paid"] == 5000.0
    assert bill2["balance_due"] == 0.0
    assert bill2["payment_status"] == "paid"
    assert len(bill2["payments"]) == 2
    assert bill2["payments"][1]["amount"] == 3000.0
    assert bill2["payments"][1]["paid_at"] is not None
