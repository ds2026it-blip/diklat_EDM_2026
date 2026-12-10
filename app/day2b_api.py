"""Day-2B REST API around the LangGraph agent.

Run from the project root:
    python app/day2b_api.py
or
    uvicorn --app-dir app day2b_api:app --host 127.0.0.1 --port 8088

NOTE: there is no authentication. The caller chooses the role, so anyone who can reach the
port can ask as `hr_admin`. Fine for a training lab, not for production.
"""
import logging
import re
import time
import uuid
from typing import Any, Dict, List

import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

import llm_utils
import rag_engine_day2
from day2b_audit import write_audit_log
from day2b_config import settings
from day2b_graph import ask_agent

logger = logging.getLogger("day2b_api")

app = FastAPI(
    title="Day-2B Agentic Document Intelligence API",
    description="LangGraph agent over the IIMA HR Policy Manual 2023 (permission-aware, with citations).",
    version="1.0.0",
)


# ----------------------------------------------------------------------------- models
class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    role: str = "employee"
    include_trace: bool = True
    include_context: bool = False


class AskResponse(BaseModel):
    answer: str
    answer_type: str
    query_type: str
    confidence: str
    citations: List[Dict[str, Any]]
    limitations: str
    recommended_action: str
    evidence_package: str
    trace: List[Dict[str, Any]]
    retrieved_context: str | None = None
    retrieved_chunk_ids: List[str] = []


class ChatMessage(BaseModel):
    role: str
    content: Any = ""


class ChatRequest(BaseModel):
    messages: List[ChatMessage]
    model: str | None = None
    temperature: float | None = None   # accepted for compatibility, not used
    stream: bool = False
    user: str | None = None            # accepted for compatibility, not used


# ----------------------------------------------------------------------------- helpers
ROLE_PATTERNS = [
    re.compile(r"USER_ROLE\s*=\s*([A-Za-z_]+)"),
    re.compile(r"\[role\s*=\s*([A-Za-z_]+)\]", re.IGNORECASE),
]
ROLE_PREFIX = re.compile(r"^\s*\[role\s*=\s*[A-Za-z_]+\]\s*", re.IGNORECASE)


def message_text(content: Any) -> str:
    """OpenAI clients may send content as a list of parts; keep the text parts."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(part.get("text", "") for part in content if isinstance(part, dict))
    return str(content)


def extract_role_and_question(messages: List[ChatMessage]) -> tuple[str, str]:
    """Role: `USER_ROLE=<role>` or `[role=<role>]` anywhere in the messages (default employee).
    Question: the last user message, without a leading `[role=...]`."""
    texts = [message_text(m.content) for m in messages]

    role = "employee"
    for text in texts:
        for pattern in ROLE_PATTERNS:
            match = pattern.search(text)
            if match:
                role = match.group(1).lower()

    question = ""
    for m in reversed(messages):
        if m.role == "user":
            question = ROLE_PREFIX.sub("", message_text(m.content)).strip()
            break
    return role, question


def format_chat_content(result: Dict[str, Any]) -> str:
    parts = [result["answer"].strip()]
    if result["citations"]:
        parts.append("**Citations**\n" + "\n".join(f"- {c['citation_label']}" for c in result["citations"]))
    if result["limitations"]:
        parts.append(f"**Limitations**\n{result['limitations']}")
    if result["recommended_action"]:
        parts.append(f"**Recommended Action**\n{result['recommended_action']}")
    return "\n\n".join(parts)


def run_agent(endpoint: str, question: str, role: str, include_trace: bool,
              include_context: bool) -> Dict[str, Any]:
    """Run the agent, write the audit log, and turn any failure into a generic HTTP 500."""
    started = time.perf_counter()
    try:
        result = ask_agent(question, role=role, include_trace=include_trace, include_context=include_context)
    except Exception as exc:  # noqa: BLE001 - audit first, then report a generic error
        elapsed = int((time.perf_counter() - started) * 1000)
        logger.exception("agent failed")
        write_audit_log(endpoint, role, question, elapsed_ms=elapsed, error=f"{type(exc).__name__}: {exc}")
        raise HTTPException(status_code=500, detail="Internal error while answering the question.") from exc

    elapsed = int((time.perf_counter() - started) * 1000)
    write_audit_log(endpoint, role, question, result=result, elapsed_ms=elapsed)
    return result


# ----------------------------------------------------------------------------- endpoints
@app.get("/health")
def health() -> Dict[str, Any]:
    try:
        qdrant_ok = rag_engine_day2.qdrant.collection_exists(rag_engine_day2.COLLECTION_NAME)
    except Exception:  # noqa: BLE001
        qdrant_ok = False
    return {
        "status": "ok" if qdrant_ok else "degraded",
        "service": settings.service_name,
        "model": llm_utils.LLM_MODEL,
        "collection": rag_engine_day2.COLLECTION_NAME,
        "qdrant_collection_found": qdrant_ok,
    }


@app.post("/agent/ask", response_model=AskResponse)
def agent_ask(request: AskRequest) -> Dict[str, Any]:
    return run_agent("/agent/ask", request.question, request.role,
                     request.include_trace, request.include_context)


@app.get("/v1/models")
def list_models() -> Dict[str, Any]:
    return {"object": "list",
            "data": [{"id": settings.openai_model_id, "object": "model",
                      "created": int(time.time()), "owned_by": "day2b"}]}


@app.post("/v1/chat/completions")
def chat_completions(request: ChatRequest) -> Dict[str, Any]:
    if request.stream:
        raise HTTPException(status_code=400, detail="stream=true is not supported. Turn streaming off in the client.")

    role, question = extract_role_and_question(request.messages)
    if not question:
        raise HTTPException(status_code=400, detail="No user message found.")

    result = run_agent("/v1/chat/completions", question, role, include_trace=False, include_context=False)

    return {
        "id": f"chatcmpl-{uuid.uuid4().hex[:24]}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": settings.openai_model_id,
        "choices": [{"index": 0,
                     "message": {"role": "assistant", "content": format_chat_content(result)},
                     "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    }


if __name__ == "__main__":
    uvicorn.run("day2b_api:app", host=settings.api_host, port=settings.api_port)
