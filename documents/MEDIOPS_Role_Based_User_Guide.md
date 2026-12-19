# MEDIOPS – Role-Based Navigation & Step-by-Step Operations Guide

Welcome to the official **MEDIOPS – Agentic AI-Based Hospital Operations Management System** operational reference document.  
Every logged-in role sees a customized workspace, sidebar navigation, and step-by-step workflows matching its permissions.

---

## 1. Patient Portal Guide (`Role: Patient`)

After logging in as a Patient (`/login` → select **Patient**), you are taken to `/portal`. You can only access your own medical summary, visits, tests, medicines, bills, notifications, and follow-ups.

### Q1. How do I check my admission date, ward/bed allocation, condition, and consulted doctor?
- **Navigation Path:** `Sidebar → Patient Portal → My Health Summary` or `Admissions & Doctors`
- **Direct Link:** `/portal/visits` (and `/portal`)
- **Steps:**
  1. Sign in with your Patient account to land on **My Health Summary** (`/portal`).
  2. Click **Admissions & Doctors** (`/portal/visits`) in the left sidebar.
  3. Review each visit card for your **Admission Date**, **Disease / Clinical Summary**, **Recorded Allergies**, **Ward & Bed Allocation** (e.g., `Bed ICU-01 — Intensive Care Unit`), and **Consulted Doctors**.

### Q2. How do I view my laboratory test requests and diagnostic reports?
- **Navigation Path:** `Sidebar → Patient Portal → Lab Tests & Reports`
- **Direct Link:** `/portal/tests`
- **Steps:**
  1. Open **Lab Tests & Reports** (`/portal/tests`) from the left sidebar.
  2. Check each diagnostic order's status (`Pending`, `Processing`, or `Completed`).
  3. Once verified by Lab Staff, read the **Result Summary**, **Findings**, and verification timestamp.

### Q3. How do I check my prescribed medicines and dosage instructions?
- **Navigation Path:** `Sidebar → Patient Portal → Medicines`
- **Direct Link:** `/portal/medicines`
- **Steps:**
  1. Open **Medicines** (`/portal/medicines`) from the left sidebar.
  2. View medicine names, dosage frequency, duration, clinical purpose, and active/completed status.

### Q4. How do I view my hospital bills, insurance coverage, and download/print receipts?
- **Navigation Path:** `Sidebar → Patient Portal → Bills & Receipts`
- **Direct Link:** `/portal/bills`
- **Steps:**
  1. Open **Bills & Receipts** (`/portal/bills`) from the left sidebar.
  2. Inspect itemized service charges, tax, insurance coverage, net payable total, and payment status (`Paid` / `Pending`).
  3. Click **Print Receipt** on any bill to save or print a receipt copy.

### Q5. How do I read hospital notifications and mark them as read?
- **Navigation Path:** `Sidebar → Patient Portal → Notifications` (or topbar Bell icon)
- **Direct Link:** `/portal/notifications`
- **Steps:**
  1. Click **Notifications** (`/portal/notifications`) in the left sidebar or the topbar bell icon.
  2. Click any unread notification to inspect details and click **Mark as Read** or **Mark All as Read**.

### Q6. How do I check follow-up appointments and submit hospital feedback?
- **Navigation Path:** `Sidebar → Patient Portal → Follow-Ups & Feedback`
- **Direct Link:** `/portal/feedback`
- **Steps:**
  1. Open **Follow-Ups & Feedback** (`/portal/feedback`).
  2. Check scheduled post-discharge follow-up dates and reminders.
  3. Select a rating (1–5 stars), enter comments, and click **Submit Feedback**.

### Q7. How do I reset a forgotten password or change my password?
- **Navigation Path:** `Login Page → Forgot password? (OTP Reset)` or `Sidebar → Governance → Settings`
- **Direct Link:** `/settings`
- **Steps:**
  1. When signed out, click **Forgot password? (OTP Reset)** on `/login`, enter your registered email, enter the 6-digit Brevo OTP, and set a new password.
  2. When signed in, open **Settings** (`/settings`) to update your password.

---

## 2. Hospital Admin Guide (`Role: Admin`)

Admins have full governance access across all hospital operational modules, approvals, notifications, and audit logs.

### Q1. How do I allocate a bed to a patient?
- **Navigation Path:** `Sidebar → Clinical & Wards → Beds & Wards`
- **Direct Link:** `/beds` (Audit history at `/bed-history`; ICU overflow AI plan at `/ai-supervisor`)
- **Steps:**
  1. Click **Beds & Wards** (`/beds`) under **Clinical & Wards** in the left sidebar.
  2. Inspect live ward capacity (`ICU`, `Emergency`, `General`, `Surgical`) and filter for beds marked **Available** and **Clean**.
  3. Click **Allocate Bed**, select the target **Patient**, enter clinical/ward notes, and confirm.
  4. If ICU beds are full, open **AI Supervisor** (`/ai-supervisor`) and click **Start Emergency Workflow** to review and approve a safe alternative bed placement plan.

