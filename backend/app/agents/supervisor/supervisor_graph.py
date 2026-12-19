"""LangGraph Supervisor Agent orchestrating MEDIOPS operational workflows.

Implements the Section 7 Emergency Bed Allocation demonstration workflow:
1. Validate request
2. Bed Allocation Agent checks bed availability
3. Doctor Assignment Agent checks doctor availability & specialty
4. Staff Scheduling Agent checks nursing/shift availability
5. Supervisor identifies operational conflicts
6. Supervisor prepares alternative operational plan (via Ollama when live, or simulated fallback)
7. Submits plan to HumanApproval queue — backend only mutates records AFTER authorized approval.
"""
from datetime import datetime, timezone
import json
import logging
from typing import Any, Dict, List, Optional, TypedDict
from langgraph.graph import END, StateGraph
from sqlalchemy.orm import Session

from app.agents.specialized.operational_agents import (
    run_ambulance_coordination_agent,
    run_appointment_agent,
    run_bed_allocation_agent,
    run_diagnostic_coordination_agent,
    run_doctor_assignment_agent,
    run_patient_intake_agent,
    run_pharmacy_monitoring_agent,
    run_staff_scheduling_agent,
    run_triage_support_agent,
)
from app.llm.ollama_client import generate_operational_text
from app.models import AgentRun, HumanApproval, Patient, ResourceEvent, User
from app.services.notification_service import sync_due_appointment_reminders
from app.utils.audit import create_notification, log_audit

logger = logging.getLogger("mediops.supervisor")

MONITOR_STATE: Dict[str, Any] = {
    "enabled": True,
    "interval_seconds": 60,
    "cycles_run": 0,
    "last_run_at": None,
    "last_alerts": [],
    "last_reminders_sent": 0,
}


class EmergencyBedState(TypedDict):
    patient_id: int
    patient_name: str
    visit_id: Optional[int]
    preferred_ward_type: str
    required_specialty: str
    urgency_note: str
    triage_report: Dict[str, Any]
    bed_report: Dict[str, Any]
    doctor_report: Dict[str, Any]
    staff_report: Dict[str, Any]
    conflicts: List[str]
    proposed_plan: Dict[str, Any]
    ai_summary: str
    ai_mode: str
    timeline: List[Dict[str, str]]


def _ts() -> str:
    return datetime.now(timezone.utc).isoformat()


