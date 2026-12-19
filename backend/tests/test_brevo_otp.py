import os
from pathlib import Path
from unittest.mock import patch

_TEST_DB = Path(__file__).resolve().parent.parent / "test_brevo_otp.db"
if _TEST_DB.exists():
    _TEST_DB.unlink()
os.environ["DATABASE_URL"] = "sqlite:///./test_brevo_otp.db"
os.environ["SQLITE_DEV_PATH"] = "./test_brevo_otp.db"

from fastapi.testclient import TestClient
import pytest

from app.config import get_settings
from app.database.connection import Base, SessionLocal, engine
from app.database.seed import seed_database
from app.main import app


@pytest.fixture(scope="module")
def client():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db, get_settings().resolved_upload_dir)
    finally:
        db.close()
    with TestClient(app) as c:
        yield c
    engine.dispose()
    if _TEST_DB.exists():
        _TEST_DB.unlink()


class _FakeBrevoResponse:
    status_code = 201
    content = b'{"messageId":"<mock-brevo-msg-id>"}'
    text = '{"messageId":"<mock-brevo-msg-id>"}'

    def json(self):
        return {"messageId": "<mock-brevo-msg-id>"}


def test_brevo_email_otp_verification_login_and_password_reset(client: TestClient):
    captured = {}

    def fake_post(url, headers=None, json=None, timeout=15.0):
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        return _FakeBrevoResponse()

    # 1. Unknown user rejected for Forgot Password OTP
    assert client.post("/api/auth/otp/send", json={"email": "nobody@example.com", "purpose": "password_reset"}).status_code == 404

    # 2. OTP login & registration OTP are disabled (OTP is strictly for Forgot Password reset)
    assert client.post("/api/auth/otp/send", json={"email": "admin@mediops.local", "purpose": "login"}).status_code == 403
    assert client.post("/api/auth/otp/send", json={"email": "newpatient@example.com", "purpose": "verification"}).status_code == 403
    assert client.post("/api/auth/otp/login", json={"email": "ramesh@mediops.local", "otp": "123456"}).status_code == 403

    # 3. Registration rejects invalid emails & mismatched confirm_password, succeeds WITHOUT OTP
    for bad_email in ["notanemail", "user@domain", "a..b@example.com"]:
        assert client.post(
            "/api/auth/register-patient",
            json={
                "full_name": "Bad Email User",
                "username": "patient.bademail",
                "email": bad_email,
                "password": "Password@123",
                "confirm_password": "Password@123",
                "age": 28,
                "gender": "Female",
                "contact_number": "9876543210",
                "address": "10 Main Rd",
            },
        ).status_code == 422

    assert client.post(
        "/api/auth/register-patient",
        json={
            "full_name": "Mismatch User",
            "username": "patient.mismatch",
            "email": "mismatch@example.com",
            "password": "Password@123",
            "confirm_password": "DifferentPassword@123",
            "age": 28,
            "gender": "Female",
            "contact_number": "9876543210",
            "address": "10 Main Rd",
        },
    ).status_code == 422

    reg_ok = client.post(
        "/api/auth/register-patient",
        json={
            "full_name": "Direct Register Patient",
            "username": "patient.direct",
            "email": "NewPatient@Example.com",
            "password": "Password@123",
            "confirm_password": "Password@123",
            "age": 28,
            "gender": "Female",
            "blood_group": "O+",
            "contact_number": "9876543210",
            "address": "10 Main Rd",
        },
    )
    assert reg_ok.status_code == 200, reg_ok.text
    assert reg_ok.json()["user"]["email"] == "newpatient@example.com"

    # Duplicate email (even with different casing & username) MUST be rejected
    dup_email = client.post(
        "/api/auth/register-patient",
        json={
            "full_name": "Duplicate Email User",
            "username": "patient.dup",
            "email": "newpatient@example.com",
            "password": "Password@123",
            "confirm_password": "Password@123",
            "age": 30,
            "gender": "Male",
            "contact_number": "9876543211",
            "address": "22 Oak Rd",
        },
    )
    assert dup_email.status_code == 400

    # 4. Doctor accounts listing returns all active doctor logins
    doc_list = client.get("/api/auth/doctor-accounts")
    assert doc_list.status_code == 200
    doc_usernames = {d["username"] for d in doc_list.json()}
    assert {"dr.sharma", "dr.kulkarni", "dr.menon"}.issubset(doc_usernames)

    # 5. Forgot Password via Brevo Email OTP on Login page works end-to-end
    with patch("app.services.otp_service.httpx.post", side_effect=fake_post):
        s_rst = client.post("/api/auth/otp/send", json={"email": "newpatient@example.com", "purpose": "password_reset"})
        assert s_rst.status_code == 200, s_rst.text
        assert captured["url"] == "https://api.brevo.com/v3/smtp/email"
        assert "api-key" in captured["headers"]
        assert s_rst.json()["provider"] == "brevo"
        rst_otp = captured["json"]["subject"].split(":")[-1].strip()
        assert len(rst_otp) == 6 and rst_otp.isdigit()

        # Wrong OTP rejected
        assert client.post(
            "/api/auth/reset-password-otp",
            json={
                "email": "newpatient@example.com",
                "otp": "000000",
                "new_password": "NewPassword@456",
                "confirm_password": "NewPassword@456",
            },
        ).status_code == 400

        # Mismatched confirm_password rejected
        assert client.post(
            "/api/auth/reset-password-otp",
            json={
                "email": "newpatient@example.com",
                "otp": rst_otp,
                "new_password": "NewPassword@456",
                "confirm_password": "WrongPassword@456",
            },
        ).status_code == 422

        # Valid OTP + matching passwords resets password
        r_res = client.post(
            "/api/auth/reset-password-otp",
            json={
                "email": "newpatient@example.com",
                "otp": rst_otp,
                "new_password": "NewPassword@456",
                "confirm_password": "NewPassword@456",
            },
        )
        assert r_res.status_code == 200
        assert client.post("/api/auth/login", json={"identifier": "newpatient@example.com", "password": "NewPassword@456"}).status_code == 200


