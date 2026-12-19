from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from app.database.connection import Base, EmbeddingVector


def utcnow():
    return datetime.now(timezone.utc)


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    category = Column(String(80), nullable=False)  # SOP, Emergency Protocol, Pharmacy Policy, Nursing Guide
    filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    allowed_roles_json = Column(Text, nullable=False)  # JSON array of role names allowed to retrieve
    total_pages = Column(Integer, default=1, nullable=False)
    is_approved = Column(Boolean, default=True, nullable=False)
    uploaded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_index = Column(Integer, nullable=False)
    page_number = Column(Integer, default=1, nullable=False)
    content = Column(Text, nullable=False)
    embedding = Column(EmbeddingVector(384), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    document = relationship("KnowledgeDocument", back_populates="chunks")


class AIGeneratedDocument(Base):
    __tablename__ = "ai_generated_documents"

    id = Column(Integer, primary_key=True, index=True)
    doc_type = Column(String(50), nullable=False)  # patient_summary, handover_note, operational_summary
    title = Column(String(200), nullable=False)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="SET NULL"), nullable=True)
    visit_id = Column(Integer, ForeignKey("visits.id", ondelete="SET NULL"), nullable=True)
    content = Column(Text, nullable=False)
    approval_status = Column(String(30), default="draft", nullable=False, index=True)  # draft, approved, rejected
    ai_mode = Column(String(30), default="simulated", nullable=False)  # ollama, simulated
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class AgentRun(Base):
    __tablename__ = "agent_runs"

    id = Column(Integer, primary_key=True, index=True)
    run_code = Column(String(40), unique=True, nullable=False, index=True)
    workflow_type = Column(String(80), nullable=False)  # emergency_bed_allocation, operational_scan, etc.
    agent_name = Column(String(80), default="Supervisor Agent", nullable=False)
    status = Column(String(30), default="running", nullable=False, index=True)  # running, awaiting_approval, completed, failed, rejected
    ai_mode = Column(String(30), default="simulated", nullable=False)
    input_payload_json = Column(Text, nullable=False)
    timeline_json = Column(Text, nullable=False)  # Step-by-step LangGraph execution timeline
    conflicts_json = Column(Text, nullable=True)
    suggested_plan_json = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    triggered_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    started_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    approvals = relationship("HumanApproval", back_populates="agent_run")


class HumanApproval(Base):
    __tablename__ = "human_approvals"

    id = Column(Integer, primary_key=True, index=True)
    agent_run_id = Column(Integer, ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=True, index=True)
    title = Column(String(200), nullable=False)
    summary = Column(Text, nullable=False)
    action_type = Column(String(80), nullable=False)  # allocate_emergency_bed, assign_doctor, etc.
    proposed_plan_json = Column(Text, nullable=False)
    status = Column(String(30), default="pending", nullable=False, index=True)  # pending, approved, rejected
    requested_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewer_notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)

    agent_run = relationship("AgentRun", back_populates="approvals")


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    recipient_patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=True, index=True)
    target_role = Column(String(50), nullable=True, index=True)
    category = Column(String(50), nullable=False, index=True)  # slug: appointment, bed, billing, general_announcement, etc.
    notification_type = Column(String(60), nullable=True, index=True)  # Display type from canonical list
    severity = Column(String(20), default="normal", nullable=False)  # normal, warning, critical
    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False, nullable=False, index=True)
    is_archived = Column(Boolean, default=False, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    read_at = Column(DateTime(timezone=True), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    source_module = Column(String(60), nullable=True, index=True)
    reference_id = Column(String(80), nullable=True, index=True)

    recipient_patient = relationship("Patient", foreign_keys=[recipient_patient_id])
    sender = relationship("User", foreign_keys=[created_by])


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    username = Column(String(80), nullable=True)
    user_role = Column(String(50), nullable=True)
    action = Column(String(100), nullable=False, index=True)
    resource_type = Column(String(80), nullable=False)
    resource_id = Column(String(50), nullable=True)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