def execute_emergency_bed_workflow(
    db: Session,
    triggered_by: User,
    patient_id: int,
    visit_id: Optional[int] = None,
    preferred_ward_type: str = "ICU",
    required_specialty: str = "Cardiology",
    urgency_note: str = "Emergency bed placement requested",
) -> AgentRun:
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    patient_name = patient.full_name if patient else f"Patient #{patient_id}"

    def node_triage_agent(state: EmergencyBedState) -> Dict[str, Any]:
        report = run_triage_support_agent(db, visit_id=state["visit_id"])
        cases = report.get("cases", [])
        detail = (
            f"Found {len(cases)} pending triage confirmation(s); priority confirmation stays with medical staff."
            if cases
            else "Triage status verified; no unconfirmed triage blockers for workflow."
        )
        timeline = list(state["timeline"])
        timeline.append({
            "step": "Triage Support Agent",
            "status": "completed",
            "timestamp": _ts(),
            "detail": detail,
        })
        return {"triage_report": report, "timeline": timeline}

    def node_bed_agent(state: EmergencyBedState) -> Dict[str, Any]:
        report = run_bed_allocation_agent(db, preferred_ward_type=state["preferred_ward_type"])
        rec = report.get("recommended_bed")
        detail = (
            f"Recommended bed: {rec['bed_number']} ({rec['ward_name']})"
            if rec
            else "No available beds found across wards."
        )
        timeline = list(state["timeline"])
        timeline.append({
            "step": "Bed Allocation Agent",
            "status": "completed",
            "timestamp": _ts(),
            "detail": detail,
        })
        return {"bed_report": report, "timeline": timeline}

    def node_doctor_agent(state: EmergencyBedState) -> Dict[str, Any]:
        report = run_doctor_assignment_agent(db, department_name=state["required_specialty"])
        rec = report.get("recommended_doctor")
        detail = (
            f"Recommended doctor: {rec['full_name']} ({rec['specialization']}, status: {rec['availability_status']})"
            if rec
            else "No matching doctor found."
        )
        timeline = list(state["timeline"])
        timeline.append({
            "step": "Doctor Assignment Agent",
            "status": "completed",
            "timestamp": _ts(),
            "detail": detail,
        })
        return {"doctor_report": report, "timeline": timeline}

    def node_staff_agent(state: EmergencyBedState) -> Dict[str, Any]:
        report = run_staff_scheduling_agent(db)
        nurses = report.get("nursing_on_duty", [])
        detail = f"Verified {len(nurses)} on-duty nurse(s) and {report.get('scheduled_shifts_count', 0)} active shift(s)."
        timeline = list(state["timeline"])
        timeline.append({
            "step": "Staff Scheduling Agent",
            "status": "completed",
            "timestamp": _ts(),
            "detail": detail,
        })
        return {"staff_report": report, "timeline": timeline}

    def node_supervisor_plan(state: EmergencyBedState) -> Dict[str, Any]:
        conflicts: List[str] = []
        triage_rep = state["triage_report"]
        bed_rep = state["bed_report"]
        doc_rep = state["doctor_report"]
        staff_rep = state["staff_report"]

        if triage_rep.get("pending_confirmations"):
            conflicts.append(
                f"{triage_rep['pending_confirmations']} triage observation(s) still awaiting qualified staff confirmation."
            )
        if bed_rep.get("conflict"):
            conflicts.append(bed_rep["conflict"])
        conflicts.extend(doc_rep.get("conflicts", []))
        conflicts.extend(staff_rep.get("conflicts", []))

        rec_bed = bed_rep.get("recommended_bed")
        alt_beds = bed_rep.get("alternative_available", [])
        alt_bed = next((b for b in alt_beds if not rec_bed or b["bed_id"] != rec_bed["bed_id"]), None)
        rec_doc = doc_rep.get("recommended_doctor")
        nurses = staff_rep.get("nursing_on_duty", [])

        proposed_plan = {
            "patient_id": state["patient_id"],
            "patient_name": state["patient_name"],
            "visit_id": state["visit_id"],
            "triage_pending_count": triage_rep.get("pending_confirmations", 0),
            "recommended_bed_id": rec_bed["bed_id"] if rec_bed else None,
            "recommended_bed_number": rec_bed["bed_number"] if rec_bed else None,
            "recommended_ward": rec_bed["ward_name"] if rec_bed else None,
            "alternative_bed_id": alt_bed["bed_id"] if alt_bed else None,
            "alternative_bed_number": alt_bed["bed_number"] if alt_bed else None,
            "recommended_doctor_id": rec_doc["doctor_id"] if rec_doc else None,
            "recommended_doctor_name": rec_doc["full_name"] if rec_doc else None,
            "supporting_nurse_id": nurses[0]["staff_id"] if nurses else None,
            "supporting_nurse": nurses[0]["full_name"] if nurses else "Assign available charge nurse",
            "conflicts_detected": conflicts,
            "requires_human_approval": True,
        }

        fallback_summary = (
            f"Operational Plan for {state['patient_name']} ({state['urgency_note']}): "
            f"Assign bed {proposed_plan['recommended_bed_number'] or 'N/A'} in {proposed_plan['recommended_ward'] or 'N/A'} "
            f"with attending {proposed_plan['recommended_doctor_name'] or 'N/A'} and nursing support ({proposed_plan['supporting_nurse']}). "
            f"Conflicts detected: {len(conflicts)}. Awaiting authorized staff approval before database update."
        )
        llm_prompt = (
            f"Summarize this operational bed/doctor coordination plan concisely in 3 sentences without making clinical diagnoses:\n"
            f"{json.dumps(proposed_plan)}"
        )
        ai_summary, ai_mode = generate_operational_text(llm_prompt, fallback_summary)

        timeline = list(state["timeline"])
        timeline.append({
            "step": "Supervisor Conflict & Plan Synthesis",
            "status": "completed",
            "timestamp": _ts(),
            "detail": f"Identified {len(conflicts)} conflict(s); generated operational plan ({ai_mode}).",
        })
        timeline.append({
            "step": "Human Approval Gate",
            "status": "awaiting_approval",
            "timestamp": _ts(),
            "detail": "Waiting for authorized clinical/operations staff approval before updating records.",
        })

        return {
            "conflicts": conflicts,
            "proposed_plan": proposed_plan,
            "ai_summary": ai_summary,
            "ai_mode": ai_mode,
            "timeline": timeline,
        }

    graph = StateGraph(EmergencyBedState)
    graph.add_node("triage_agent", node_triage_agent)
    graph.add_node("bed_agent", node_bed_agent)
    graph.add_node("doctor_agent", node_doctor_agent)
    graph.add_node("staff_agent", node_staff_agent)
    graph.add_node("supervisor_plan", node_supervisor_plan)

    graph.set_entry_point("triage_agent")
    graph.add_edge("triage_agent", "bed_agent")
    graph.add_edge("bed_agent", "doctor_agent")
    graph.add_edge("doctor_agent", "staff_agent")
    graph.add_edge("staff_agent", "supervisor_plan")
    graph.add_edge("supervisor_plan", END)

    compiled = graph.compile()

    initial_state: EmergencyBedState = {
        "patient_id": patient_id,
        "patient_name": patient_name,
        "visit_id": visit_id,
        "preferred_ward_type": preferred_ward_type,
        "required_specialty": required_specialty,
        "urgency_note": urgency_note,
        "triage_report": {},
        "bed_report": {},
        "doctor_report": {},
        "staff_report": {},
        "conflicts": [],
        "proposed_plan": {},
        "ai_summary": "",
        "ai_mode": "simulated",
        "timeline": [
            {
                "step": "FastAPI Request & Permission Validation",
                "status": "completed",
                "timestamp": _ts(),
                "detail": f"Validated request by {triggered_by.full_name} ({triggered_by.role.name}).",
            },
            {
                "step": "Supervisor Agent Dispatched",
                "status": "completed",
                "timestamp": _ts(),
                "detail": f"Initiated LangGraph orchestration for {patient_name}.",
            },
        ],
    }

    final_state = compiled.invoke(initial_state)

    run_code = f"RUN-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    agent_run = AgentRun(
        run_code=run_code,
        workflow_type="emergency_bed_allocation",
        agent_name="Supervisor Agent",
        status="awaiting_approval",
        ai_mode=final_state["ai_mode"],
        input_payload_json=json.dumps({
            "patient_id": patient_id,
            "visit_id": visit_id,
            "preferred_ward_type": preferred_ward_type,
            "required_specialty": required_specialty,
            "urgency_note": urgency_note,
        }),
        timeline_json=json.dumps(final_state["timeline"]),
        conflicts_json=json.dumps(final_state["conflicts"]),
        suggested_plan_json=json.dumps(final_state["proposed_plan"]),
        triggered_by_id=triggered_by.id,
    )
    db.add(agent_run)
    db.flush()

    approval = HumanApproval(
        agent_run_id=agent_run.id,
        title=f"Emergency Bed & Doctor Plan — {patient_name}",
        summary=final_state["ai_summary"],
        action_type="allocate_emergency_bed",
        proposed_plan_json=json.dumps(final_state["proposed_plan"]),
        status="pending",
        requested_by_id=triggered_by.id,
    )
    db.add(approval)
    create_notification(
        db,
        category="ai_approval",
        severity="critical",
        title=f"AI Approval Required: {patient_name}",
        message=final_state["ai_summary"],
        target_role="Doctor",
    )
    create_notification(
        db,
        category="ai_approval",
        severity="critical",
        title=f"AI Approval Required: {patient_name}",
        message=final_state["ai_summary"],
        target_role="Hospital Manager",
    )
    log_audit(
        db,
        triggered_by,
        "SUPERVISOR_WORKFLOW_STARTED",
        "AgentRun",
        run_code,
        f"Emergency bed workflow triggered for patient {patient_name}",
    )
    db.commit()
    db.refresh(agent_run)
    return agent_run