def test_doctor_self_registration_admin_approval_and_email(client: TestClient):
    # Public departments endpoint available for Doctor registration form
    depts = client.get("/api/auth/departments")
    assert depts.status_code == 200
    assert len(depts.json()) >= 1
    dept_id = depts.json()[0]["id"]

    # Password mismatch and duplicate email rejected
    assert client.post(
        "/api/auth/register-doctor",
        json={
            "full_name": "Dr. Mismatch",
            "username": "dr.mismatch",
            "email": "mismatch.doc@example.com",
            "password": "Password@123",
            "confirm_password": "OtherPassword@123",
            "specialization": "Neurology",
            "department_id": dept_id,
            "contact_number": "9876543210",
        },
    ).status_code == 422

    assert client.post(
        "/api/auth/register-doctor",
        json={
            "full_name": "Dr. Duplicate Email",
            "username": "dr.dupemail",
            "email": "sharma@mediops.local",
            "password": "Password@123",
            "confirm_password": "Password@123",
            "specialization": "Cardiology",
            "department_id": dept_id,
            "contact_number": "9876543210",
        },
    ).status_code == 400

    # Valid Doctor registration creates PENDING request (no active account yet)
    reg = client.post(
        "/api/auth/register-doctor",
        json={
            "full_name": "Dr. Kavya Rao",
            "username": "dr.kavyarao",
            "email": "kavyarao.md@example.com",
            "password": "DocPassword@123",
            "confirm_password": "DocPassword@123",
            "specialization": "Neurology",
            "department_id": dept_id,
            "qualification": "MBBS, DM (Neurology)",
            "experience_years": 6,
            "contact_number": "9876501234",
        },
    )
    assert reg.status_code == 200, reg.text
    assert reg.json()["status"] == "pending"
    req_id = reg.json()["id"]

    # Before approval: doctor CANNOT log in and sees "not registered"
    pending_login = client.post("/api/auth/login", json={"identifier": "dr.kavyarao", "password": "DocPassword@123"})
    assert pending_login.status_code == 401
    assert "not registered" in pending_login.json()["detail"].lower()

    # Non-admin cannot view registration requests
    sharma_tok = client.post("/api/auth/login", json={"identifier": "dr.sharma", "password": "Password@123"}).json()["access_token"]
    assert client.get("/api/doctors/registration-requests", headers={"Authorization": f"Bearer {sharma_tok}"}).status_code == 403

    # Admin receives notification & sees pending request
    admin_tok = client.post("/api/auth/login", json={"identifier": "admin", "password": "Password@123"}).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}
    admin_notifs = client.get("/api/notifications", headers=admin_hdr).json()
    assert any(n["category"] == "Doctor Registration" and "Dr. Kavya Rao" in n["title"] for n in admin_notifs)

    pending_list = client.get("/api/doctors/registration-requests?status_filter=pending", headers=admin_hdr).json()
    assert any(r["id"] == req_id and r["email"] == "kavyarao.md@example.com" for r in pending_list)

    # Admin approves request -> account created & Brevo email dispatched to doctor's email
    captured = {}

    def fake_post(url, headers=None, json=None, timeout=15.0):
        captured["url"] = url
        captured["json"] = json
        return _FakeBrevoResponse()

    with patch("app.services.otp_service.httpx.post", side_effect=fake_post):
        app_res = client.post(f"/api/doctors/registration-requests/{req_id}/approve", headers=admin_hdr, json={})
    assert app_res.status_code == 200, app_res.text
    assert app_res.json()["username"] == "dr.kavyarao"
    assert app_res.json()["email_notification"]["sent"] is True
    assert captured["url"] == "https://api.brevo.com/v3/smtp/email"
    assert captured["json"]["to"][0]["email"] == "kavyarao.md@example.com"
    assert "Approved" in captured["json"]["subject"]

    # After approval: doctor CAN sign in with their registered credentials and see ONLY their profile
    doc_login = client.post("/api/auth/login", json={"identifier": "kavyarao.md@example.com", "password": "DocPassword@123"})
    assert doc_login.status_code == 200, doc_login.text
    assert doc_login.json()["user"]["role"] == "Doctor"
    doc_tok = doc_login.json()["access_token"]
    own_docs = client.get("/api/doctors", headers={"Authorization": f"Bearer {doc_tok}"}).json()
    assert len(own_docs) == 1
    assert own_docs[0]["full_name"] == "Dr. Kavya Rao"
    assert own_docs[0]["specialization"] == "Neurology"

    # Active doctor appears in /api/auth/doctor-accounts for Login Role->Doctor dropdown
    doc_opts = client.get("/api/auth/doctor-accounts").json()
    assert any(d["username"] == "dr.kavyarao" for d in doc_opts)


