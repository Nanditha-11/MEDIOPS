import json
from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.permissions import ALL_ROLES, RoleName, get_current_user, get_user_role_name, require_roles
from app.database.connection import get_db
from app.models import KnowledgeDocument
from app.models.auth import User
from app.rag.rag_service import index_knowledge_document, search_authorized_knowledge
from app.services.role_guide_service import (
    chat_with_role_assistant,
    get_guides_for_role,
    read_role_guide_markdown,
    search_role_guides,
)
from app.utils.audit import log_audit

router = APIRouter(prefix="/knowledge", tags=["Hospital Knowledge RAG"])
settings = get_settings()


class KnowledgeQueryRequest(BaseModel):
    query: str = Field(..., min_length=2)
    category: Optional[str] = None
    top_k: int = Field(4, ge=1, le=10)


@router.get("/documents")
def list_knowledge_documents(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role = get_user_role_name(user)
    docs = db.query(KnowledgeDocument).order_by(KnowledgeDocument.created_at.desc()).all()
    visible = []
    for d in docs:
        try:
            allowed_roles = json.loads(d.allowed_roles_json)
        except Exception:
            allowed_roles = []
        if role == RoleName.ADMIN or role in allowed_roles:
            visible.append({
                "id": d.id,
                "title": d.title,
                "category": d.category,
                "filename": d.filename,
                "allowed_roles": allowed_roles,
                "total_pages": d.total_pages,
                "chunk_count": len(d.chunks),
                "is_approved": d.is_approved,
                "created_at": d.created_at.isoformat() if d.created_at else None,
            })
    return visible


@router.post("/documents/upload")
async def upload_knowledge_document(
    title: str = Form(...),
    category: str = Form(...),
    allowed_roles: str = Form(default=",".join(ALL_ROLES)),
    file: UploadFile = File(...),
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.HOSPITAL_MANAGER)),
    db: Session = Depends(get_db),
):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only approved PDF documents are accepted.")

    safe_name = file.filename.replace(" ", "_")
    target_path = settings.resolved_upload_dir / safe_name
    content_bytes = await file.read()
    target_path.write_bytes(content_bytes)

    roles_list = [r.strip() for r in allowed_roles.split(",") if r.strip()] or ALL_ROLES
    doc = KnowledgeDocument(
        title=title,
        category=category,
        filename=safe_name,
        file_path=str(target_path),
        allowed_roles_json=json.dumps(roles_list),
        is_approved=True,
        uploaded_by_id=user.id,
    )
    db.add(doc)
    db.flush()

    chunks_created = index_knowledge_document(db, doc, target_path)
    log_audit(db, user, "SOP_UPLOADED", "KnowledgeDocument", str(doc.id), f"Indexed {safe_name} ({chunks_created} chunks)")
    db.commit()
    return {
        "id": doc.id,
        "title": doc.title,
        "total_pages": doc.total_pages,
        "chunks_indexed": chunks_created,
        "message": "Hospital PDF uploaded and indexed into pgvector knowledge store.",
    }


@router.post("/search")
def query_hospital_knowledge(
    payload: KnowledgeQueryRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role = get_user_role_name(user)
    result = search_authorized_knowledge(
        db=db,
        query=payload.query,
        user_role=role,
        top_k=payload.top_k,
        category=payload.category,
    )
    log_audit(db, user, "RAG_KNOWLEDGE_SEARCH", "KnowledgeDocument", None, f"Query: {payload.query[:80]}")
    db.commit()
    return result


class RoleGuideQueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=400)
    limit: int = Field(5, ge=1, le=15)


class RoleChatbotMessage(BaseModel):
    role: str
    content: str


class RoleChatbotRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)
    history: List[RoleChatbotMessage] = Field(default_factory=list)


@router.get("/guide")
def list_role_customized_guides(user: User = Depends(get_current_user)):
    role = get_user_role_name(user)
    return {
        "role": role,
        "guides": get_guides_for_role(role),
    }


@router.post("/guide/ask")
def ask_role_customized_guide(
    payload: RoleGuideQueryRequest,
    user: User = Depends(get_current_user),
):
    role = get_user_role_name(user)
    return search_role_guides(payload.query, role, limit=payload.limit)


@router.get("/guide/document")
def get_role_guide_document(user: User = Depends(get_current_user)):
    role = get_user_role_name(user)
    safe_role = role.lower().replace(" ", "_")
    return {
        "filename": f"MEDIOPS_{safe_role}_Guide.md",
        "role": role,
        "content": read_role_guide_markdown(role),
    }


@router.post("/chatbot")
def chat_with_mediops_assistant(
    payload: RoleChatbotRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role = get_user_role_name(user)
    res = chat_with_role_assistant(
        message=payload.message,
        user_role=role,
        history=[{"role": m.role, "content": m.content} for m in payload.history],
    )
    log_audit(db, user, "ROLE_CHATBOT_QUERY", "RoleChatbot", role, payload.message[:100])
    db.commit()
    return res