def run_hospital_operational_scan(db: Session, triggered_by: User) -> AgentRun:
    """Coordinate specialized agents across intake, appointments, labs, pharmacy, shifts, beds, and ambulances."""
    intake_rep = run_patient_intake_agent(db)
    appt_rep = run_appointment_agent(db)
    diag_rep = run_diagnostic_coordination_agent(db)
    pharm_rep = run_pharmacy_monitoring_agent(db)
    staff_rep = run_staff_scheduling_agent(db)
    bed_rep = run_bed_allocation_agent(db, preferred_ward_type="ICU")
    amb_rep = run_ambulance_coordination_agent(db)

    conflicts = []
    if intake_rep["incomplete_intakes"]:
        conflicts.append(f"{intake_rep['incomplete_intakes']} visit(s) have incomplete patient intake records.")
    for c in appt_rep["conflicts"]:
        conflicts.append(c["message"])
    if diag_rep["delayed_orders"]:
        conflicts.append(f"{len(diag_rep['delayed_orders'])} diagnostic order(s) are overdue or delayed.")
    if pharm_rep["alert_count"]:
        conflicts.append(f"{pharm_rep['alert_count']} pharmacy low-stock / near-expiry alert(s) active.")
    conflicts.extend(staff_rep["conflicts"])
    if bed_rep.get("conflict"):
        conflicts.append(bed_rep["conflict"])
    if amb_rep["available_count"] == 0:
        conflicts.append("Zero ambulances currently available for dispatch.")

    timeline = [
        {"step": "Patient Intake Agent", "status": "completed", "timestamp": _ts(), "detail": intake_rep["summary"]},
        {"step": "Appointment Agent", "status": "completed", "timestamp": _ts(), "detail": f"Checked {appt_rep['scheduled_count']} scheduled appointments; {len(appt_rep['conflicts'])} conflicts."},
        {"step": "Diagnostic Coordination Agent", "status": "completed", "timestamp": _ts(), "detail": f"{diag_rep['open_orders']} open lab orders; {len(diag_rep['delayed_orders'])} delayed."},
        {"step": "Pharmacy Monitoring Agent", "status": "completed", "timestamp": _ts(), "detail": f"Detected {pharm_rep['alert_count']} inventory alert(s)."},
        {"step": "Staff Scheduling Agent", "status": "completed", "timestamp": _ts(), "detail": f"{staff_rep['on_duty_count']} staff on duty."},
        {"step": "Bed Allocation Agent", "status": "completed", "timestamp": _ts(), "detail": f"{len(bed_rep['preferred_available'])} ICU / {len(bed_rep['alternative_available'])} other beds free."},
        {"step": "Ambulance Coordination Agent", "status": "completed", "timestamp": _ts(), "detail": f"{amb_rep['available_count']}/{amb_rep['total_active']} ambulances ready."},
    ]

    summary_plan = {
        "scan_summary": f"Full operational sweep identified {len(conflicts)} conflict(s)/alert(s).",
        "intake": intake_rep,
        "appointments": appt_rep,
        "diagnostics": diag_rep,
        "pharmacy": pharm_rep,
        "staff": staff_rep,
        "beds": bed_rep,
        "ambulance": amb_rep,
    }

    run_code = f"SCAN-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    run = AgentRun(
        run_code=run_code,
        workflow_type="hospital_operational_scan",
        agent_name="Supervisor Agent",
        status="completed",
        ai_mode="simulated",
        input_payload_json=json.dumps({"scope": "hospital_wide"}),
        timeline_json=json.dumps(timeline),
        conflicts_json=json.dumps(conflicts),
        suggested_plan_json=json.dumps(summary_plan),
        triggered_by_id=triggered_by.id,
        completed_at=datetime.now(timezone.utc),
    )
    db.add(run)
    log_audit(db, triggered_by, "OPERATIONAL_SCAN", "AgentRun", run_code, f"Completed hospital-wide scan with {len(conflicts)} conflict(s)")
    db.commit()
    db.refresh(run)
    return run