def test_role_customized_help_guide_and_navigation(client: TestClient):
    admin_tok = client.post("/api/auth/login", json={"identifier": "admin", "password": "Password@123"}).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    doc_tok = client.post("/api/auth/login", json={"identifier": "dr.sharma", "password": "Password@123"}).json()["access_token"]
    doc_hdr = {"Authorization": f"Bearer {doc_tok}"}

    pat_tok = client.post("/api/auth/login", json={"identifier": "patient.ramesh", "password": "Password@123"}).json()["access_token"]
    pat_hdr = {"Authorization": f"Bearer {pat_tok}"}

    # 1. Admin guides are strictly separated from Doctor & Patient
    adm_guides = client.get("/api/knowledge/guide", headers=admin_hdr)
    assert adm_guides.status_code == 200
    adm_ids = {g["id"] for g in adm_guides.json()["guides"]}
    assert "admin-allocate-bed" in adm_ids
    assert "admin-approve-doctors" in adm_ids
    assert all(g["role"] == "Admin" for g in adm_guides.json()["guides"])

    # Admin asking "how to allocate bed" gets /beds + steps
    adm_ask = client.post("/api/knowledge/guide/ask", headers=admin_hdr, json={"query": "how to allocate bed"})
    assert adm_ask.status_code == 200
    assert adm_ask.json()["matches"][0]["route"] == "/beds"

    # 2. Doctor sees ONLY Doctor guides (NEVER Admin approval/audit or Patient portal questions)
    doc_guides = client.get("/api/knowledge/guide", headers=doc_hdr)
    assert doc_guides.status_code == 200
    doc_ids = {g["id"] for g in doc_guides.json()["guides"]}
    assert all(g["role"] == "Doctor" for g in doc_guides.json()["guides"])
    assert "admin-approve-doctors" not in doc_ids
    assert "admin-send-notifications" not in doc_ids
    assert "pat-admission-doctor-bed" not in doc_ids

    # 3. Patient sees ONLY Patient guides (NEVER Admin or Doctor questions)
    pat_guides = client.get("/api/knowledge/guide", headers=pat_hdr)
    assert pat_guides.status_code == 200
    pat_ids = {g["id"] for g in pat_guides.json()["guides"]}
    assert all(g["role"] == "Patient" for g in pat_guides.json()["guides"])
    assert "admin-allocate-bed" not in pat_ids
    assert "doc-triage-confirm" not in pat_ids

    # 4. Role-isolated guide document contains ONLY the logged-in user's role content
    pat_doc = client.get("/api/knowledge/guide/document", headers=pat_hdr).json()
    assert "Role: Patient" in pat_doc["content"]
    assert "admin-approve-doctors" not in pat_doc["content"]
    assert "Approve & Send Email" not in pat_doc["content"]

    doc_doc = client.get("/api/knowledge/guide/document", headers=doc_hdr).json()
    assert "Role: Doctor" in doc_doc["content"]
    assert "Approve & Send Email" not in doc_doc["content"]

    # 5. OpenRouter Chatbot returns role-scoped steps & clickable route links + enforces cross-role isolation
    class _FakeOpenRouterResp:
        status_code = 200

        def json(self):
            return {
                "choices": [
                    {"message": {"content": "1. Open Sidebar -> Clinical & Wards -> Beds & Wards (/beds).\n2. Pick an Available & Clean bed.\n3. Click Allocate Bed and confirm."}}
                ]
            }

    with patch("app.services.role_guide_service.httpx.post", return_value=_FakeOpenRouterResp()):
        chat_adm = client.post("/api/knowledge/chatbot", headers=admin_hdr, json={"message": "how to allocate bed"})
        assert chat_adm.status_code == 200
        assert "/beds" in chat_adm.json()["reply"]
        assert chat_adm.json()["suggested_links"][0]["route"] == "/beds"

        # Admin asking about diagnostics & lab (in Admin's sidebar) gets /laboratory & out_of_role=False
        chat_adm_lab = client.post("/api/knowledge/chatbot", headers=admin_hdr, json={"message": "diagnostics and lab"})
        assert chat_adm_lab.status_code == 200
        assert chat_adm_lab.json()["out_of_role"] is False
        assert chat_adm_lab.json()["suggested_links"][0]["route"] == "/laboratory"

        # Patient asking an Admin-only question is blocked from cross-role instructions
        chat_pat_blocked = client.post("/api/knowledge/chatbot", headers=pat_hdr, json={"message": "how to approve doctor and allocate bed"})
        assert chat_pat_blocked.status_code == 200
        assert chat_pat_blocked.json()["out_of_role"] is True
        assert all(link["route"].startswith("/portal") or link["route"] == "/settings" for link in chat_pat_blocked.json()["suggested_links"])

        # Doctor asking an Admin-only question is blocked from Admin instructions
        chat_doc_blocked = client.post("/api/knowledge/chatbot", headers=doc_hdr, json={"message": "how to approve doctor registration requests"})
        assert chat_doc_blocked.status_code == 200
        assert chat_doc_blocked.json()["out_of_role"] is True