### Q2. How do I approve or reject newly registered Doctor accounts?
- **Navigation Path:** `Sidebar → Patient Journey → Doctors Directory`
- **Direct Link:** `/doctors`
- **Steps:**
  1. Watch for `"Doctor Registration Approval Needed"` in the topbar notification bell or **Notifications** (`/notifications`).
  2. Open **Doctors Directory** (`/doctors`) and locate the **Pending Doctor Registration Requests** banner.
  3. Verify the applicant's specialization, department, email, and qualification.
  4. Click **Approve & Send Email** to create the active Doctor profile + login account and dispatch confirmation to the doctor's email via Brevo (or **Reject** to decline).

### Q3. How do I register a new patient or create a visit intake?
- **Navigation Path:** `Sidebar → Patient Journey → Patients` / `Patient Intake`
- **Direct Link:** `/patients` (Intake at `/patient-intake`)
- **Steps:**
  1. Go to **Patients** (`/patients`) and click **Register Patient**.
  2. Enter full name, age, gender, valid unique email, 10-digit phone number, address, insurance details, and optional initial visit complaint.
  3. Submit to generate a unique Patient ID (`PAT-YYYY-NNN`), then update allergies and medical history in **Patient Intake** (`/patient-intake`).

### Q4. How do I send notifications or announcements to patients?
- **Navigation Path:** `Sidebar → Governance → Patient Notifications`
- **Direct Link:** `/admin-notifications`
- **Steps:**
  1. Open **Patient Notifications** (`/admin-notifications`).
  2. Choose **Single Patient**, **Multiple Selected Patients**, or **All Patients Announcement**.
  3. Enter title, category (`Appointment`, `Diagnostic Report`, `General Announcement`, etc.), message, preview, and click **Send Notification**.

### Q5. How do I review AI Supervisor operational plans & approvals?
- **Navigation Path:** `Sidebar → Agentic AI → AI Supervisor`
- **Direct Link:** `/ai-supervisor`
- **Steps:**
  1. Open **AI Supervisor** (`/ai-supervisor`).
  2. Click **Scan Operations** or **Start Emergency Workflow** to coordinate Bed, Doctor, and Staff agents.
  3. Inspect the proposed plan and step-by-step LangGraph timeline, then click **Approve** or **Reject** (records update only after human approval).

### Q6. How do I upload approved hospital SOP PDFs for Knowledge Search (RAG)?
- **Navigation Path:** `Sidebar → Agentic AI → Knowledge Search`
- **Direct Link:** `/knowledge-search`
- **Steps:**
  1. Open **Knowledge Search** (`/knowledge-search`) and click **Upload Approved PDF**.
  2. Specify document title, category, permitted roles (`allowed_roles`), and select the `.pdf` file.
  3. Submit to extract text via PyPDF, chunk via LangChain, and index embeddings for role-filtered Q&A.

### Q7. How do I manage billing, pharmacy, ambulance, staff shifts, reports, and audit logs?
- **Billing & Insurance:** `/billing` — Generate itemized bills, record insurance claims, and mark payments as `Paid`.
- **Pharmacy & Stock:** `/pharmacy` and `/pharmacy-transactions` — Add medicines/batches, dispense stock-out, monitor low-stock & near-expiry alerts.
- **Staff & Shifts:** `/staff` and `/shifts` — View workload, schedule shifts, and resolve shift conflicts.
- **Ambulance Fleet:** `/ambulance` and `/ambulance-requests` — Register vehicles and dispatch emergency transport.
- **Reports & Audit Logs:** `/reports` and `/audit-logs` — Download operational reports and trace user/AI audit trails.

---

## 3. Doctor Guide (`Role: Doctor`)

Doctors operate under **strict doctor-wise isolation**: you only view and manage patients, appointments, labs, and discharges assigned to your own profile.

### Q1. How do I view my assigned patients and update my duty availability?
- **Navigation Path:** `Sidebar → Patient Journey → Doctors Directory` / `Patients`
- **Direct Link:** `/doctors` and `/patients`
- **Steps:**
  1. Open **Doctors Directory** (`/doctors`) to view your profile, active patient load, and switch your status (`Available`, `Busy`, `Off Duty`).
  2. Open **Patients** (`/patients`) or **Doctor Assignments** (`/doctor-assignments`) to view only patients assigned to you.

### Q2. How do I confirm clinical triage priority and order lab tests?
- **Navigation Path:** `Sidebar → Patient Journey → Triage Queue` & `Clinical & Wards → Diagnostics & Lab`
- **Direct Link:** `/triage` and `/laboratory`
- **Steps:**
  1. Open **Triage Queue** (`/triage`) to inspect nurse observations/vitals and confirm final clinical priority (`Critical`, `Urgent`, `Routine`).
  2. Open **Diagnostics & Lab** (`/laboratory`) to order diagnostic tests for your assigned patients and review verified results.