def record_condition_event(
    db: Session,
    triggered_by: Optional[User],
    event_type: str,
    description: str,
) -> Optional[ResourceEvent]:
    """Deduplicated event-driven hook that records hospital condition changes and flags supervisor review."""
    existing = (
        db.query(ResourceEvent)
        .filter(
            ResourceEvent.event_type == event_type,
            ResourceEvent.description == description,
            ResourceEvent.resolved.is_(False),
        )
        .first()
    )
    if existing:
        return existing

    event = ResourceEvent(
        event_type=event_type,
        severity="critical" if event_type in {"icu_full", "equipment_faulty"} else "warning",
        description=description,
        resolved=False,
    )
    db.add(event)
    db.flush()
    create_notification(
        db,
        category="ai_approval",
        severity=event.severity,
        title=f"Supervisor Event Detected: {event_type.replace('_', ' ').title()}",
        message=description,
        target_role="Hospital Manager",
    )
    if triggered_by:
        log_audit(db, triggered_by, "SUPERVISOR_CONDITION_DETECTED", "ResourceEvent", str(event.id), description)
    return event


def run_continuous_hospital_monitor(db: Session) -> Dict[str, Any]:
    """Continuous monitoring sweep checking ICU saturation, overdue labs, absent shifts, pharmacy alerts, and due reminders."""
    alerts: List[str] = []
    bed_rep = run_bed_allocation_agent(db, preferred_ward_type="ICU")
    diag_rep = run_diagnostic_coordination_agent(db)
    staff_rep = run_staff_scheduling_agent(db)
    pharm_rep = run_pharmacy_monitoring_agent(db)
    triage_rep = run_triage_support_agent(db)

    if not bed_rep.get("preferred_available"):
        msg = "ICU capacity full; overflow step-down bed contingency active."
        alerts.append(msg)
        record_condition_event(db, None, "icu_full", msg)
    if diag_rep.get("unavailable_equipment"):
        msg = f"{len(diag_rep['unavailable_equipment'])} diagnostic unit(s) unavailable/faulty."
        alerts.append(msg)
        record_condition_event(db, None, "equipment_faulty", msg)
    if diag_rep.get("delayed_orders"):
        alerts.append(f"{len(diag_rep['delayed_orders'])} diagnostic order(s) overdue/delayed.")
    for rep in staff_rep.get("replacement_suggestions", []):
        msg = f"Absent shift for {rep['absent_staff_name']} ({rep['shift_type']}); suggested replacement: {rep['replacement_staff_name']}."
        alerts.append(msg)
        record_condition_event(db, None, "staff_shortage", msg)
    if pharm_rep.get("alert_count"):
        alerts.append(f"{pharm_rep['alert_count']} pharmacy stock/expiry alert(s) active.")
    if triage_rep.get("pending_confirmations"):
        alerts.append(f"{triage_rep['pending_confirmations']} triage case(s) awaiting clinical confirmation.")

    reminders_sent = sync_due_appointment_reminders(db)
    db.commit()

    MONITOR_STATE["cycles_run"] += 1
    MONITOR_STATE["last_run_at"] = _ts()
    MONITOR_STATE["last_alerts"] = alerts
    MONITOR_STATE["last_reminders_sent"] = reminders_sent
    return dict(MONITOR_STATE)


