import hashlib
import json
import logging
import math
from pathlib import Path
from typing import List, Optional
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.connection import get_database_mode, is_pgvector_available
from app.llm.ollama_client import generate_operational_text
from app.models.ai_governance import DocumentChunk, KnowledgeDocument

logger = logging.getLogger("mediops.rag")
settings = get_settings()

_embedder = None


def _get_embedder():
    global _embedder
    if _embedder is not None:
        return _embedder
    try:
        from sentence_transformers import SentenceTransformer

        _embedder = SentenceTransformer(settings.EMBEDDING_MODEL, local_files_only=False)
        return _embedder
    except Exception as exc:
        logger.warning("SentenceTransformer unavailable (%s); using deterministic lexical embedding fallback.", exc)
        _embedder = False
        return None


def compute_embedding(text: str) -> List[float]:
    embedder = _get_embedder()
    if embedder:
        vec = embedder.encode(text, normalize_embeddings=True)
        return [float(x) for x in vec.tolist()]

    # Deterministic 384-d lexical hash fallback for offline/restricted environments
    dim = 384
    vec = [0.0] * dim
    tokens = [t.strip(".,:;!?()[]{}\"'").lower() for t in text.split() if len(t) > 1]
    for tok in tokens:
        h = int(hashlib.sha256(tok.encode("utf-8")).hexdigest(), 16)
        idx = h % dim
        vec[idx] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _cosine_similarity(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


def extract_pdf_pages(file_path: Path) -> List[tuple[int, str]]:
    """Extract (page_number, text) pairs using PyPDF."""
    from pypdf import PdfReader

    reader = PdfReader(str(file_path))
    pages = []
    for idx, page in enumerate(reader.pages, start=1):
        txt = (page.extract_text() or "").strip()
        if txt:
            pages.append((idx, txt))
    return pages


def chunk_text(text: str, chunk_size: int = 700, chunk_overlap: int = 120) -> List[str]:
    try:
        from langchain_text_splitters import RecursiveCharacterTextSplitter

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        return splitter.split_text(text)
    except Exception:
        # Simple sliding window fallback
        chunks = []
        start = 0
        while start < len(text):
            chunks.append(text[start : start + chunk_size])
            start += max(1, chunk_size - chunk_overlap)
        return chunks


def index_knowledge_document(db: Session, doc: KnowledgeDocument, file_path: Path) -> int:
    """Parse PDF with PyPDF, chunk with LangChain, embed with SentenceTransformers, store in DB."""
    pages = []
    if file_path.suffix.lower() == ".pdf":
        try:
            pages = extract_pdf_pages(file_path)
        except Exception as exc:
            logger.warning("PyPDF extraction failed for %s: %s", file_path, exc)
    if not pages:
        raw_text = file_path.read_text(encoding="utf-8", errors="ignore")
        pages = [(1, raw_text)] if raw_text.strip() else []

    doc.total_pages = max(1, len(pages))
    db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete()

    chunk_count = 0
    for page_num, page_text in pages:
        for part in chunk_text(page_text):
            vec = compute_embedding(part)
            db.add(
                DocumentChunk(
                    document_id=doc.id,
                    chunk_index=chunk_count,
                    page_number=page_num,
                    content=part,
                    embedding=vec,
                )
            )
            chunk_count += 1
    db.flush()
    return chunk_count


def ensure_seed_chunks_embedded(db: Session) -> None:
    """Compute embeddings for any seeded chunks that don't have vectors yet."""
    missing = db.query(DocumentChunk).filter(DocumentChunk.embedding.is_(None)).all()
    if not missing:
        return
    for chunk in missing:
        chunk.embedding = compute_embedding(chunk.content)
    db.commit()


def search_authorized_knowledge(
    db: Session,
    query: str,
    user_role: str,
    top_k: int = 4,
    category: Optional[str] = None,
) -> dict:
    """
    Enforce document-level role permissions BEFORE retrieval,
    then rank chunks using pgvector (PostgreSQL) or cosine similarity (dev fallback).
    """
    ensure_seed_chunks_embedded(db)

    docs_query = db.query(KnowledgeDocument).filter(KnowledgeDocument.is_approved.is_(True))
    if category:
        docs_query = docs_query.filter(KnowledgeDocument.category == category)

    authorized_docs = []
    for d in docs_query.all():
        try:
            allowed = json.loads(d.allowed_roles_json)
        except Exception:
            allowed = []
        if user_role in allowed or user_role == "Admin":
            authorized_docs.append(d)

    if not authorized_docs:
        return {
            "answer": "No approved hospital documents are accessible for your role matching this query.",
            "sources": [],
            "ai_mode": "simulated",
        }

    doc_map = {d.id: d for d in authorized_docs}
    authorized_ids = list(doc_map.keys())
    query_vec = compute_embedding(query)

    results = []
    if get_database_mode() == "postgresql" and is_pgvector_available():
        try:
            rows = (
                db.query(
                    DocumentChunk,
                    DocumentChunk.embedding.cosine_distance(query_vec).label("dist"),
                )
                .filter(DocumentChunk.document_id.in_(authorized_ids))
                .order_by("dist")
                .limit(top_k)
                .all()
            )
            for chunk, dist in rows:
                results.append((chunk, max(0.0, 1.0 - float(dist))))
        except Exception as exc:
            logger.warning("pgvector cosine query fallback: %s", exc)
            results = []

    if not results:
        chunks = db.query(DocumentChunk).filter(DocumentChunk.document_id.in_(authorized_ids)).all()
        scored = []
        q_terms = {t.lower() for t in query.split() if len(t) > 2}
        for ch in chunks:
            sim = _cosine_similarity(query_vec, ch.embedding or [])
            # Boost exact keyword overlap slightly for short queries
            overlap = sum(1 for t in q_terms if t in ch.content.lower())
            score = sim + min(0.25, overlap * 0.05)
            scored.append((ch, score))
        scored.sort(key=lambda x: x[1], reverse=True)
        results = scored[:top_k]

    sources = []
    context_blocks = []
    for chunk, score in results:
        doc = doc_map[chunk.document_id]
        sources.append({
            "document_id": doc.id,
            "document_title": doc.title,
            "filename": doc.filename,
            "category": doc.category,
            "page_number": chunk.page_number,
            "score": round(float(score), 4),
            "excerpt": chunk.content[:320] + ("..." if len(chunk.content) > 320 else ""),
        })
        context_blocks.append(f"[{doc.title} | Page {chunk.page_number}]\n{chunk.content}")

    prompt = (
        f"Answer the hospital staff question strictly using the approved SOP excerpts below.\n"
        f"Cite document titles and page numbers. Do not invent facts.\n\n"
        f"Question: {query}\n\nExcerpts:\n" + "\n\n".join(context_blocks)
    )
    fallback_answer = (
        "Based on the retrieved approved hospital SOPs:\n\n"
        + "\n\n".join(
            f"• **{s['document_title']}** (Page {s['page_number']}): {s['excerpt']}"
            for s in sources
        )
    )
    answer, ai_mode = generate_operational_text(prompt, fallback_answer)
    return {
        "answer": answer,
        "sources": sources,
        "ai_mode": ai_mode,
    }
