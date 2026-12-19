from datetime import datetime, timezone
import json
import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.supervisor.supervisor_graph import (
    MONITOR_STATE,
    execute_dynamic_replanning_workflow,
    execute_emergency_bed_workflow,
    run_continuous_hospital_monitor,
    run_hospital_operational_scan,
)
from app.core.permissions import RoleName, require_roles
from app.database.connection import get_db
from app.graph_db.neo4j_service import sync_hospital_graph
from app.llm.ollama_client import check_ollama_status
from app.models import (
    AgentRun, Bed, BedAllocation, Doctor, DoctorAssignment, HumanApproval, NursingTask, Patient, ResourceEvent, StaffShift, Visit,
)
from app.models.auth import User
from app.utils.audit import create_notification, log_audit
from app.services.notification_service import create_patient_notification

router = APIRouter(prefix="/supervisor", tags=["AI Supervisor Agent"])


class EmergencyBedWorkflowRequest(BaseModel):
    patient_id: int
    visit_id: Optional[int] = None
    preferred_ward_type: str = "ICU"
    required_specialty: str = "Cardiology"
    urgency_note: str = Field("Emergency bed placement requested", min_length=3)


class ApprovalDecisionRequest(BaseModel):
    reviewer_notes: Optional[str] = None


class DynamicReplanRequest(BaseModel):
    event_type: str = Field(..., pattern="^(doctor_unavailable|icu_full|equipment_faulty|staff_shortage|appointment_conflict)$")
    description: str = Field(..., min_length=5)