class ReplanState(TypedDict):
    event_type: str
    description: str
    affected_workflows: List[str]
    agent_findings: Dict[str, Any]
    conflicts: List[str]
    proposed_plan: Dict[str, Any]
    ai_summary: str
    ai_mode: str
    timeline: List[Dict[str, str]]


def execute_dynamic_replanning_workflow(
    db: Session,
    triggered_by: User,
    event_type: str,
    description: str,
) -> AgentRun:
    """Section 8 Dynamic Re-Planning Workflow via LangGraph StateGraph + Human Approval Gate."""
    event = ResourceEvent(
        event_type=event_type,
        severity="critical" if event_type in {"icu_full", "equipment_faulty"} else "warning",
        description=description,
        resolved=False,
    )
    db.add(event)
    db.flush()

    def node_assess_disruption(state: ReplanState) -> Dict[str, Any]:
        etype = state["event_type"]
        affected = ["Bed Allocation", "Doctor Assignment", "Staff Coordination"]
        if etype == "equipment_faulty":
            affected = ["Diagnostic Coordination", "Laboratory Queue"]
        elif etype == "appointment_conflict":
            affected = ["Appointments", "Doctor Schedule"]

        tl = list(state["timeline"])
        tl.append({
            "step": "Disruption Impact Detection",
            "status": "completed",
            "timestamp": _ts(),
            "detail": f"Detected '{etype}': {state['description']}. Affected: {', '.join(affected)}.",
        })
        return {"affected_workflows": affected, "timeline": tl}

    def node_coordinate_agents(state: ReplanState) -> Dict[str, Any]:
        bed_rep = run_bed_allocation_agent(db, preferred_ward_type="ICU")
        doc_rep = run_doctor_assignment_agent(db)
        staff_rep = run_staff_scheduling_agent(db)
        diag_rep = run_diagnostic_coordination_agent(db)
        pharm_rep = run_pharmacy_monitoring_agent(db)

        findings = {
            "beds": bed_rep,
            "doctors": doc_rep,
            "staff": staff_rep,
            "diagnostics": diag_rep,
            "pharmacy": pharm_rep,
        }
        conflicts = []
        if bed_rep.get("conflict"):
            conflicts.append(bed_rep["conflict"])
        conflicts.extend(doc_rep.get("conflicts", []))
        conflicts.extend(staff_rep.get("conflicts", []))
        if diag_rep.get("unavailable_equipment"):
            conflicts.append(f"{len(diag_rep['unavailable_equipment'])} diagnostic unit(s) offline.")

        tl = list(state["timeline"])
        tl.append({
            "step": "Specialized Agents Coordinated",
            "status": "completed",
            "timestamp": _ts(),
            "detail": f"Collected live status from Bed, Doctor, Staff, Diagnostic & Pharmacy agents ({len(conflicts)} conflict(s)).",
        })
        return {"agent_findings": findings, "conflicts": conflicts, "timeline": tl}

    def node_synthesize_replan(state: ReplanState) -> Dict[str, Any]:
        findings = state["agent_findings"]
        rec_bed = findings["beds"].get("recommended_bed")
        rec_doc = findings["doctors"].get("recommended_doctor")
        nurses = findings["staff"].get("nursing_on_duty", [])

        proposed_plan = {
            "resource_event_id": event.id,
            "event_type": state["event_type"],
            "affected_workflows": state["affected_workflows"],
            "alternative_bed": rec_bed["bed_number"] if rec_bed else "No free overflow bed",
            "backup_doctor": rec_doc["full_name"] if rec_doc else "On-call physician",
            "on_duty_nurse_support": nurses[0]["full_name"] if nurses else "Escalate shift supervisor",
            "action_recommendation": (
                f"Re-route new requests using {rec_bed['bed_number'] if rec_bed else 'step-down capacity'} "
                f"and assign {rec_doc['full_name'] if rec_doc else 'backup physician'} without displacing existing patients."
            ),
        }
        fallback_summary = (
            f"Dynamic Re-Plan for '{state['event_type']}': {proposed_plan['action_recommendation']} "
            f"Awaiting authorized human confirmation before updating operational records."
        )
        prompt = (
            f"Summarize this hospital dynamic operational re-planning proposal in 2-3 crisp sentences "
            f"without inventing clinical facts or displacing existing patients:\n{json.dumps(proposed_plan)}"
        )
        ai_summary, ai_mode = generate_operational_text(prompt, fallback_summary)

        tl = list(state["timeline"])
        tl.append({
            "step": "Dynamic Re-Plan Proposal Generated",
            "status": "completed",
            "timestamp": _ts(),
            "detail": f"Generated alternative operational plan ({ai_mode}).",
        })
        tl.append({
            "step": "Human Approval Gate",
            "status": "awaiting_approval",
            "timestamp": _ts(),
            "detail": "Awaiting authorized manager or physician sign-off.",
        })
        return {"proposed_plan": proposed_plan, "ai_summary": ai_summary, "ai_mode": ai_mode, "timeline": tl}

    graph = StateGraph(ReplanState)
    graph.add_node("assess", node_assess_disruption)
    graph.add_node("coordinate", node_coordinate_agents)
    graph.add_node("synthesize", node_synthesize_replan)
    graph.set_entry_point("assess")
    graph.add_edge("assess", "coordinate")
    graph.add_edge("coordinate", "synthesize")
    graph.add_edge("synthesize", END)
    compiled = graph.compile()

    final_state = compiled.invoke({
        "event_type": event_type,
        "description": description,
        "affected_workflows": [],
        "agent_findings": {},
        "conflicts": [],
        "proposed_plan": {},
        "ai_summary": "",
        "ai_mode": "simulated",
        "timeline": [
            {
                "step": "Supervisor Re-Planning Triggered",
                "status": "completed",
                "timestamp": _ts(),
                "detail": f"Triggered by {triggered_by.full_name} ({triggered_by.role.name}).",
            }
        ],
    })

    run_code = f"RPLN-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    run = AgentRun(
        run_code=run_code,
        workflow_type="dynamic_replanning",
        agent_name="Hospital Supervisor Agent",
        status="awaiting_approval",
        ai_mode=final_state["ai_mode"],
        input_payload_json=json.dumps({"event_type": event_type, "description": description}),
        timeline_json=json.dumps(final_state["timeline"]),
        conflicts_json=json.dumps(final_state["conflicts"]),
        suggested_plan_json=json.dumps(final_state["proposed_plan"]),
        triggered_by_id=triggered_by.id,
    )
    db.add(run)
    db.flush()

    db.add(
        HumanApproval(
            agent_run_id=run.id,
            title=f"Dynamic Re-Plan: {event_type.replace('_', ' ').title()}",
            summary=final_state["ai_summary"],
            action_type="dynamic_replan",
            proposed_plan_json=json.dumps(final_state["proposed_plan"]),
            status="pending",
            requested_by_id=triggered_by.id,
        )
    )
    create_notification(
        db,
        category="ai_approval",
        severity="warning",
        title=f"Dynamic Re-Plan Ready: {event_type.replace('_', ' ').title()}",
        message=final_state["ai_summary"],
        target_role="Hospital Manager",
    )
    log_audit(db, triggered_by, "DYNAMIC_REPLAN_TRIGGERED", "AgentRun", run_code, f"Event={event_type}")
    db.commit()
    db.refresh(run)
    return run


