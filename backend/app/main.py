import asyncio
from contextlib import asynccontextmanager
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text

from app.config import get_settings
from app.database.connection import Base, SessionLocal, engine, get_database_mode
from app.database.csv_sync import export_all_tables_to_csv, register_csv_sync_listeners
from app.database.seed import (
    ensure_doctor_accounts_seed,
    ensure_extended_operations_seed,
    ensure_patient_portal_seed,
    ensure_staff_accounts_seed,
    seed_database,
)
from app.graph_db.neo4j_service import check_neo4j_status
from app.llm.ollama_client import check_ollama_status
from app.services.notification_service import ws_manager
from app import models  # noqa: F401 - ensures all SQLAlchemy models are registered
from app.api.routes import (
    ai_docs,
    ambulance,
    appointments,
    audit,
    auth,
    beds,
    billing,
    dashboard,
    discharge,
    doctors,
    knowledge,
    laboratory,
    notifications,
    operations_extended,
    patient_portal,
    patients,
    pharmacy,
    reports,
    routing,
    staff,
    supervisor,
    triage,
)

settings = get_settings()


def _ensure_incremental_columns() -> None:
    """Safely add newly introduced columns on existing dev databases if missing."""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        if "patients" in existing_tables:
            cols = {c["name"] for c in inspector.get_columns("patients")}
            if "user_id" not in cols:
                conn.execute(text("ALTER TABLE patients ADD COLUMN user_id INTEGER"))
        if "visits" in existing_tables:
            cols = {c["name"] for c in inspector.get_columns("visits")}
            if "diagnosis_summary" not in cols:
                conn.execute(text("ALTER TABLE visits ADD COLUMN diagnosis_summary TEXT"))
            if "prescribed_medicines_json" not in cols:
                conn.execute(text("ALTER TABLE visits ADD COLUMN prescribed_medicines_json TEXT"))
        if "notifications" in existing_tables:
            cols = {c["name"] for c in inspector.get_columns("notifications")}
            if "recipient_patient_id" not in cols:
                conn.execute(text("ALTER TABLE notifications ADD COLUMN recipient_patient_id INTEGER"))
            if "notification_type" not in cols:
                conn.execute(text("ALTER TABLE notifications ADD COLUMN notification_type VARCHAR(60)"))
            if "read_at" not in cols:
                conn.execute(text("ALTER TABLE notifications ADD COLUMN read_at TIMESTAMP"))
            if "created_by" not in cols:
                conn.execute(text("ALTER TABLE notifications ADD COLUMN created_by INTEGER"))
            if "source_module" not in cols:
                conn.execute(text("ALTER TABLE notifications ADD COLUMN source_module VARCHAR(60)"))
            if "reference_id" not in cols:
                conn.execute(text("ALTER TABLE notifications ADD COLUMN reference_id VARCHAR(80)"))
            if "is_archived" not in cols:
                conn.execute(text("ALTER TABLE notifications ADD COLUMN is_archived BOOLEAN DEFAULT FALSE NOT NULL"))
            for idx_sql in [
                "CREATE INDEX IF NOT EXISTS ix_notifications_recipient_patient_id ON notifications (recipient_patient_id)",
                "CREATE INDEX IF NOT EXISTS ix_notifications_notification_type ON notifications (notification_type)",
                "CREATE INDEX IF NOT EXISTS ix_notifications_source_module ON notifications (source_module)",
                "CREATE INDEX IF NOT EXISTS ix_notifications_reference_id ON notifications (reference_id)",
            ]:
                conn.execute(text(idx_sql))

        def _add_col_if_missing(table: str, col: str, ddl: str) -> None:
            if table in existing_tables:
                tcols = {c["name"] for c in inspector.get_columns(table)}
                if col not in tcols:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}"))

        _add_col_if_missing("beds", "cleaning_status", "VARCHAR(30) DEFAULT 'clean' NOT NULL")
        _add_col_if_missing("beds", "cleaned_by_id", "INTEGER")
        _add_col_if_missing("beds", "cleaned_at", "TIMESTAMP")
        _add_col_if_missing("ambulances", "latitude", "VARCHAR(30)")
        _add_col_if_missing("ambulances", "longitude", "VARCHAR(30)")
        _add_col_if_missing("ambulances", "eta_minutes", "INTEGER")
        _add_col_if_missing("diagnostic_orders", "assigned_technician_id", "INTEGER")
        _add_col_if_missing("diagnostic_orders", "equipment_id", "INTEGER")
        _add_col_if_missing("diagnostic_orders", "scheduled_slot", "TIMESTAMP")
        _add_col_if_missing("diagnostic_results", "verified_by_id", "INTEGER")
        _add_col_if_missing("diagnostic_results", "verified_at", "TIMESTAMP")
        _add_col_if_missing("diagnostic_results", "report_status", "VARCHAR(30) DEFAULT 'pending' NOT NULL")
        _add_col_if_missing("diagnostic_results", "report_file_name", "VARCHAR(255)")
        _add_col_if_missing("diagnostic_results", "report_file_path", "VARCHAR(500)")
        _add_col_if_missing("diagnostic_results", "report_mime_type", "VARCHAR(100)")
        _add_col_if_missing("diagnostic_results", "uploaded_by_id", "INTEGER")
        _add_col_if_missing("diagnostic_results", "uploaded_at", "TIMESTAMP")
        _add_col_if_missing("diagnostic_results", "released_by_id", "INTEGER")
        _add_col_if_missing("diagnostic_results", "released_at", "TIMESTAMP")
        _add_col_if_missing("visits", "discharge_status", "VARCHAR(40) DEFAULT 'admitted' NOT NULL")
        _add_col_if_missing("visits", "discharge_requested_by_id", "INTEGER")
        _add_col_if_missing("visits", "discharge_requested_at", "TIMESTAMP")
        _add_col_if_missing("visits", "discharge_approved_by_doctor_id", "INTEGER")
        _add_col_if_missing("visits", "discharge_approved_by_user_id", "INTEGER")
        _add_col_if_missing("visits", "discharge_approved_at", "TIMESTAMP")
        _add_col_if_missing("visits", "discharge_approval_notes", "TEXT")
        _add_col_if_missing("discharge_records", "approved_by_doctor_id", "INTEGER")
        _add_col_if_missing("discharge_records", "approved_at", "TIMESTAMP")
        _add_col_if_missing("discharge_records", "discharge_status", "VARCHAR(40) DEFAULT 'discharged' NOT NULL")
        _add_col_if_missing("billing_records", "insurance_claim_status", "VARCHAR(30) DEFAULT 'not_applicable' NOT NULL")
        _add_col_if_missing("billing_records", "amount_paid", "NUMERIC(12, 2) DEFAULT 0.00 NOT NULL")
        _add_col_if_missing("billing_records", "balance_due", "NUMERIC(12, 2) DEFAULT 0.00 NOT NULL")
        _add_col_if_missing("nursing_tasks", "vital_bp", "VARCHAR(30)")
        _add_col_if_missing("nursing_tasks", "vital_hr", "INTEGER")
        _add_col_if_missing("nursing_tasks", "vital_temp", "VARCHAR(20)")
        _add_col_if_missing("nursing_tasks", "vital_spo2", "INTEGER")
        _add_col_if_missing("nursing_tasks", "intake_output_ml", "VARCHAR(60)")
        _add_col_if_missing("maintenance_records", "scheduled_date", "DATE")
        _add_col_if_missing("maintenance_records", "resolution_notes", "TEXT")
        _add_col_if_missing("procurement_orders", "vendor_phone", "VARCHAR(20)")
        _add_col_if_missing("procurement_orders", "vendor_email", "VARCHAR(150)")
        _add_col_if_missing("procurement_orders", "received_quantity", "INTEGER DEFAULT 0 NOT NULL")
        _add_col_if_missing("patient_complaints", "assigned_to_id", "INTEGER")
        _add_col_if_missing("patient_complaints", "sla_due_at", "TIMESTAMP")
        _add_col_if_missing("patient_complaints", "escalated", "BOOLEAN DEFAULT FALSE NOT NULL")
        _add_col_if_missing("doctor_registration_requests", "requested_role", "VARCHAR(50) DEFAULT 'Doctor' NOT NULL")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ws_manager.capture_loop()
    register_csv_sync_listeners()
    Base.metadata.create_all(bind=engine)
    _ensure_incremental_columns()
    db = SessionLocal()
    try:
        seed_database(db, settings.resolved_upload_dir)
        ensure_patient_portal_seed(db)
        ensure_doctor_accounts_seed(db)
        ensure_staff_accounts_seed(db)
        ensure_extended_operations_seed(db)
        if not os.environ.get("PYTEST_CURRENT_TEST"):
            from app.models import DoctorAssignment, Patient, Visit
            from app.api.routes.patients import assign_department_doctor_for_visit

            unassigned_visits = (
                db.query(Visit)
                .filter(Visit.department_id.isnot(None), Visit.status.in_(["active", "admitted"]))
                .all()
            )
            changed = False
            for v in unassigned_visits:
                has_assign = (
                    db.query(DoctorAssignment)
                    .filter(DoctorAssignment.visit_id == v.id, DoctorAssignment.status == "active")
                    .first()
                )
                if not has_assign:
                    pat = db.query(Patient).filter(Patient.id == v.patient_id).first()
                    if pat and not pat.is_archived:
                        if assign_department_doctor_for_visit(db, v.created_by_id, pat, v):
                            changed = True
            if changed:
                db.commit()

            from app.models import DiagnosticOrder, PatientComplaint as PCModel
            from app.api.routes.laboratory import create_complaint_and_alerts_for_lab_delay

            delayed_orders = db.query(DiagnosticOrder).filter(DiagnosticOrder.status == "delayed").all()
            cmp_changed = False
            for d_ord in delayed_orders:
                has_cmp = (
                    db.query(PCModel)
                    .filter(PCModel.patient_id == d_ord.patient_id, PCModel.subject.contains(d_ord.order_code))
                    .first()
                )
                if not has_cmp:
                    create_complaint_and_alerts_for_lab_delay(db, d_ord)
                    cmp_changed = True
            if cmp_changed:
                db.commit()
    finally:
        db.close()

    if not os.environ.get("PYTEST_CURRENT_TEST"):
        export_all_tables_to_csv(engine)

    monitor_task = None
    if not os.environ.get("PYTEST_CURRENT_TEST"):
        async def _supervisor_monitor_loop():
            from app.agents.supervisor.supervisor_graph import run_continuous_hospital_monitor

            while True:
                await asyncio.sleep(60)
                mon_db = SessionLocal()
                try:
                    run_continuous_hospital_monitor(mon_db)
                except Exception:
                    mon_db.rollback()
                finally:
                    mon_db.close()

        monitor_task = asyncio.create_task(_supervisor_monitor_loop())
    try:
        yield
    finally:
        if monitor_task:
            monitor_task.cancel()
            try:
                await monitor_task
            except asyncio.CancelledError:
                pass