def test_strong_password_enforcement(client: TestClient):
    weak_passwords = ["short@1", "onlyletters@", "12345678", "NoSpecial123", "1234567!"]
    for weak in weak_passwords:
        r_pat = client.post(
            "/api/auth/register-patient",
            json={
                "full_name": "Weak PW Patient",
                "username": "pat.weakpw",
                "email": "weakpw@example.com",
                "password": weak,
                "confirm_password": weak,
                "age": 25,
                "gender": "Male",
                "contact_number": "9876543210",
                "address": "1 Main Rd",
            },
        )
        assert r_pat.status_code == 422, f"Expected 422 for weak patient pw={weak}, got {r_pat.status_code}"

        r_doc = client.post(
            "/api/auth/register-doctor",
            json={
                "full_name": "Dr. Weak PW",
                "username": "dr.weakpw",
                "email": "drweakpw@example.com",
                "password": weak,
                "confirm_password": weak,
                "specialization": "Cardiology",
                "contact_number": "9876543210",
            },
        )
        assert r_doc.status_code == 422, f"Expected 422 for weak doctor pw={weak}, got {r_doc.status_code}"

        r_login = client.post("/api/auth/login", json={"identifier": "admin", "password": weak})
        assert r_login.status_code == 422, f"Expected 422 for weak login pw={weak}, got {r_login.status_code}"

    # Strong password passes cleanly
    ok = client.post(
        "/api/auth/register-patient",
        json={
            "full_name": "Strong PW Patient",
            "username": "pat.strongpw",
            "email": "strongpw@example.com",
            "password": "Strong@2026",
            "confirm_password": "Strong@2026",
            "age": 25,
            "gender": "Female",
            "contact_number": "9876543219",
            "address": "2 Main Rd",
        },
    )
    assert ok.status_code == 200, ok.text


