import logging
from typing import Tuple
import httpx

from app.config import get_settings

logger = logging.getLogger("mediops.llm")
settings = get_settings()

CLINICAL_GUARDRAIL_PROMPT = (
    "You are MEDIOPS Operational AI Assistant. "
    "STRICT RULE: You ONLY assist with hospital operations (bed capacity, doctor availability, "
    "shift scheduling, inventory, document drafting from provided facts, and SOP retrieval). "
    "NEVER diagnose diseases, NEVER prescribe medications, NEVER determine treatment plans, "
    "and NEVER invent clinical facts not explicitly present in the provided records."
)


def check_ollama_status() -> Tuple[bool, str]:
    """Check whether local Ollama server is reachable."""
    try:
        resp = httpx.get(f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/tags", timeout=1.2)
        if resp.status_code == 200:
            data = resp.json()
            models = [m.get("name", "") for m in data.get("models", [])]
            return True, f"connected ({settings.OLLAMA_MODEL}; available: {', '.join(models[:3]) or 'none'})"
    except Exception:
        pass
    return False, "offline"


def generate_operational_text(prompt: str, fallback_text: str) -> Tuple[str, str]:
    """
    Generate operational text via local Ollama when available,
    or return a deterministic structured fallback clearly tagged as simulated.
    Returns: (generated_text, ai_mode) where ai_mode is 'ollama' or 'simulated'.
    """
    connected, _ = check_ollama_status()
    if connected:
        try:
            from langchain_ollama import ChatOllama
            from langchain_core.messages import SystemMessage, HumanMessage

            llm = ChatOllama(
                model=settings.OLLAMA_MODEL,
                base_url=settings.OLLAMA_BASE_URL,
                temperature=0.1,
            )
            res = llm.invoke([
                SystemMessage(content=CLINICAL_GUARDRAIL_PROMPT),
                HumanMessage(content=prompt),
            ])
            content = getattr(res, "content", str(res)).strip()
            if content:
                return content, "ollama"
        except Exception as exc:
            logger.warning("Ollama invocation failed, falling back to simulated output: %s", exc)

    return fallback_text, "simulated"