app = FastAPI(
    title="MEDIOPS – Agentic AI-Based Hospital Operations Management System",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ROUTERS = [
    auth.router,
    dashboard.router,
    patients.router,
    routing.router,
    triage.router,
    doctors.router,
    beds.router,
    appointments.router,
    laboratory.router,
    pharmacy.router,
    ambulance.router,
    staff.router,
    discharge.router,
    operations_extended.router,
    ai_docs.router,
    knowledge.router,
    billing.router,
    notifications.router,
    patient_portal.router,
    reports.router,
    supervisor.router,
    audit.router,
]
for prefix in ["/api", "/api/v1"]:
    for router_module in ROUTERS:
        app.include_router(router_module, prefix=prefix)
    app.include_router(notifications.ws_router, prefix=prefix)


@app.get("/api/health")
@app.get("/api/v1/health")
def health_check():
    ollama_ok, ollama_detail = check_ollama_status()
    neo4j_ok, neo4j_detail = check_neo4j_status()
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "database_mode": get_database_mode(),
        "neo4j_mode": "neo4j_live" if neo4j_ok else "simulated_graph",
        "neo4j_detail": neo4j_detail,
        "ai_mode": "ollama" if ollama_ok else "simulated",
        "ollama_detail": ollama_detail,
        "demo_data_present": True,
    }