def test_staff_roles_registration_admin_approval_and_email(client: TestClient):
    depts = client.get("/api/auth/departments").json()
    dept_id = depts[0]["id"]
    admin_tok = client.post("/api/auth/login", json={"identifier": "admin", "password": "Password@123"}).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    staff_cases = [
        ("Nurse", "Nurse Divya Nair", "nurse.divya", "divya.nurse@example.com", "ICU Charge Nurse"),
        ("Receptionist", "Anita Deshmukh", "reception.anita", "anita.rec@example.com", "Front Desk"),
        ("Pharmacist", "Kiran Rao", "pharma.kiran", "kiran.pharm@example.com", "Clinical Pharmacist"),
        ("Lab Staff", "Ramesh Kulkarni", "lab.ramesh", "ramesh.lab@example.com", "Pathology Tech"),
        ("Hospital Manager", "Snehal Verma", "manager.snehal", "snehal.mgr@example.com", "Operations Lead"),
    ]

    for role_name, full_name, uname, email, spec in staff_cases:
        # 1. Self-register -> pending Admin approval (cannot log in yet!)
        reg = client.post(
            "/api/auth/register-staff",
            json={
                "requested_role": role_name,
                "full_name": full_name,
                "username": uname,
                "email": email,
                "password": "StaffStrong@2026",
                "confirm_password": "StaffStrong@2026",
                "specialization": spec,
                "department_id": dept_id,
                "contact_number": "9876543210",
            },
        )
        assert reg.status_code == 200, f"{role_name}: {reg.text}"
        assert reg.json()["status"] == "pending"
        assert reg.json()["requested_role"] == role_name
        req_id = reg.json()["id"]

        # Blocked before Admin approval ("not registered")
        pre_login = client.post("/api/auth/login", json={"identifier": uname, "password": "StaffStrong@2026"})
        assert pre_login.status_code == 401
        assert "not registered" in pre_login.json()["detail"].lower()

        # Admin sees notification & pending request
        notifs = client.get("/api/notifications", headers=admin_hdr).json()
        assert any(full_name in n["title"] for n in notifs)

        # Admin approves -> Brevo email dispatched + Staff & User activated
        captured = {}

        def fake_post(url, headers=None, json=None, timeout=15.0):
            captured["json"] = json
            return _FakeBrevoResponse()

        with patch("app.services.otp_service.httpx.post", side_effect=fake_post):
            app_res = client.post(f"/api/doctors/registration-requests/{req_id}/approve", headers=admin_hdr, json={})
        assert app_res.status_code == 200, app_res.text
        assert app_res.json()["requested_role"] == role_name
        assert app_res.json()["email_notification"]["sent"] is True
        assert captured["json"]["to"][0]["email"] == email
        assert role_name in captured["json"]["subject"]

        # Now user can sign in with exact role & credentials
        post_login = client.post("/api/auth/login", json={"identifier": email, "password": "StaffStrong@2026"})
        assert post_login.status_code == 200, post_login.text
        assert post_login.json()["user"]["role"] == role_name
        assert post_login.json()["user"]["username"] == uname


