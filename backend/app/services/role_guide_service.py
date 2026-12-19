import logging
import re
from typing import Dict, List, Optional
import httpx

from app.config import get_settings
from app.core.permissions import RoleName

logger = logging.getLogger("mediops.chatbot")


def _e(
    entry_id: str,
    role: str,
    category: str,
    question: str,
    keywords: List[str],
    nav_path: str,
    route: str,
    button_label: str,
    steps: List[str],
    secondary_route: Optional[str] = None,
    secondary_label: Optional[str] = None,
) -> Dict:
    return {
        "id": entry_id,
        "role": role,
        "category": category,
        "question": question,
        "keywords": keywords,
        "nav_path": nav_path,
        "route": route,
        "button_label": button_label,
        "secondary_route": secondary_route,
        "secondary_label": secondary_label,
        "steps": steps,
    }


# Strictly separated 1-to-1 per role, covering EVERY page permitted in that role's sidebar.
ROLE_GUIDE_ENTRIES: List[Dict] = [
    # ==================== PATIENT ONLY ====================
    _e(
        "pat-admission-doctor-bed",
        RoleName.PATIENT,
        "Patient Portal",
        "How do I check my admission date, assigned bed/ward, condition, and consulted doctor?",
        ["admission", "admitted", "bed", "ward", "icu", "doctor", "consulted", "disease", "condition", "visit"],
        "Sidebar -> Patient Portal -> Admissions & Doctors",
        "/portal/visits",
        "Go to Admissions & Doctors",
        [
            "Open Admissions & Doctors from the Patient Portal sidebar (or click Go to Admissions & Doctors below).",
            "Locate your visit card to inspect your Admission Date and current status (Admitted / Discharged).",
            "Check Disease / Clinical Summary for your recorded diagnosis and allergies.",
            "Check Ward & Bed Allocation to inspect the ward and bed assigned by hospital staff.",
            "Check Consulted Doctors to view your attending specialist and department.",
        ],
        secondary_route="/portal",
        secondary_label="Open My Health Summary",
    ),
    _e(
        "pat-lab-reports",
        RoleName.PATIENT,
        "Lab Tests & Reports",
        "How do I check my laboratory test orders and diagnostic reports?",
        ["lab", "test", "diagnostic", "report", "result", "blood", "ecg"],
        "Sidebar -> Patient Portal -> Lab Tests & Reports",
        "/portal/tests",
        "Go to Lab Tests & Reports",
        [
            "Click Lab Tests & Reports in the Patient Portal sidebar.",
            "Check each diagnostic order's status (Pending, Processing, or Completed).",
            "For verified tests, read the Result Summary and clinical findings.",
        ],
    ),
    _e(
        "pat-medicines",
        RoleName.PATIENT,
        "Medicines",
        "How do I check my prescribed medicines and dosage instructions?",
        ["medicine", "medicines", "prescription", "tablet", "dosage", "pharmacy", "drug"],
        "Sidebar -> Patient Portal -> Medicines",
        "/portal/medicines",
        "Go to Medicines",
        [
            "Click Medicines in the Patient Portal sidebar.",
            "Inspect medicine names, dosage frequency, treatment duration, and clinical purpose.",
        ],
    ),
    _e(
        "pat-bills-receipts",
        RoleName.PATIENT,
        "Billing",
        "How do I view my hospital bills, insurance coverage, and print receipts?",
        ["bill", "bills", "payment", "receipt", "print", "insurance", "charge", "invoice", "pay"],
        "Sidebar -> Patient Portal -> Bills & Receipts",
        "/portal/bills",
        "Go to Bills & Receipts",
        [
            "Open Bills & Receipts from the Patient Portal sidebar.",
            "Inspect itemized charges, tax, insurance coverage deduction, and net payable balance.",
            "Click Print Receipt on any bill to save or print a receipt.",
        ],
    ),
    _e(
        "pat-notifications",
        RoleName.PATIENT,
        "Notifications",
        "How do I read hospital notifications and mark them as read?",
        ["notification", "notifications", "alert", "announcement", "unread", "message", "reminder"],
        "Sidebar -> Patient Portal -> Notifications",
        "/portal/notifications",
        "Go to Notifications",
        [
            "Click Notifications in the Patient Portal sidebar or click the topbar Bell icon.",
            "Select any notification to read announcements or appointment/lab/billing updates.",
            "Click Mark as Read or Mark All as Read to clear your unread counter.",
        ],
    ),
    _e(
        "pat-followup-feedback",
        RoleName.PATIENT,
        "Follow-Ups & Feedback",
        "How do I check follow-up appointments and submit hospital feedback?",
        ["follow", "followup", "follow-up", "feedback", "rating", "review", "appointment", "discharge"],
        "Sidebar -> Patient Portal -> Follow-Ups & Feedback",
        "/portal/feedback",
        "Go to Follow-Ups & Feedback",
        [
            "Open Follow-Ups & Feedback from the Patient Portal sidebar.",
            "Review scheduled follow-up appointment dates.",
            "Choose a 1-5 star rating, write comments, and click Submit Feedback.",
        ],
    ),
    _e(
        "pat-settings",
        RoleName.PATIENT,
        "Account & Password",
        "How do I change my Patient Portal password?",
        ["password", "change", "settings", "account", "profile"],
        "Sidebar -> Governance -> Settings",
        "/settings",
        "Go to Settings",
        [
            "Click Settings in the left sidebar.",
            "Enter your current password and new password (min 8 characters) to update it.",
        ],
    ),

    # ==================== ADMIN ONLY (ALL ADMIN SIDEBAR MODULES) ====================
    _e(
        "admin-allocate-bed",
        RoleName.ADMIN,
        "Beds & Wards",
        "How to allocate a bed to a patient and manage ward availability?",
        ["allocate", "allocation", "bed", "beds", "ward", "wards", "icu", "admit", "release", "clean", "occupancy"],
        "Sidebar -> Clinical & Wards -> Beds & Wards",
        "/beds",
        "Go to Beds & Wards",
        [
            "Go to Clinical & Wards -> Beds & Wards in the left sidebar (or click Go to Beds & Wards below).",
            "Check the Ward summary cards (ICU, Emergency, General, Surgical) to locate a bed marked Available and Clean.",
            "Click Allocate Bed on that bed, select the admitted Patient, enter clinical/ward notes, and confirm.",
            "If all ICU beds are full, open AI Supervisor (/ai-supervisor) and run Start Emergency Workflow to approve an alternative placement plan.",
        ],
        secondary_route="/bed-history",
        secondary_label="View Bed Allocation History",
    ),
    _e(
        "admin-diagnostics-lab",
        RoleName.ADMIN,
        "Diagnostics & Lab",
        "How to manage diagnostic orders, laboratory queues, technicians, equipment, and lab reports?",
        ["diagnostic", "diagnostics", "lab", "laboratory", "test", "tests", "order", "report", "technician", "equipment", "delay"],
        "Sidebar -> Clinical & Wards -> Diagnostics & Lab",
        "/laboratory",
        "Go to Diagnostics & Lab",
        [
            "Open Clinical & Wards -> Diagnostics & Lab in the left sidebar (or click Go to Diagnostics & Lab below).",
            "Click Create Diagnostic Order to request a test for a patient (selecting test name, category, and priority).",
            "Monitor Pending, Processing, and Completed lab queue orders, assign available technicians/equipment slots, or flag equipment delays.",
            "Click Record Report to enter test results and verify reports (automatically notifying doctors and patients).",
        ],
    ),
    _e(
        "admin-approve-doctors",
        RoleName.ADMIN,
        "Doctors & Approvals",
        "How to add doctors or approve newly registered Doctor accounts with email confirmation?",
        ["approve", "doctor", "doctors", "registration", "pending", "request", "reject", "email", "specialist", "account"],
        "Sidebar -> Patient Journey -> Doctors Directory",
        "/doctors",
        "Go to Doctors Directory",
        [
            "Open Patient Journey -> Doctors Directory (or click Review Doctor Approvals inside Notifications).",
            "Locate the Pending Doctor Registration Requests panel at the top of the Doctors page.",
            "Click Approve & Send Email to activate the Doctor profile + login account and dispatch confirmation via Brevo (or click Reject).",
            "You can also click Add Doctor to provision a new doctor profile and login directly.",
        ],
        secondary_route="/doctor-assignments",
        secondary_label="Open Doctor Assignments",
    ),
    _e(
        "admin-register-patient",
        RoleName.ADMIN,
        "Patients & Intake",
        "How to register a patient, record intake details, and upload patient documents?",
        ["register", "patient", "patients", "registration", "intake", "visit", "demographic", "allergy", "document"],
        "Sidebar -> Patient Journey -> Patients",
        "/patients",
        "Go to Patients",
        [
            "Open Patient Journey -> Patients and click Register Patient.",
            "Fill name, age, gender, valid unique email, 10-digit phone number, address, and initial chief complaint.",
            "Open Patient Intake (/patient-intake) to record allergies, medical history, medications, and upload supporting documents.",
        ],
        secondary_route="/patient-intake",
        secondary_label="Open Patient Intake",
    ),
    _e(
        "admin-triage-routing",
        RoleName.ADMIN,
        "Triage, Routing, Appointments & OPD",
        "How to manage triage queues, department routing, appointments, and OPD tokens?",
        ["triage", "vitals", "priority", "routing", "department", "appointment", "appointments", "opd", "token", "queue"],
        "Sidebar -> Patient Journey -> Triage Queue / Appointments",
        "/triage",
        "Go to Triage Queue",
        [
            "Triage Queue (/triage): Record observations, vital signs, and confirm clinical priority (Critical, Urgent, Routine).",
            "Department Routing (/department-routing): Review AI routing suggestions and confirm the destination department.",
            "Appointments (/appointments) & OPD Queue (/opd-queue): Book conflict-free appointments and issue OPD waiting tokens.",
        ],
        secondary_route="/appointments",
        secondary_label="Open Appointments",
    ),
    _e(
        "admin-nursing-discharge",
        RoleName.ADMIN,
        "Nursing, Discharge & Follow-Ups",
        "How to manage nursing tasks, patient discharge approval, and follow-up tracking?",
        ["nursing", "nurse", "discharge", "follow", "followup", "follow-up", "handover"],
        "Sidebar -> Clinical & Wards -> Nursing Tasks / Discharge Mgmt",
        "/discharge",
        "Go to Discharge Mgmt",
        [
            "Nursing Tasks (/nursing): Track ward observations, vitals, and bedside nursing tasks.",
            "Discharge Mgmt (/discharge): Generate AI discharge draft summaries, review pending checks, approve discharge, and queue bed cleaning.",
            "Follow-up Mgmt (/follow-ups): Track post-discharge follow-up visits and patient reminders.",
        ],
        secondary_route="/nursing",
        secondary_label="Open Nursing Tasks",
    ),
    _e(
        "admin-pharmacy-logistics",
        RoleName.ADMIN,
        "Pharmacy, Blood Bank, Equipment & Procurement",
        "How to manage pharmacy inventory, blood bank, equipment maintenance, and procurement?",
        ["pharmacy", "medicine", "batch", "expiry", "stock", "transaction", "blood", "equipment", "maintenance", "procurement", "vendor"],
        "Sidebar -> Resources & Logistics -> Medicine Catalogue",
        "/pharmacy",
        "Go to Medicine Catalogue",
        [
            "Medicine Catalogue (/pharmacy) & Stock Transactions (/pharmacy-transactions): Add medicine batches, dispense stock, and track low-stock or near-expiry alerts.",
            "Blood Bank (/blood-bank): Track blood group units and donation records.",
            "Equipment & Maint. (/equipment) & Procurement (/procurement): Manage equipment maintenance schedules and vendor purchase orders.",
        ],
        secondary_route="/pharmacy-transactions",
        secondary_label="Open Stock Transactions",
    ),
    _e(
        "admin-billing-ambulance-staff",
        RoleName.ADMIN,
        "Billing, Ambulance & Staff Shifts",
        "How to manage billing & insurance, ambulance fleet, and staff shift schedules?",
        ["bill", "billing", "invoice", "insurance", "payment", "ambulance", "transport", "vehicle", "staff", "shift", "shifts"],
        "Sidebar -> Resources & Logistics -> Billing & Insurance",
        "/billing",
        "Go to Billing & Insurance",
        [
            "Billing & Insurance (/billing): Generate itemized patient bills, track insurance claims, and record payments.",
            "Ambulance Fleet (/ambulance) & Transport Requests (/ambulance-requests): Register vehicles and dispatch emergency transports.",
            "Staff Directory (/staff) & Shift Schedule (/shifts): Schedule staff shifts, detect conflicts, and review workload redistribution.",
        ],
        secondary_route="/shifts",
        secondary_label="Open Shift Schedule",
    ),
    _e(
        "admin-ai-supervisor",
        RoleName.ADMIN,
        "AI Supervisor, AI Docs & Knowledge RAG",
        "How to run AI Supervisor workflows, AI documentation, and Knowledge Search (SOP PDFs)?",
        ["supervisor", "ai", "agent", "agents", "langgraph", "emergency", "approval", "documentation", "knowledge", "rag", "sop", "pdf"],
        "Sidebar -> Agentic AI -> AI Supervisor",
        "/ai-supervisor",
        "Go to AI Supervisor",
        [
            "AI Supervisor (/ai-supervisor) & AI Agent Fleet (/ai-agents): Scan operations, run Emergency Bed Coordination, and approve/reject AI plans.",
            "AI Documentation (/ai-documentation): Draft patient/handover summaries from verified clinical records.",
            "Knowledge Search (/knowledge-search): Upload approved hospital SOP PDFs and run role-filtered RAG search.",
        ],
        secondary_route="/knowledge-search",
        secondary_label="Open Knowledge Search",
    ),
    _e(
        "admin-notifications-reports-audit",
        RoleName.ADMIN,
        "Notifications, Complaints, Reports & Audit",
        "How to send patient notifications, handle complaints, export reports, and view audit logs?",
        ["send", "notification", "notifications", "announcement", "bulk", "complaint", "complaints", "report", "reports", "analytics", "audit", "log", "settings"],
        "Sidebar -> Governance -> Patient Notifications",
        "/admin-notifications",
        "Go to Patient Notifications",
        [
            "Patient Notifications (/admin-notifications) & Notifications (/notifications): Send single/bulk/broadcast messages to patients and review Admin alerts.",
            "Patient Complaints (/complaints): Assign and resolve escalated patient feedback.",
            "Reports & Analytics (/reports) & Audit Logs (/audit-logs): View operational analytics and full system audit trails.",
        ],
        secondary_route="/audit-logs",
        secondary_label="Open Audit Logs",
    ),

    # ==================== DOCTOR ONLY ====================
    _e(
        "doc-my-patients",
        RoleName.DOCTOR,
        "My Assigned Patients",
        "How do I view my assigned patients and update my own duty availability?",
        ["assigned", "patient", "patients", "availability", "status", "busy", "off_duty", "profile", "my", "intake"],
        "Sidebar -> Patient Journey -> Patients / Doctors Directory",
        "/patients",
        "Go to My Patients",
        [
            "Open Patient Journey -> Patients (/patients) or Doctor Assignments (/doctor-assignments) to view strictly the patients assigned to you.",
            "Open Patient Intake (/patient-intake) to inspect intake notes and uploaded documents for your patients.",
            "Open Doctors Directory (/doctors) to check your load and update your own duty availability (Available, Busy, Off Duty).",
        ],
        secondary_route="/doctors",
        secondary_label="Open My Doctor Profile",
    ),
    _e(
        "doc-triage-routing-opd",
        RoleName.DOCTOR,
        "Triage, Routing & OPD Queue",
        "How do I confirm clinical triage priority, check department routing, or view OPD queue?",
        ["triage", "vitals", "priority", "confirm", "critical", "urgent", "routine", "routing", "opd", "token"],
        "Sidebar -> Patient Journey -> Triage Queue",
        "/triage",
        "Go to Triage Queue",
        [
            "Open Patient Journey -> Triage Queue (/triage) to review nurse observations/vitals and confirm final clinical priority.",
            "Use Department Routing (/department-routing) or OPD Queue & Tokens (/opd-queue) to inspect department queue status.",
        ],
        secondary_route="/opd-queue",
        secondary_label="Open OPD Queue",
    ),
    _e(
        "doc-appointments-labs",
        RoleName.DOCTOR,
        "Appointments & Diagnostics",
        "How do I view my appointments and order or review diagnostic lab reports?",
        ["appointment", "appointments", "lab", "laboratory", "test", "diagnostic", "diagnostics", "report", "order"],
        "Sidebar -> Clinical & Wards -> Diagnostics & Lab",
        "/laboratory",
        "Go to Diagnostics & Lab",
        [
            "Open Patient Journey -> Appointments (/appointments) to view consultations scheduled strictly for you.",
            "Open Clinical & Wards -> Diagnostics & Lab (/laboratory) to order diagnostic tests for your assigned patients and view verified reports.",
        ],
        secondary_route="/appointments",
        secondary_label="Open My Appointments",
    ),
    _e(
        "doc-nursing-discharge-aidocs",
        RoleName.DOCTOR,
        "Nursing, Discharge & AI Documentation",
        "How do I check nursing notes, draft clinical summaries, and finalize discharge for my patients?",
        ["nursing", "discharge", "summary", "ai documentation", "handover", "follow-up", "notes"],
        "Sidebar -> Clinical & Wards -> Discharge Mgmt",
        "/discharge",
        "Go to Discharge Mgmt",
        [
            "Open Nursing Tasks (/nursing) to review ward vitals and nursing notes for your patients.",
            "Open Discharge Mgmt (/discharge) or AI Documentation (/ai-documentation) to generate, edit, and approve discharge summaries and follow-ups (/follow-ups).",
        ],
        secondary_route="/ai-documentation",
        secondary_label="Open AI Documentation",
    ),
    _e(
        "doc-beds-blood-supervisor",
        RoleName.DOCTOR,
        "Beds, Blood Bank & AI Supervisor",
        "How do I check ward/ICU beds, blood bank stock, or start an Emergency Bed workflow?",
        ["bed", "beds", "ward", "icu", "allocate", "blood", "emergency", "supervisor", "ai"],
        "Sidebar -> Clinical & Wards -> Beds & Wards",
        "/beds",
        "Go to Beds & Wards",
        [
            "Open Clinical & Wards -> Beds & Wards (/beds) or Bed History (/bed-history) to inspect bed availability for your admissions.",
            "Check Blood Bank (/blood-bank) for blood unit availability.",
            "Open AI Supervisor (/ai-supervisor) or AI Agent Fleet (/ai-agents) to run Emergency Bed Coordination and approve proposed plans.",
        ],
        secondary_route="/ai-supervisor",
        secondary_label="Open AI Supervisor",
    ),
    _e(
        "doc-knowledge-settings",
        RoleName.DOCTOR,
        "Clinical SOPs, Notifications & Settings",
        "How do I search clinical SOPs, view notifications, or change my password?",
        ["sop", "protocol", "knowledge", "rag", "notification", "password", "settings"],
        "Sidebar -> Agentic AI -> Knowledge Search",
        "/knowledge-search",
        "Go to Knowledge Search",
        [
            "Open Agentic AI -> Knowledge Search (/knowledge-search) to query clinical protocols authorized for Doctors.",
            "Open Notifications (/notifications) for patient/lab alerts, or Settings (/settings) to update your password.",
        ],
        secondary_route="/settings",
        secondary_label="Open Settings",
    ),

    # ==================== NURSE ONLY ====================
    _e(
        "nurse-triage-vitals",
        RoleName.NURSE,
        "Triage, Intake & Nursing Tasks",
        "How do I record patient vitals, triage observations, intake details, and nursing tasks?",
        ["triage", "nursing", "vitals", "bp", "hr", "spo2", "observation", "task", "intake", "patient"],
        "Sidebar -> Clinical & Wards -> Nursing Tasks",
        "/nursing",
        "Go to Nursing Tasks",
        [
            "Open Patient Journey -> Patient Intake (/patient-intake) to record allergies, medications, and arrival mode.",
            "Open Triage Queue (/triage) to enter BP, HR, SpO2, symptoms, and staff-recommended priority.",
            "Open Nursing Tasks (/nursing) to record ongoing ward vitals and intake/output charts.",
        ],
        secondary_route="/triage",
        secondary_label="Open Triage Queue",
    ),
    _e(
        "nurse-beds-cleaning",
        RoleName.NURSE,
        "Beds & Cleaning Clearance",
        "How do I allocate a bed or mark a discharged bed as clean and available?",
        ["bed", "beds", "ward", "allocate", "clean", "cleaning", "clearance", "release", "history"],
        "Sidebar -> Clinical & Wards -> Beds & Wards",
        "/beds",
        "Go to Beds & Wards",
        [
            "Open Clinical & Wards -> Beds & Wards (/beds) (or Bed History at /bed-history).",
            "To place a patient, click Allocate Bed on an Available & Clean bed.",
            "When a discharged bed shows cleaning_required, click Mark Bed Clean once sanitization is complete.",
        ],
    ),
    _e(
        "nurse-labs-appointments-discharge",
        RoleName.NURSE,
        "Labs, Appointments, OPD, Blood Bank & Discharge",
        "How do I monitor labs, OPD queue, blood bank, and assist with discharge?",
        ["lab", "diagnostic", "appointment", "opd", "blood", "discharge", "follow-up", "doctor assignment", "routing"],
        "Sidebar -> Clinical & Wards -> Diagnostics & Lab",
        "/laboratory",
        "Go to Diagnostics & Lab",
        [
            "Check Diagnostics & Lab (/laboratory) and Blood Bank (/blood-bank) for ward patient orders and blood units.",
            "Check OPD Queue (/opd-queue), Appointments (/appointments), Department Routing (/department-routing), and Doctor Assignments (/doctor-assignments).",
            "Use Discharge Mgmt (/discharge) and Follow-up Mgmt (/follow-ups) for ward discharge checklists.",
        ],
        secondary_route="/discharge",
        secondary_label="Open Discharge Mgmt",
    ),
    _e(
        "nurse-shifts-docs-knowledge",
        RoleName.NURSE,
        "Shifts, AI Docs & SOP Search",
        "How do I check nursing shifts, draft handover notes, or search hospital SOPs?",
        ["shift", "shifts", "staff", "handover", "ai documentation", "sop", "knowledge", "settings"],
        "Sidebar -> Resources & Logistics -> Shift Schedule",
        "/shifts",
        "Go to Shift Schedule",
        [
            "Open Staff Directory (/staff) and Shift Schedule (/shifts) to view nursing duty shifts.",
            "Use AI Documentation (/ai-documentation) for shift handover drafts and Knowledge Search (/knowledge-search) for nursing SOPs.",
        ],
        secondary_route="/knowledge-search",
        secondary_label="Open Knowledge Search",
    ),

    # ==================== RECEPTIONIST ONLY ====================
    _e(
        "rec-register-opd",
        RoleName.RECEPTIONIST,
        "Registration, Intake & OPD Tokens",
        "How do I register a new patient, check intake, and issue an OPD queue token?",
        ["register", "patient", "patients", "opd", "token", "queue", "intake", "visit", "routing"],
        "Sidebar -> Patient Journey -> Patients",
        "/patients",
        "Go to Patients",
        [
            "Open Patient Journey -> Patients (/patients) and click Register Patient (ensure unique email and 10-digit phone).",
            "Open Patient Intake (/patient-intake) and Department Routing (/department-routing) to check intake completeness and routing.",
            "Open OPD Queue & Tokens (/opd-queue) to generate a consultation queue token.",
        ],
        secondary_route="/opd-queue",
        secondary_label="Open OPD Queue & Tokens",
    ),
    _e(
        "rec-appointments-doctors-beds",
        RoleName.RECEPTIONIST,
        "Appointments, Doctors & Beds",
        "How do I book appointments, check doctor availability, or view ward bed availability?",
        ["appointment", "appointments", "book", "slot", "conflict", "doctor", "doctors", "bed", "beds", "follow-up"],
        "Sidebar -> Patient Journey -> Appointments",
        "/appointments",
        "Go to Appointments",
        [
            "Open Patient Journey -> Appointments (/appointments) to book, reschedule, or resolve scheduling conflicts.",
            "Check Doctors Directory (/doctors) for specialist availability and Beds & Wards (/beds) / Bed History (/bed-history) for bed status.",
            "Manage post-discharge reminders in Follow-up Mgmt (/follow-ups).",
        ],
        secondary_route="/beds",
        secondary_label="Open Beds & Wards",
    ),
    _e(
        "rec-billing-ambulance-complaints",
        RoleName.RECEPTIONIST,
        "Billing, Ambulance & Complaints",
        "How do I generate bills, dispatch an ambulance, or log patient complaints?",
        ["bill", "billing", "payment", "receipt", "insurance", "ambulance", "transport", "complaint", "complaints", "settings"],
        "Sidebar -> Resources & Logistics -> Billing & Insurance",
        "/billing",
        "Go to Billing & Insurance",
        [
            "Open Billing & Insurance (/billing) to add service line items, insurance coverage, and mark payments Paid.",
            "Open Ambulance Fleet (/ambulance) and Transport Requests (/ambulance-requests) to dispatch vehicles.",
            "Open Patient Complaints (/complaints) to register and track patient service issues.",
        ],
        secondary_route="/ambulance-requests",
        secondary_label="Open Transport Requests",
    ),

    # ==================== PHARMACIST ONLY ====================
    _e(
        "pharm-inventory",
        RoleName.PHARMACIST,
        "Pharmacy & Batches",
        "How do I add medicine batches, dispense stock, and monitor expiry alerts?",
        ["pharmacy", "medicine", "batch", "stock", "dispense", "expiry", "low", "transaction"],
        "Sidebar -> Resources & Logistics -> Medicine Catalogue",
        "/pharmacy",
        "Go to Medicine Catalogue",
        [
            "Open Resources & Logistics -> Medicine Catalogue (/pharmacy).",
            "Inspect low-stock warnings and near-expiry (45-day) alerts.",
            "Click Add Batch / Stock-In for incoming stock, or Dispense / Stock-Out to issue medicines in FEFO order.",
            "Inspect Stock Transactions (/pharmacy-transactions) for complete batch movement logs.",
        ],
        secondary_route="/pharmacy-transactions",
        secondary_label="Open Stock Transactions",
    ),
    _e(
        "pharm-procurement-reports-sop",
        RoleName.PHARMACIST,
        "Procurement, Reports & Pharmacy SOPs",
        "How do I raise reorder requests, view pharmacy reports, or search Cold-Chain SOPs?",
        ["procurement", "reorder", "supplier", "vendor", "sop", "knowledge", "report", "reports", "notification", "settings"],
        "Sidebar -> Resources & Logistics -> Procurement",
        "/procurement",
        "Go to Procurement",
        [
            "Open Resources & Logistics -> Procurement (/procurement) to create vendor purchase requests for low-stock medicines.",
            "Open Reports & Analytics (/reports) for inventory reports and Knowledge Search (/knowledge-search) for Pharmacy SOPs.",
        ],
        secondary_route="/knowledge-search",
        secondary_label="Open Knowledge Search",
    ),

    # ==================== LAB STAFF ONLY ====================
    _e(
        "lab-orders-reports",
        RoleName.LAB_STAFF,
        "Diagnostics & Reports",
        "How do I process lab test requests, assign technicians/equipment, and verify reports?",
        ["lab", "laboratory", "test", "diagnostic", "diagnostics", "report", "result", "technician", "equipment", "delay", "patient"],
        "Sidebar -> Clinical & Wards -> Diagnostics & Lab",
        "/laboratory",
        "Go to Diagnostics & Lab",
        [
            "Open Clinical & Wards -> Diagnostics & Lab (/laboratory) to view Pending and Processing diagnostic requests.",
            "Assign available technicians and equipment slots, or flag delays if an instrument is under maintenance.",
            "Click Record Report to enter findings and verify the report (notifying doctor and patient automatically).",
            "Check Patients (/patients) when verifying patient test demographics.",
        ],
    ),
    _e(
        "lab-blood-equipment-sop",
        RoleName.LAB_STAFF,
        "Blood Bank, Equipment & Lab SOPs",
        "How do I manage blood bank stock, lab equipment maintenance, or search lab SOPs?",
        ["blood", "donor", "crossmatch", "equipment", "maintenance", "sop", "knowledge", "notification", "settings"],
        "Sidebar -> Resources & Logistics -> Blood Bank",
        "/blood-bank",
        "Go to Blood Bank",
        [
            "Open Resources & Logistics -> Blood Bank (/blood-bank) to manage blood group units and donation records.",
            "Open Equipment & Maint. (/equipment) to schedule or resolve equipment maintenance work orders.",
            "Open Knowledge Search (/knowledge-search) for laboratory SOPs.",
        ],
        secondary_route="/equipment",
        secondary_label="Open Equipment & Maint.",
    ),

    # ==================== HOSPITAL MANAGER ONLY ====================
    _e(
        "mgr-supervisor-beds",
        RoleName.HOSPITAL_MANAGER,
        "AI Supervisor & Bed Capacity",
        "How do I monitor ICU/ward capacity, run AI Supervisor plans, and manage beds?",
        ["supervisor", "ai", "agent", "bed", "beds", "icu", "allocate", "replan", "emergency", "approval", "doctor", "appointment"],
        "Sidebar -> Agentic AI -> AI Supervisor",
        "/ai-supervisor",
        "Go to AI Supervisor",
        [
            "Open AI Supervisor (/ai-supervisor) & AI Agent Fleet (/ai-agents) to run operational scans, trigger Emergency Bed Coordination, and approve/reject AI plans.",
            "Open Beds & Wards (/beds) & Bed History (/bed-history) to monitor capacity and allocate clean beds.",
            "Manage Doctor Directory (/doctors), Doctor Assignments (/doctor-assignments), Department Routing (/department-routing), and Appointments (/appointments).",
        ],
        secondary_route="/beds",
        secondary_label="Go to Beds & Wards",
    ),
    _e(
        "mgr-shifts-logistics",
        RoleName.HOSPITAL_MANAGER,
        "Staff Shifts, Billing, Ambulance & Logistics",
        "How do I manage staff shifts, billing, ambulance fleet, blood bank, equipment, and procurement?",
        ["shift", "shifts", "staff", "workload", "replacement", "bill", "billing", "ambulance", "transport", "blood", "equipment", "procurement", "discharge"],
        "Sidebar -> Resources & Logistics -> Shift Schedule",
        "/shifts",
        "Go to Shift Schedule",
        [
            "Open Staff Directory (/staff) and Shift Schedule (/shifts) to resolve shift conflicts and rebalance staff workload.",
            "Monitor Billing & Insurance (/billing), Ambulance Fleet (/ambulance), Blood Bank (/blood-bank), Equipment (/equipment), Procurement (/procurement), and Discharge Mgmt (/discharge).",
        ],
        secondary_route="/billing",
        secondary_label="Open Billing & Insurance",
    ),
    _e(
        "mgr-reports-notifications-audit",
        RoleName.HOSPITAL_MANAGER,
        "Reports, Patient Notifications, SOPs & Audit Logs",
        "How do I export analytics reports, send patient notifications, manage complaints, or view audit logs?",
        ["report", "reports", "analytics", "notification", "notifications", "complaint", "complaints", "audit", "knowledge", "sop", "settings"],
        "Sidebar -> Governance -> Reports & Analytics",
        "/reports",
        "Go to Reports & Analytics",
        [
            "Open Reports & Analytics (/reports) to filter operational KPIs and export department reports.",
            "Open Patient Notifications (/admin-notifications) to send announcements, Patient Complaints (/complaints) for SLA tracking, and Audit Logs (/audit-logs) for governance.",
            "Upload or search approved SOP PDFs via Knowledge Search (/knowledge-search) and draft summaries in AI Documentation (/ai-documentation).",
        ],
        secondary_route="/audit-logs",
        secondary_label="Open Audit Logs",
    ),
]