def record_condition_event(
    db: Session,
    triggered_by: Optional[User],
    event_type: str,
    description: str,
) -> Optional[ResourceEvent]:
    """Deduplicated event-driven hook that records hospital condition changes and flags supervisor review."""
    existing = (
        db.query(ResourceEvent)
        .filter(
            ResourceEvent.event_type == event_type,
            ResourceEvent.description == description,
            ResourceEvent.resolved.is_(False),
        )
        .first()
    )
    if existing:
        return existing

    event = ResourceEvent(
        event_type=event_type,
        severity="critical" if event_type in {"icu_full", "equipment_faulty"} else "warning",
        description=description,
        resolved=False,
    )
    db.add(event)
    db.flush()
    create_notification(
        db,
        category="ai_approval",
        severity=event.severity,
        title=f"Supervisor Event Detected: {event_type.replace('_', ' ').title()}",
        message=description,
        target_role="Hospital Manager",
    )
    if triggered_by:
        log_audit(db, triggered_by, "SUPERVISOR_CONDITION_DETECTED", "ResourceEvent", str(event.id), description)
    return event


def run_continuous_hospital_monitor(db: Session) -> Dict[str, Any]:
    """Continuous monitoring sweep checking ICU saturation, overdue labs, absent shifts, pharmacy alerts, and due reminders."""
    alerts: List[str] = []
    bed_rep = run_bed_allocation_agent(db, preferred_ward_type="ICU")
    diag_rep = run_diagnostic_coordination_agent(db)
    staff_rep = run_staff_scheduling_agent(db)
    pharm_rep = run_pharmacy_monitoring_agent(db)
    triage_rep = run_triage_support_agent(db)

    if not bed_rep.get("preferred_available"):
        msg = "ICU capacity full; overflow step-down bed contingency active."
        alerts.append(msg)
        record_condition_event(db, None, "icu_full", msg)
    if diag_rep.get("unavailable_equipment"):
        msg = f"{len(diag_rep['unavailable_equipment'])} diagnostic unit(s) unavailable/faulty."
        alerts.append(msg)
        record_condition_event(db, None, "equipment_faulty", msg)
    if diag_rep.get("delayed_orders"):
        alerts.append(f"{len(diag_rep['delayed_orders'])} diagnostic order(s) overdue/delayed.")
    for rep in staff_rep.get("replacement_suggestions", []):
        msg = f"Absent shift for {rep['absent_staff_name']} ({rep['shift_type']}); suggested replacement: {rep['replacement_staff_name']}."
        alerts.append(msg)
        record_condition_event(db, None, "staff_shortage", msg)
    if pharm_rep.get("alert_count"):
        alerts.append(f"{pharm_rep['alert_count']} pharmacy stock/expiry alert(s) active.")
    if triage_rep.get("pending_confirmations"):
        alerts.append(f"{triage_rep['pending_confirmations']} triage case(s) awaiting clinical confirmation.")

    reminders_sent = sync_due_appointment_reminders(db)
    db.commit()

    MONITOR_STATE["cycles_run"] += 1
    MONITOR_STATE["last_run_at"] = _ts()
    MONITOR_STATE["last_alerts"] = alerts
    MONITOR_STATE["last_reminders_sent"] = reminders_sent
    return dict(MONITOR_STATE)
