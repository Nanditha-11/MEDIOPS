import logging
from typing import Any, Dict, List, Tuple
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    AgentRun, Bed, BedAllocation, Department, Doctor, DoctorAssignment, Patient, Staff, StaffShift, Ward,
)

logger = logging.getLogger("mediops.neo4j")
settings = get_settings()


def check_neo4j_status() -> Tuple[bool, str]:
    try:
        from neo4j import GraphDatabase

        driver = GraphDatabase.driver(
            settings.NEO4J_URI,
            auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD),
            connection_timeout=1.0,
        )
        driver.verify_connectivity()
        driver.close()
        return True, f"connected ({settings.NEO4J_URI})"
    except Exception:
        return False, "offline"


def sync_hospital_graph(db: Session) -> Dict[str, Any]:
    """Synchronize PostgreSQL source-of-truth entities & relationships into Neo4j when online,
    and return the full relationship graph summary."""
    nodes: List[Dict[str, str]] = []
    edges: List[Dict[str, str]] = []

    depts = db.query(Department).all()
    for d in depts:
        nodes.append({"id": f"dept-{d.id}", "label": "Department", "name": d.name, "code": d.code})

    doctors = db.query(Doctor).filter(Doctor.is_active.is_(True)).all()
    for doc in doctors:
        nodes.append({"id": f"doc-{doc.id}", "label": "Doctor", "name": doc.full_name, "status": doc.availability_status})
        if doc.department_id:
            edges.append({"source": f"doc-{doc.id}", "target": f"dept-{doc.department_id}", "type": "BELONGS_TO"})

    wards = db.query(Ward).all()
    for w in wards:
        nodes.append({"id": f"ward-{w.id}", "label": "Ward", "name": w.name, "ward_type": w.ward_type})
        if w.department_id:
            edges.append({"source": f"ward-{w.id}", "target": f"dept-{w.department_id}", "type": "IN_DEPARTMENT"})

    beds = db.query(Bed).all()
    for b in beds:
        nodes.append({"id": f"bed-{b.id}", "label": "Bed", "name": b.bed_number, "status": b.status})
        edges.append({"source": f"bed-{b.id}", "target": f"ward-{b.ward_id}", "type": "LOCATED_IN"})

    patients = db.query(Patient).filter(Patient.is_archived.is_(False)).all()
    for p in patients:
        nodes.append({"id": f"pat-{p.id}", "label": "Patient", "name": p.full_name, "code": p.patient_code})

    for a in db.query(DoctorAssignment).filter(DoctorAssignment.status == "active").all():
        edges.append({"source": f"pat-{a.patient_id}", "target": f"doc-{a.doctor_id}", "type": "ASSIGNED_TO"})

    for ba in db.query(BedAllocation).filter(BedAllocation.status == "active").all():
        edges.append({"source": f"pat-{ba.patient_id}", "target": f"bed-{ba.bed_id}", "type": "ALLOCATED_TO"})

    for sh in db.query(StaffShift).order_by(StaffShift.id.desc()).limit(15).all():
        staff = db.query(Staff).filter(Staff.id == sh.staff_id).first()
        if staff:
            node_id = f"staff-{staff.id}"
            if not any(n["id"] == node_id for n in nodes):
                nodes.append({"id": node_id, "label": "Staff", "name": staff.full_name, "status": staff.availability_status})
            shift_id = f"shift-{sh.id}"
            nodes.append({"id": shift_id, "label": "Shift", "name": f"{sh.shift_date} ({sh.shift_type})"})
            edges.append({"source": node_id, "target": shift_id, "type": "ASSIGNED_TO"})

    for run in db.query(AgentRun).order_by(AgentRun.id.desc()).limit(5).all():
        run_id = f"wf-{run.id}"
        nodes.append({"id": run_id, "label": "Workflow", "name": f"{run.run_code} ({run.workflow_type})", "status": run.status})
        edges.append({"source": "agent-supervisor", "target": run_id, "type": "COORDINATES"})

    nodes.append({"id": "agent-supervisor", "label": "Agent", "name": "Hospital Supervisor Agent"})

    connected, detail = check_neo4j_status()
    if connected:
        try:
            from neo4j import GraphDatabase

            driver = GraphDatabase.driver(settings.NEO4J_URI, auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD))
            with driver.session() as session:
                for n in nodes:
                    session.run(
                        f"MERGE (n:{n['label']} {{id: $id}}) SET n.name = $name",
                        id=n["id"],
                        name=n["name"],
                    )
                for e in edges:
                    session.run(
                        f"MATCH (a {{id: $src}}), (b {{id: $dst}}) MERGE (a)-[r:{e['type']}]->(b)",
                        src=e["source"],
                        dst=e["target"],
                    )
            driver.close()
        except Exception as exc:
            logger.warning("Neo4j sync error: %s", exc)
            connected = False
            detail = "offline"

    return {
        "neo4j_mode": "neo4j_live" if connected else "simulated_graph",
        "neo4j_detail": detail,
        "summary": {
            "total_nodes": len(nodes),
            "total_relationships": len(edges),
        },
        "nodes": nodes,
        "relationships": edges,
    }