_STOP_WORDS = {
    "how", "to", "do", "i", "the", "a", "an", "in", "on", "of", "for", "and",
    "or", "is", "are", "can", "my", "me", "please", "tell", "show", "where", "what",
}


def get_guides_for_role(user_role: str) -> List[Dict]:
    """Return ONLY workflow guides belonging exclusively to the authenticated user's role."""
    return [g for g in ROLE_GUIDE_ENTRIES if g["role"] == user_role]


def search_role_guides(query: str, user_role: str, limit: int = 5) -> Dict:
    """Rank role-exclusive workflows & navigation steps for a natural-language question."""
    allowed = get_guides_for_role(user_role)
    cleaned = re.sub(r"[^a-z0-9\s\-]", " ", (query or "").lower()).strip()
    tokens = [t for t in cleaned.split() if t and t not in _STOP_WORDS]

    if not tokens:
        return {
            "query": query,
            "role": user_role,
            "matches": allowed[:limit],
            "fallback_note": None,
        }

    scored = []
    for entry in allowed:
        kw_set = {k.lower() for k in entry["keywords"]}
        q_text = entry["question"].lower()
        cat_text = entry["category"].lower()
        steps_text = " ".join(entry["steps"]).lower()

        score = 0
        for tok in tokens:
            if tok in kw_set:
                score += 6
            elif any(tok in kw or kw in tok for kw in kw_set):
                score += 4
            if tok in q_text:
                score += 3
            if tok in cat_text:
                score += 2
            if tok in steps_text:
                score += 1

        if cleaned in q_text:
            score += 8

        if score > 0:
            scored.append((score, entry))

    scored.sort(key=lambda item: item[0], reverse=True)
    matches = [item[1] for item in scored[:limit]]

    fallback_note: Optional[str] = None
    if not matches:
        fallback_note = (
            f"Showing only workflows authorized for your logged-in role ({user_role}). "
            f"Operations belonging to other roles are kept separate and restricted."
        )
        matches = allowed[:3]

    return {
        "query": query,
        "role": user_role,
        "matches": matches,
        "fallback_note": fallback_note,
    }


