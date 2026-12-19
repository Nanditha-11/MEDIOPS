from datetime import date, datetime, timedelta, timezone
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.permissions import (
    RoleName,
    get_current_doctor_profile,
    get_current_user,
    get_doctor_allowed_patient_ids,
    get_user_role_name,
)
from app.database.connection import get_db
from app.models import (
    AgentRun, Ambulance, Appointment, AuditLog, Bed, Department,
    DiagnosticOrder, Doctor, Equipment, FollowUpAppointment, HumanApproval,
    Medicine, Patient, Staff, Visit, Ward,
)
from app.models.auth import User
from app.services.staff_availability import compute_staff_availability

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/summary")
def get_dashboard_summary(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    today = date.today()
    start_day = datetime.combine(today, datetime.min.time()).replace(tzinfo=timezone.utc)
    end_day = start_day + timedelta(days=1)

    is_doctor = get_user_role_name(user) == RoleName.DOCTOR
    my_doc = get_current_doctor_profile(user, db) if is_doctor else None
    allowed_ids = (get_doctor_allowed_patient_ids(user, db) or set()) if is_doctor else None

    if is_doctor:
        total_patients = (
            db.query(Patient).filter(Patient.is_archived.is_(False), Patient.id.in_(allowed_ids)).count()
            if allowed_ids
            else 0
        )
        if my_doc:
            todays_appointments = (
                db.query(Appointment)
                .filter(
                    Appointment.doctor_id == my_doc.id,
                    Appointment.status == "scheduled",
                    Appointment.scheduled_at >= start_day,
                    Appointment.scheduled_at < end_day,
                )
                .count()
            )
            if todays_appointments == 0:
                todays_appointments = db.query(Appointment).filter(
                    Appointment.doctor_id == my_doc.id, Appointment.status == "scheduled"
                ).count()
        else:
            todays_appointments = 0
        available_doctors = 1 if (my_doc and my_doc.availability_status == "available") else 0
        active_patients = (
            db.query(Visit).filter(Visit.status.in_(["active", "admitted"]), Visit.patient_id.in_(allowed_ids)).count()
            if allowed_ids
            else 0
        )
        admitted_patients = (
            db.query(Visit).filter(Visit.status == "admitted", Visit.patient_id.in_(allowed_ids)).count()
            if allowed_ids
            else 0
        )
        pending_discharges = admitted_patients
        pending_follow_ups = (
            db.query(FollowUpAppointment)
            .filter(FollowUpAppointment.status == "scheduled", FollowUpAppointment.patient_id.in_(allowed_ids))
            .count()
            if allowed_ids
            else 0
        )
        pending_lab_requests = (
            db.query(DiagnosticOrder)
            .filter(DiagnosticOrder.status.in_(["pending", "processing", "delayed"]), DiagnosticOrder.patient_id.in_(allowed_ids))
            .count()
            if allowed_ids
            else 0
        )
    else:
        total_patients = db.query(Patient).filter(Patient.is_archived.is_(False)).count()
        todays_appointments = (
            db.query(Appointment)
            .filter(Appointment.status == "scheduled", Appointment.scheduled_at >= start_day, Appointment.scheduled_at < end_day)
            .count()
        )
        if todays_appointments == 0:
            todays_appointments = db.query(Appointment).filter(Appointment.status == "scheduled").count()

        available_doctors = db.query(Doctor).filter(Doctor.is_active.is_(True), Doctor.availability_status == "available").count()
        active_patients = db.query(Visit).filter(Visit.status.in_(["active", "admitted"])).count()
        admitted_patients = db.query(Visit).filter(Visit.status == "admitted").count()
        pending_discharges = db.query(Visit).filter(Visit.status == "admitted").count()
        pending_follow_ups = db.query(FollowUpAppointment).filter(FollowUpAppointment.status == "scheduled").count()
        pending_lab_requests = db.query(DiagnosticOrder).filter(DiagnosticOrder.status.in_(["pending", "processing", "delayed"])).count()

    available_beds = db.query(Bed).filter(Bed.status == "available").count()
    occupied_beds = db.query(Bed).filter(Bed.status == "occupied").count()
    maintenance_beds = db.query(Bed).filter(Bed.status == "maintenance").count()
    icu_ward_ids = [w.id for w in db.query(Ward).filter(Ward.ward_type == "ICU").all()]
    icu_available = db.query(Bed).filter(Bed.ward_id.in_(icu_ward_ids), Bed.status == "available").count() if icu_ward_ids else 0
    active_staff_rows = db.query(Staff).filter(Staff.is_active.is_(True)).all()
    staff_statuses = [compute_staff_availability(db, s)["effective_status"] for s in active_staff_rows]
    available_staff = sum(1 for st in staff_statuses if st in {"available", "on_shift"})
    on_shift_staff = sum(1 for st in staff_statuses if st == "on_shift")
    ready_for_discharge_count = db.query(Visit).filter(Visit.status != "discharged", Visit.discharge_status == "ready_for_discharge").count()
    discharge_pending_approval_count = db.query(Visit).filter(Visit.status != "discharged", Visit.discharge_status == "discharge_approval_pending").count()
    equipment_alerts = db.query(Equipment).filter(Equipment.status != "operational").count()
    available_ambulances = db.query(Ambulance).filter(Ambulance.is_active.is_(True), Ambulance.availability_status == "available").count()

    # Pharmacy low stock & near-expiry alerts
    near_cutoff = today + timedelta(days=45)
    medicines = db.query(Medicine).all()
    low_stock_count = 0
    pharmacy_alerts = []
    for med in medicines:
        usable = sum(b.quantity for b in med.batches if b.expiry_date >= today)
        if usable <= med.reorder_level:
            low_stock_count += 1
        for b in med.batches:
            if b.quantity <= med.reorder_level:
                pharmacy_alerts.append({
                    "medicine_name": med.name,
                    "batch_number": b.batch_number,
                    "quantity": b.quantity,
                    "expiry_date": str(b.expiry_date),
                    "alert_type": "low_stock",
                })
            if b.quantity > 0 and b.expiry_date <= near_cutoff:
                pharmacy_alerts.append({
                    "medicine_name": med.name,
                    "batch_number": b.batch_number,
                    "quantity": b.quantity,
                    "expiry_date": str(b.expiry_date),
                    "alert_type": "expired" if b.expiry_date < today else "near_expiry",
                })

    # Admission chart by department
    depts = db.query(Department).all()
    admission_chart = []
    for d in depts:
        q_v = db.query(Visit).filter(Visit.department_id == d.id)
        if is_doctor:
            q_v = q_v.filter(Visit.patient_id.in_(allowed_ids)) if allowed_ids else q_v.filter(Visit.id == -1)
        cnt = q_v.count()
        if cnt > 0:
            admission_chart.append({"label": d.name, "value": cnt})

    # Appointment overview by status
    appt_statuses = ["scheduled", "completed", "cancelled", "no_show"]
    appointment_overview = []
    for st in appt_statuses:
        q_a = db.query(Appointment).filter(Appointment.status == st)
        if is_doctor:
            q_a = q_a.filter(Appointment.doctor_id == my_doc.id) if my_doc else q_a.filter(Appointment.id == -1)
        appointment_overview.append({"label": st.replace("_", " ").title(), "value": q_a.count()})

    # AI operational alerts & pending approvals
    if is_doctor:
        pending_approvals = []
        recent_runs = db.query(AgentRun).order_by(AgentRun.started_at.desc()).limit(3).all()
        ai_alerts = [
            {
                "id": r.id,
                "title": f"{r.agent_name} ({r.run_code})",
                "description": f"Workflow {r.workflow_type.replace('_', ' ')} status: {r.status}",
                "status": r.status,
            }
            for r in recent_runs
        ]
    else:
        pending_approvals = db.query(HumanApproval).filter(HumanApproval.status == "pending").order_by(HumanApproval.created_at.desc()).limit(5).all()
        ai_alerts = [
            {
                "id": ap.id,
                "title": ap.title,
                "description": ap.summary,
                "status": ap.status,
            }
            for ap in pending_approvals
        ]
        if not ai_alerts:
            recent_runs = db.query(AgentRun).order_by(AgentRun.started_at.desc()).limit(3).all()
            for r in recent_runs:
                ai_alerts.append({
                    "id": r.id,
                    "title": f"{r.agent_name} ({r.run_code})",
                    "description": f"Workflow {r.workflow_type.replace('_', ' ')} status: {r.status}",
                    "status": r.status,
                })

    # Recent hospital activities
    q_logs = db.query(AuditLog)
    if is_doctor:
        q_logs = q_logs.filter(AuditLog.user_id == user.id)
    recent_logs = q_logs.order_by(AuditLog.created_at.desc()).limit(8).all()
    recent_activities = [
        {
            "action": l.action,
            "details": l.details or f"{l.resource_type} {l.resource_id or ''}",
            "username": l.username,
            "created_at": l.created_at.isoformat() if l.created_at else None,
        }
        for l in recent_logs
    ]

    return {
        "summary": {
            "total_patients": total_patients,
            "active_patients": active_patients,
            "admitted_patients": admitted_patients,
            "todays_appointments": todays_appointments,
            "available_doctors": available_doctors,
            "available_beds": available_beds,
            "occupied_beds": occupied_beds,
            "maintenance_beds": maintenance_beds,
            "icu_available": icu_available,
            "pending_lab_requests": pending_lab_requests,
            "low_stock_medicines": low_stock_count,
            "available_staff": available_staff,
            "total_active_staff": len(active_staff_rows),
            "unavailable_staff": max(0, len(active_staff_rows) - available_staff),
            "on_shift_staff": on_shift_staff,
            "available_ambulances": available_ambulances,
            "pending_discharges": pending_discharges,
            "ready_for_discharge_count": ready_for_discharge_count,
            "discharge_pending_approval_count": discharge_pending_approval_count,
            "pending_follow_ups": pending_follow_ups,
            "pending_ai_approvals": len(pending_approvals),
            "equipment_alerts": equipment_alerts,
        },
        "admission_chart": admission_chart,
        "appointment_overview": appointment_overview,
        "pharmacy_alerts": pharmacy_alerts[:6],
        "ai_alerts": ai_alerts,
        "recent_activities": recent_activities,
        "pending_approvals_count": len(pending_approvals),
    }