### Q3. How do I prepare AI-assisted discharge drafts & follow-ups?
- **Navigation Path:** `Sidebar → Clinical & Wards → Discharge Mgmt` & `Agentic AI → AI Documentation`
- **Direct Link:** `/discharge` and `/ai-documentation`
- **Steps:**
  1. Open **Discharge Mgmt** (`/discharge`) or **AI Documentation** (`/ai-documentation`).
  2. Generate a draft clinical/discharge summary from verified hospital records, edit any notes, and click **Approve & Finalize Discharge** (which also schedules follow-ups and initiates bed release).

---

## 4. Nurse Guide (`Role: Nurse`)

### Q1. How do I record patient vitals, triage observations, and nursing tasks?
- **Navigation Path:** `Sidebar → Patient Journey → Triage Queue` & `Clinical & Wards → Nursing Tasks`
- **Direct Link:** `/triage` and `/nursing`
- **Steps:**
  1. Open **Triage Queue** (`/triage`), select an active patient visit, and enter BP, HR, SpO2, symptoms, and staff priority (`doctor` confirms final clinical priority).
  2. Open **Nursing Tasks** (`/nursing`) to log ongoing ward observations, vitals, and intake/output charts.

### Q2. How do I allocate a bed or mark a released bed as clean/ready?
- **Navigation Path:** `Sidebar → Clinical & Wards → Beds & Wards`
- **Direct Link:** `/beds`
- **Steps:**
  1. Open **Beds & Wards** (`/beds`).
  2. Click **Allocate Bed** to place an admitted patient in an available clean bed.
  3. After a patient is discharged and a bed shows `cleaning_required`, click **Mark Bed Clean** so it returns to `available`.

---

## 5. Receptionist Guide (`Role: Receptionist`)

### Q1. How do I register a patient, issue an OPD token, and book an appointment?
- **Navigation Path:** `Sidebar → Patient Journey → Patients` / `OPD Queue & Tokens` / `Appointments`
- **Direct Link:** `/patients`, `/opd-queue`, `/appointments`
- **Steps:**
  1. Go to **Patients** (`/patients`) and create the patient profile with valid 10-digit phone and unique email.
  2. Open **OPD Queue & Tokens** (`/opd-queue`) to generate a consultation queue token.
  3. Open **Appointments** (`/appointments`) to select patient, doctor, department, and conflict-free time slot.

### Q2. How do I create bills, record payments, or request an ambulance?
- **Direct Links:** `/billing` and `/ambulance-requests`
- **Steps:**
  1. Open **Billing & Insurance** (`/billing`) to add line items, enter insurance coverage, and update payment status.
  2. Open **Transport Requests** (`/ambulance-requests`) to request and track ambulance dispatch.

---

## 6. Pharmacist Guide (`Role: Pharmacist`)

### Q1. How do I manage medicines, batches, dispensing, and expiry alerts?
- **Navigation Path:** `Sidebar → Resources & Logistics → Medicine Catalogue` & `Stock Transactions`
- **Direct Link:** `/pharmacy` and `/pharmacy-transactions`
- **Steps:**
  1. Open **Medicine Catalogue** (`/pharmacy`) to view stock quantities, low-stock flags, and batches expiring within 45 days.
  2. Use **Add Batch / Stock-In** for incoming inventory or **Dispense / Stock-Out** for authorized medicine issues.
  3. Open **Stock Transactions** (`/pharmacy-transactions`) for full batch-level movement audits, or **Procurement** (`/procurement`) to reorder low stock.

---

## 7. Lab Staff Guide (`Role: Lab Staff`)

### Q1. How do I process diagnostic requests, assign technicians, and verify lab reports?
- **Navigation Path:** `Sidebar → Clinical & Wards → Diagnostics & Lab`
- **Direct Link:** `/laboratory`
- **Steps:**
  1. Open **Diagnostics & Lab** (`/laboratory`) to view pending and processing test orders.
  2. Assign available lab technicians and diagnostic equipment/slots, or flag equipment delays.
  3. Click **Record Report**, enter clinical findings/result summary, and verify the report (automatically notifying the ordering doctor and patient).

---

## 8. Hospital Manager Guide (`Role: Hospital Manager`)

### Q1. How do I monitor hospital capacity, staff workload, AI Supervisor plans, and reports?
- **Navigation Path:** `Sidebar → Agentic AI → AI Supervisor`, `Resources & Logistics → Shift Schedule`, `Governance → Reports & Analytics`
- **Direct Links:** `/ai-supervisor`, `/shifts`, `/reports`, `/beds`
- **Steps:**
  1. Open **Dashboard** (`/dashboard`) for hospital-wide KPIs (ICU availability, occupied beds, pending labs, low stock, pending AI approvals).
  2. Open **AI Supervisor** (`/ai-supervisor`) to scan operational conflicts and approve/reject multi-agent resource plans.
  3. Open **Shift Schedule** (`/shifts`) to detect shift conflicts and apply replacement/workload redistribution suggestions, and **Reports & Analytics** (`/reports`) to export metrics.