def read_role_guide_markdown(user_role: Optional[str] = None) -> str:
    """Generate role-isolated Markdown guide containing ONLY the logged-in user's role workflows."""
    if not user_role:
        return "# MEDIOPS Role-Based User Guide\n\nSign in to view guides tailored to your role."

    guides = get_guides_for_role(user_role)
    lines = [
        f"# MEDIOPS User & Navigation Guide — Role: {user_role}",
        "",
        f"This guide contains workflows, navigation paths, and direct links authorized strictly for **{user_role}**.",
        "",
    ]
    for idx, g in enumerate(guides, start=1):
        lines.append(f"## {idx}. {g['question']}")
        lines.append(f"- **Category:** {g['category']}")
        lines.append(f"- **Navigation Path:** `{g['nav_path']}`")
        lines.append(f"- **Direct Route:** `{g['route']}`")
        if g.get("secondary_route"):
            lines.append(f"- **Related Link:** `{g['secondary_route']}` ({g['secondary_label']})")
        lines.append("- **Steps:**")
        for s_idx, step in enumerate(g["steps"], start=1):
            lines.append(f"  {s_idx}. {step}")
        lines.append("")
    return "\n".join(lines)


def _deterministic_role_chat_reply(message: str, user_role: str, matches: List[Dict], out_of_role: bool) -> str:
    if out_of_role:
        intro = (
            f"You are currently signed in as **{user_role}**. That task belongs to a different hospital role and is kept separate from your workspace.\n\n"
            f"Here are the related workflows you can perform as **{user_role}**:"
        )
    elif matches:
        top = matches[0]
        numbered = "\n".join(f"{i}. {s}" for i, s in enumerate(top["steps"], start=1))
        return (
            f"**{top['question']}**\n"
            f"Navigation: `{top['nav_path']}` (Route: `{top['route']}`)\n\n"
            f"{numbered}\n\n"
            f"Use the **{top['button_label']}** button below to open that page directly."
        )
    else:
        intro = f"Here are the main MEDIOPS workflows available for **{user_role}**:"

    lines = [intro]
    for m in matches[:3]:
        lines.append(f"- **{m['question']}** -> `{m['nav_path']}` (`{m['route']}`)")
    return "\n".join(lines)