def test_multi_staff_logins_and_live_csv_sync(client: TestClient, tmp_path):
    from app.database.csv_sync import export_all_tables_to_csv, register_csv_sync_listeners
    from app.models import Department

    # 1. Multiple login options exist and sign in cleanly for Nurse, Receptionist, Pharmacist, Lab Staff, Manager
    expected_multi = {
        "Nurse": {"nurse.patel", "nurse.joshi"},
        "Receptionist": {"reception.rao", "reception.mehta"},
        "Pharmacist": {"pharma.iyer", "pharma.kapoor"},
        "Lab Staff": {"lab.verma", "lab.singh"},
        "Hospital Manager": {"manager.nair", "manager.rao"},
    }
    for role_name, expected_usernames in expected_multi.items():
        opts = client.get(f"/api/auth/role-accounts?role={role_name}")
        assert opts.status_code == 200
        found = {o["username"] for o in opts.json()}
        assert expected_usernames.issubset(found), f"Missing logins for {role_name}: {found}"
        for uname in expected_usernames:
            res = client.post("/api/auth/login", json={"identifier": uname, "password": "Password@123"})
            assert res.status_code == 200, f"Login failed for {uname}: {res.text}"
            assert res.json()["user"]["role"] == role_name

    # 2. Creating a new Nurse via /api/staff auto-provisions a Nurse login
    admin_tok = client.post("/api/auth/login", json={"identifier": "admin", "password": "Password@123"}).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}
    created = client.post(
        "/api/staff",
        headers=admin_hdr,
        json={"full_name": "Nisha Menon, RN", "designation": "Surgical Nurse", "role_name": "Nurse", "phone": "9810099111"},
    )
    assert created.status_code == 200, created.text
    nurse_uname = created.json()["username"]
    assert client.post("/api/auth/login", json={"identifier": nurse_uname, "password": "Password@123"}).status_code == 200

    # 3. Export all DB tables to CSV & verify real-time update on commit
    register_csv_sync_listeners()
    exported_count = export_all_tables_to_csv(engine, output_dir=tmp_path)
    assert exported_count >= 45
    assert (tmp_path / "_TABLES_SUMMARY.csv").exists()
    assert (tmp_path / "departments.csv").exists()
    users_csv_text = (tmp_path / "users.csv").read_text(encoding="utf-8")
    assert "[PROTECTED_HASH]" in users_csv_text
    assert nurse_uname in users_csv_text

    # Commit a new Department row and confirm departments.csv auto-updates via after_commit listener
    db = SessionLocal()
    try:
        db.info["_csv_output_dir"] = tmp_path
        db.add(Department(code="NEU", name="Neurology CSV Test", description="Auto CSV check", floor="6th Floor"))
        db.commit()
    finally:
        db.close()
    assert "Neurology CSV Test" in (tmp_path / "departments.csv").read_text(encoding="utf-8")