@router.get("/overview")
def get_supervisor_overview(
    _user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    runs = db.query(AgentRun).order_by(AgentRun.started_at.desc()).limit(25).all()
    approvals = db.query(HumanApproval).order_by(HumanApproval.created_at.desc()).limit(25).all()
    ollama_connected, ollama_detail = check_ollama_status()

    agent_catalog = [
        {"name": "Hospital Supervisor Agent", "role": "LangGraph Monitoring & Operational Coordination", "status": "online"},
        {"name": "Staff Coordination Agent", "role": "Shift conflicts, workload & staffing gaps", "status": "online"},
        {"name": "Patient Intake Agent", "role": "Detects incomplete intake fields", "status": "online"},
        {"name": "Triage Support Agent", "role": "Organizes vitals & queue for staff review", "status": "online"},
        {"name": "Department Routing Agent", "role": "Recommends optimal department routing", "status": "online"},
        {"name": "Doctor Assignment Agent", "role": "Suggests doctors by specialty & load", "status": "online"},
        {"name": "Diagnostic Coordination Agent", "role": "Monitors lab queues, equipment & delays", "status": "online"},
        {"name": "Bed Allocation Agent", "role": "Checks ICU/ward capacity & overflow options", "status": "online"},
        {"name": "Pharmacy Monitoring Agent", "role": "Low-stock & near-expiry detection", "status": "online"},
        {"name": "Discharge and Follow-up Agent", "role": "Checks discharge readiness & follow-ups", "status": "online"},
        {"name": "Ambulance Coordination Agent", "role": "Fleet readiness & dispatch checks", "status": "online"},
        {"name": "Knowledge Retrieval Agent", "role": "Role-filtered pgvector SOP RAG", "status": "online"},
    ]

    formatted_runs = []
    for r in runs:
        formatted_runs.append({
            "id": r.id,
            "run_code": r.run_code,
            "workflow_type": r.workflow_type,
            "agent_name": r.agent_name,
            "status": r.status,
            "ai_mode": r.ai_mode,
            "timeline": json.loads(r.timeline_json) if r.timeline_json else [],
            "conflicts": json.loads(r.conflicts_json) if r.conflicts_json else [],
            "suggested_plan": json.loads(r.suggested_plan_json) if r.suggested_plan_json else {},
            "started_at": r.started_at.isoformat() if r.started_at else None,
            "completed_at": r.completed_at.isoformat() if r.completed_at else None,
        })

    formatted_approvals = []
    for ap in approvals:
        req_user = db.query(User).filter(User.id == ap.requested_by_id).first() if ap.requested_by_id else None
        formatted_approvals.append({
            "id": ap.id,
            "agent_run_id": ap.agent_run_id,
            "title": ap.title,
            "summary": ap.summary,
            "action_type": ap.action_type,
            "proposed_plan": json.loads(ap.proposed_plan_json) if ap.proposed_plan_json else {},
            "status": ap.status,
            "requested_by_name": req_user.full_name if req_user else "System",
            "reviewer_notes": ap.reviewer_notes,
            "created_at": ap.created_at.isoformat() if ap.created_at else None,
            "reviewed_at": ap.reviewed_at.isoformat() if ap.reviewed_at else None,
        })

    return {
        "ai_mode": "ollama" if ollama_connected else "simulated",
        "ollama_detail": ollama_detail,
        "metrics": {
            "active_workflows": sum(1 for r in runs if r.status in {"running", "awaiting_approval"}),
            "completed_workflows": sum(1 for r in runs if r.status == "completed"),
            "failed_workflows": sum(1 for r in runs if r.status in {"failed", "rejected"}),
            "pending_approvals": sum(1 for a in approvals if a.status == "pending"),
        },
        "agents": agent_catalog,
        "runs": formatted_runs,
        "approvals": formatted_approvals,
    }


@router.post("/emergency-bed-workflow")
def trigger_emergency_bed_workflow(
    payload: EmergencyBedWorkflowRequest,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.NURSE, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    patient = db.query(Patient).filter(Patient.id == payload.patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")

    run = execute_emergency_bed_workflow(
        db=db,
        triggered_by=user,
        patient_id=payload.patient_id,
        visit_id=payload.visit_id,
        preferred_ward_type=payload.preferred_ward_type,
        required_specialty=payload.required_specialty,
        urgency_note=payload.urgency_note,
    )
    return {
        "id": run.id,
        "run_code": run.run_code,
        "workflow_type": run.workflow_type,
        "agent_name": run.agent_name,
        "status": run.status,
        "ai_mode": run.ai_mode,
        "timeline": json.loads(run.timeline_json),
        "conflicts": json.loads(run.conflicts_json or "[]"),
        "suggested_plan": json.loads(run.suggested_plan_json or "{}"),
    }


@router.post("/operational-scan")
def trigger_operational_scan(
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    run = run_hospital_operational_scan(db=db, triggered_by=user)
    return {
        "id": run.id,
        "run_code": run.run_code,
        "workflow_type": run.workflow_type,
        "status": run.status,
        "timeline": json.loads(run.timeline_json),
        "conflicts": json.loads(run.conflicts_json or "[]"),
    }


@router.post("/replan")
def trigger_dynamic_replan(
    payload: DynamicReplanRequest,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    run = execute_dynamic_replanning_workflow(
        db=db,
        triggered_by=user,
        event_type=payload.event_type,
        description=payload.description,
    )
    return {
        "id": run.id,
        "run_code": run.run_code,
        "workflow_type": run.workflow_type,
        "agent_name": run.agent_name,
        "status": run.status,
        "ai_mode": run.ai_mode,
        "timeline": json.loads(run.timeline_json),
        "conflicts": json.loads(run.conflicts_json or "[]"),
        "suggested_plan": json.loads(run.suggested_plan_json or "{}"),
    }


@router.get("/replanning-history")
def get_replanning_history(
    _user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    events = db.query(ResourceEvent).order_by(ResourceEvent.created_at.desc()).limit(30).all()
    runs = (
        db.query(AgentRun)
        .filter(AgentRun.workflow_type == "dynamic_replanning")
        .order_by(AgentRun.started_at.desc())
        .limit(20)
        .all()
    )
    return {
        "events": [
            {
                "id": e.id,
                "event_type": e.event_type,
                "severity": e.severity,
                "description": e.description,
                "resolved": e.resolved,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in events
        ],
        "runs": [
            {
                "id": r.id,
                "run_code": r.run_code,
                "status": r.status,
                "ai_mode": r.ai_mode,
                "conflicts": json.loads(r.conflicts_json or "[]"),
                "suggested_plan": json.loads(r.suggested_plan_json or "{}"),
                "started_at": r.started_at.isoformat() if r.started_at else None,
            }
            for r in runs
        ],
    }


@router.get("/monitor/status")
def get_monitor_status(
    _user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.HOSPITAL_MANAGER)),
):
    return MONITOR_STATE


@router.post("/monitor/run-once")
def trigger_monitor_cycle(
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    snapshot = run_continuous_hospital_monitor(db)
    log_audit(db, user, "SUPERVISOR_MONITOR_SWEEP", "SupervisorMonitor", "manual", f"Alerts={len(snapshot['last_alerts'])}")
    db.commit()
    return snapshot


@router.get("/graph")
def get_hospital_resource_graph(
    _user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    return sync_hospital_graph(db)


@router.post("/approvals/{approval_id}/approve")
def approve_ai_plan(
    approval_id: int,
    payload: ApprovalDecisionRequest,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    approval = db.query(HumanApproval).filter(HumanApproval.id == approval_id).first()
    if not approval:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    if approval.status != "pending":
        raise HTTPException(status_code=400, detail=f"Approval is already {approval.status}.")

    plan = json.loads(approval.proposed_plan_json)
    executed_actions = []

    if approval.action_type == "allocate_emergency_bed":
        bed_id = plan.get("recommended_bed_id")
        alt_bed_id = plan.get("alternative_bed_id")
        patient_id = plan.get("patient_id")
        visit_id = plan.get("visit_id")
        doctor_id = plan.get("recommended_doctor_id")
        nurse_id = plan.get("supporting_nurse_id")

        if patient_id and (bed_id or alt_bed_id):
            bed = db.query(Bed).filter(Bed.id == bed_id).first() if bed_id else None
            if not bed or bed.status != "available" or getattr(bed, "cleaning_status", "clean") != "clean":
                bed = db.query(Bed).filter(Bed.id == alt_bed_id).first() if alt_bed_id else None
            if bed and bed.status == "available" and getattr(bed, "cleaning_status", "clean") == "clean":
                bed.status = "occupied"
                alloc = BedAllocation(
                    bed_id=bed.id,
                    patient_id=patient_id,
                    visit_id=visit_id,
                    status="active",
                    allocated_by_id=user.id,
                    notes="AI Supervisor Approved",
                )
                db.add(alloc)
                db.flush()
                create_patient_notification(
                    db,
                    patient_id=patient_id,
                    notification_type="Bed Allocation",
                    title=f"Bed Allocated: {bed.bed_number}",
                    message=f"You have been assigned bed {bed.bed_number} in {bed.ward.name if bed.ward else 'Inpatient Ward'}.",
                    created_by=user.id,
                    source_module="bed_allocation",
                    reference_id=f"ALLOC-{alloc.id}",
                )
                executed_actions.append(f"Allocated bed {bed.bed_number}")

        if doctor_id and patient_id:
            if not visit_id:
                latest_visit = db.query(Visit).filter(Visit.patient_id == patient_id).order_by(Visit.admitted_at.desc()).first()
                visit_id = latest_visit.id if latest_visit else None
            if visit_id:
                doc = db.query(Doctor).filter(Doctor.id == doctor_id).first()
                if doc and doc.availability_status != "off_duty":
                    db.add(
                        DoctorAssignment(
                            visit_id=visit_id,
                            patient_id=patient_id,
                            doctor_id=doc.id,
                            assignment_reason="Approved from AI Supervisor emergency bed workflow",
                            status="active",
                            assigned_by_id=user.id,
                        )
                    )
                    executed_actions.append(f"Assigned {doc.full_name}")

        if nurse_id and patient_id:
            db.add(
                NursingTask(
                    patient_id=patient_id,
                    visit_id=visit_id,
                    assigned_nurse_id=nurse_id,
                    task_title="Emergency Bed Placement & Nursing Intake",
                    nursing_notes="Auto-assigned upon AI Supervisor emergency bed plan approval.",
                    priority="urgent",
                    status="pending",
                )
            )
            executed_actions.append(f"Assigned nurse support ({plan.get('supporting_nurse')})")

    elif approval.action_type == "dynamic_replan":
        ev_id = plan.get("resource_event_id")
        if ev_id:
            ev = db.query(ResourceEvent).filter(ResourceEvent.id == ev_id).first()
            if ev:
                ev.resolved = True
        if plan.get("shift_id") and plan.get("replacement_staff_id"):
            sh = db.query(StaffShift).filter(StaffShift.id == plan["shift_id"]).first()
            if sh:
                sh.staff_id = plan["replacement_staff_id"]
                sh.attendance_status = "scheduled"
                executed_actions.append(f"Reassigned shift #{sh.id} to replacement staff")
        if plan.get("from_staff_id") and plan.get("to_staff_id"):
            pending_tasks = (
                db.query(NursingTask)
                .filter(NursingTask.assigned_nurse_id == plan["from_staff_id"], NursingTask.status != "completed")
                .all()
            )
            for t in pending_tasks[:max(1, len(pending_tasks) // 2)]:
                t.assigned_nurse_id = plan["to_staff_id"]
            executed_actions.append("Redistributed nursing workload")
        executed_actions.append(plan.get("action_recommendation", "Dynamic re-plan applied"))

    approval.status = "approved"
    approval.reviewed_by_id = user.id
    approval.reviewer_notes = payload.reviewer_notes
    approval.reviewed_at = datetime.now(timezone.utc)

    if approval.agent_run_id:
        run = db.query(AgentRun).filter(AgentRun.id == approval.agent_run_id).first()
        if run:
            run.status = "completed"
            run.completed_at = datetime.now(timezone.utc)
            timeline = json.loads(run.timeline_json or "[]")
            timeline.append({
                "step": "Human Approval Executed",
                "status": "completed",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "detail": f"Approved by {user.full_name}: {', '.join(executed_actions) or 'Plan confirmed'}.",
            })
            run.timeline_json = json.dumps(timeline)

    create_notification(
        db,
        category="bed",
        severity="normal",
        title=f"AI Plan Approved: {approval.title}",
        message=f"Executed by {user.full_name}: {', '.join(executed_actions) or 'Confirmed'}.",
        target_role=RoleName.NURSE,
    )
    log_audit(db, user, "AI_PLAN_APPROVED", "HumanApproval", str(approval.id), f"Executed: {', '.join(executed_actions)}")
    db.commit()
    sync_hospital_graph(db)
    return {"message": "Operational plan approved and database records updated.", "executed": executed_actions}


@router.post("/approvals/{approval_id}/reject")
def reject_ai_plan(
    approval_id: int,
    payload: ApprovalDecisionRequest,
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.DOCTOR, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    approval = db.query(HumanApproval).filter(HumanApproval.id == approval_id).first()
    if not approval:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    if approval.status != "pending":
        raise HTTPException(status_code=400, detail=f"Approval is already {approval.status}.")

    approval.status = "rejected"
    approval.reviewed_by_id = user.id
    approval.reviewer_notes = payload.reviewer_notes
    approval.reviewed_at = datetime.now(timezone.utc)

    if approval.agent_run_id:
        run = db.query(AgentRun).filter(AgentRun.id == approval.agent_run_id).first()
        if run:
            run.status = "rejected"
            run.completed_at = datetime.now(timezone.utc)
            timeline = json.loads(run.timeline_json or "[]")
            timeline.append({
                "step": "Human Approval Rejected",
                "status": "rejected",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "detail": f"Rejected by {user.full_name}. Note: {payload.reviewer_notes or 'No note provided.'}",
            })
            run.timeline_json = json.dumps(timeline)

    log_audit(db, user, "AI_PLAN_REJECTED", "HumanApproval", str(approval.id), f"Rejected by {user.username}")
    db.commit()
    return {"message": "Operational plan rejected. No database records were modified."}