def chat_with_role_assistant(
    *,
    message: str,
    user_role: str,
    history: Optional[List[Dict[str, str]]] = None,
) -> Dict:
    """Role-strict MEDIOPS chatbot powered by OpenRouter (with deterministic role-isolated fallback)."""
    allowed = get_guides_for_role(user_role)
    search_res = search_role_guides(message, user_role, limit=3)
    matches = search_res["matches"]

    # Detect obvious cross-role requests ONLY when a role genuinely lacks access
    q_low = (message or "").lower()
    out_of_role = False
    if user_role == RoleName.PATIENT and any(
        w in q_low for w in ("approve doctor", "allocate bed", "add medicine", "audit log", "send bulk", "create user", "triage queue")
    ):
        out_of_role = True
    elif user_role == RoleName.DOCTOR and any(
        w in q_low for w in ("approve doctor", "registration request", "audit log", "send patient notification", "create user", "pharmacy stock")
    ):
        out_of_role = True

    role_context_lines = []
    for g in allowed:
        steps_joined = " | ".join(f"{i+1}) {s}" for i, s in enumerate(g["steps"]))
        sec_info = f" | Related: {g['secondary_route']} ({g['secondary_label']})" if g.get("secondary_route") else ""
        role_context_lines.append(
            f"- Topic ({g['category']}): {g['question']}\n  Nav: {g['nav_path']}\n  Route: {g['route']}{sec_info}\n  Steps: {steps_joined}"
        )
    role_context = "\n".join(role_context_lines)

    system_prompt = (
        f"You are the official MEDIOPS Hospital Assistant serving a logged-in '{user_role}' user.\n"
        f"STRICT SEPARATION & ACCURACY RULES:\n"
        f"1. ONLY answer about workflows, pages, and routes listed under AUTHORIZED {user_role.upper()} WORKFLOWS below — every module in that list IS authorized for '{user_role}'.\n"
        f"2. NEVER tell '{user_role}' that an item present in AUTHORIZED {user_role.upper()} WORKFLOWS is outside their scope.\n"
        f"3. NEVER describe or suggest pages from OTHER roles not listed below (for example, do NOT reveal Admin-only approvals/audit logs to Doctors or Patients).\n"
        f"4. Always give clear numbered steps citing the exact sidebar path and route from the list below.\n"
        f"5. Never diagnose diseases or prescribe medications.\n\n"
        f"AUTHORIZED {user_role.upper()} WORKFLOWS:\n{role_context}"
    )

    settings = get_settings()
    ai_mode = "local_fallback"
    reply_text = ""

    if settings.OPENROUTER_API_KEY and not out_of_role:
        chat_messages = [{"role": "system", "content": system_prompt}]
        for turn in (history or [])[-6:]:
            t_role = turn.get("role")
            t_text = (turn.get("content") or "").strip()
            if t_role in {"user", "assistant"} and t_text:
                chat_messages.append({"role": t_role, "content": t_text[:1000]})
        chat_messages.append({"role": "user", "content": message.strip()})

        try:
            resp = httpx.post(
                f"{settings.OPENROUTER_BASE_URL.rstrip('/')}/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.OPENROUTER_API_KEY}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": "http://localhost:5173",
                    "X-Title": "MEDIOPS Hospital Assistant",
                },
                json={
                    "model": settings.OPENROUTER_MODEL,
                    "messages": chat_messages,
                    "temperature": 0.2,
                    "max_tokens": 500,
                },
                timeout=20.0,
            )
            if resp.status_code == 200:
                data = resp.json()
                content = data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
                if content:
                    reply_text = content
                    ai_mode = f"openrouter ({settings.OPENROUTER_MODEL})"
            else:
                logger.warning("OpenRouter returned %s: %s", resp.status_code, resp.text[:200])
        except httpx.HTTPError as exc:
            logger.warning("OpenRouter request failed (%s); using deterministic fallback.", exc)

    if not reply_text:
        reply_text = _deterministic_role_chat_reply(message, user_role, matches, out_of_role)

    suggested_links = [
        {
            "id": m["id"],
            "question": m["question"],
            "nav_path": m["nav_path"],
            "route": m["route"],
            "button_label": m["button_label"],
            "secondary_route": m.get("secondary_route"),
            "secondary_label": m.get("secondary_label"),
        }
        for m in matches[:2]
    ]

    return {
        "role": user_role,
        "reply": reply_text,
        "ai_mode": ai_mode,
        "out_of_role": out_of_role,
        "suggested_links": suggested_links,
    }
