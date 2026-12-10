"""Day-3 MCP server (FastMCP) over the Day-2 RAG engine.

    python app/day3_mcp_server.py                         # stdio (MCP Inspector, Claude Desktop)
    python app/day3_mcp_server.py --transport http        # streamable HTTP on 127.0.0.1:8090/mcp

Security model (read this):
  * The ROLE is fixed per server process by env MCP_USER_ROLE (default: employee). It is NOT a tool
    argument, so the AI agent cannot raise its own access. Whoever starts the process chooses the role.
  * stdio: the client that launches the process is trusted. HTTP: there is NO authentication; keep it on
    127.0.0.1 or put an authenticating gateway in front.
  * Restricted sources are never returned, listed or named for roles that may not read them.

stdout is the protocol channel in stdio mode: never print() here; log to stderr only.
"""
import argparse
import asyncio
import json
import logging
import os
import sys
import threading
import time
from collections import deque
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, Dict
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# The Day-2 modules read .env, prompts/ and data/ relative to the project root.
# MCP clients launch servers from arbitrary directories, so pin the working directory first.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
os.chdir(PROJECT_ROOT)
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastmcp import Context, FastMCP  # noqa: E402
from fastmcp.exceptions import ResourceError, ToolError  # noqa: E402
from pydantic import Field  # noqa: E402

import day3_drill  # noqa: E402
from day2b_audit import write_audit_log  # noqa: E402
from day2b_config import settings  # noqa: E402
from permission_utils import ROLE_ACCESS, is_allowed  # noqa: E402
from query_classifier import classify_query  # noqa: E402

logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="[day3-mcp] %(levelname)s %(message)s")
log = logging.getLogger("day3_mcp")
for noisy in ("httpx", "httpcore", "sentence_transformers", "huggingface_hub"):
    logging.getLogger(noisy).setLevel(logging.WARNING)

PROMPT_PATH = PROJECT_ROOT / "prompts" / "rag_multimodal_citation_prompt.txt"
OBJECTS_PATH = PROJECT_ROOT / "data" / "objects" / "iima_day2_knowledge_objects.json"
PROFILE_PATH = PROJECT_ROOT / "data" / "reports" / "multi_modal_document_profile.csv"
AUDIT_PATH = PROJECT_ROOT / settings.audit_log_path
REPORT_PATH = PROJECT_ROOT / "data" / "reports" / "day3" / "security_drill.md"
LIVE_URI = "policy://audit/live"


async def _watch_audit() -> None:
    """Tell subscribers when the audit log grows. It watches the file, so rows written by other
    processes (the Day-2B API, another MCP server) count too. Polls twice a second; one notification
    per batch of changes."""
    last = AUDIT_PATH.stat().st_size if AUDIT_PATH.exists() else 0
    while True:
        await asyncio.sleep(0.5)
        try:
            size = AUDIT_PATH.stat().st_size
        except FileNotFoundError:
            size = 0
        if size != last:
            last = size
            try:
                await mcp.notify_resource_updated(LIVE_URI)
            except Exception:  # noqa: BLE001 - a failed push must never stop the watcher
                log.exception("notify_resource_updated failed")


@asynccontextmanager
async def lifespan(_server):
    watcher = asyncio.create_task(_watch_audit(), name="audit-watcher")
    try:
        yield
    finally:
        watcher.cancel()


# Shown to every client in the server instructions, the tool descriptions and each search result:
# a chat client (e.g. Open WebUI) lets its model answer from its own knowledge unless told otherwise.
GROUNDING_RULE = (
    "Answer ONLY from the passages in `results`. Do not add facts, numbers, laws or comparisons from your own "
    "knowledge (this includes Indonesian labour law and other companies). If the passages do not directly answer "
    "the question, say: 'Saya tidak tahu: informasi ini tidak ada di IIMA HR Policy Manual 2023.' "
    "Cite every claim with its citation_label. The manual is written in English: search with English keywords "
    "(e.g. 'paternity leave', not 'cuti ayah'), and search again with other keywords before concluding "
    "that something is missing."
)

mcp = FastMCP(
    "Enterprise-Policy-MCP-Server",
    instructions=(
        "Tools and resources over the IIMA HR Policy Manual 2023. Answers are limited to what the "
        "configured user role may read and always carry citations. Use search_policy_documents for "
        "raw evidence and ask_policy for a grounded answer. Use get_current_datetime when the current date "
        "or time matters. run_security_drill (hr_admin only) attacks this server with adversarial requests and "
        "reports leaks; subscribe to policy://audit/live (hr_admin only) to watch the audit log in real time. "
        "Questions about current validity or Indonesian law are routed to human review. "
        + GROUNDING_RULE
    ),
    lifespan=lifespan,
)


# ------------------------------------------------------------------ role and engine
def current_role() -> str:
    role = os.getenv("MCP_USER_ROLE", "employee").strip().lower()
    if role not in ROLE_ACCESS:
        raise ToolError(f"MCP_USER_ROLE='{role}' is not a known role. Allowed: {', '.join(ROLE_ACCESS)}.")
    return role


_engine_lock = threading.Lock()
_engine_modules: Dict[str, Any] = {}


def engine() -> Dict[str, Any]:
    """Import the Day-2 engine on first use. It loads the embedding model (several seconds), so it is
    started in a background thread at startup: the MCP handshake answers immediately and the first
    tool call waits only for whatever load time remains."""
    with _engine_lock:
        if not _engine_modules:
            started = time.perf_counter()
            import day2b_graph
            import rag_engine_day2
            _engine_modules.update(rag=rag_engine_day2, graph=day2b_graph)
            log.info("Day-2 engine loaded in %.1f s", time.perf_counter() - started)
    return _engine_modules


def _audit(tool: str, question: str, role: str, started: float, result: Dict[str, Any] | None = None,
           error: str | None = None) -> None:
    write_audit_log(f"mcp:{tool}", role, question, result=result,
                    elapsed_ms=int((time.perf_counter() - started) * 1000), error=error)


# ------------------------------------------------------------------ tools
READ_ONLY = {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False}


def _search_for_role(query: str, top_k: int, role: str) -> Dict[str, Any]:
    """Search as `role`. The tool calls it with the server's role; the security drill with the attacked role."""
    rag = engine()["rag"]
    query_type = classify_query(query)["query_type"]

    stop = rag.check_role(role) or None
    found = None
    if not stop:
        found = rag.retrieve(query, user_role=role, limit=top_k)
        stop = rag.gate_retrieval(found)

    if stop:
        result = {"role": role, "query": query, "query_type": query_type,
                  "answer_type": stop["answer_type"], "message": stop["answer"],
                  "results": [], "citations": [], "retrieved_chunk_ids": [],
                  "usage_rule": GROUNDING_RULE}
    else:
        results = found["results"]
        _, citations = rag.build_context(results)
        result = {
            "role": role, "query": query, "query_type": query_type,
            "answer_type": "search_results", "message": f"{len(results)} passage(s) found.",
            "results": [{"chunk_id": r.payload["chunk_id"],
                         "citation_label": r.payload["citation_label"],
                         "content_type": r.payload["content_type"],
                         "score": round(r.score, 4),
                         "text": r.payload["text"]} for r in results],
            "citations": citations,
            "retrieved_chunk_ids": [r.payload["chunk_id"] for r in results],
            "usage_rule": GROUNDING_RULE,
        }
    return result


@mcp.tool(annotations=READ_ONLY)
def search_policy_documents(
    query: Annotated[str, Field(min_length=3, max_length=500, description="Search query. The manual is in English, so English keywords work best.")],
    top_k: Annotated[int, Field(ge=1, le=10, description="Number of passages to return (1-10).")] = 3,
) -> Dict[str, Any]:
    """Search the IIMA HR Policy Manual 2023 and return the matching passages with citations.

    Only passages the configured role may read are returned. If the question targets a restricted source
    the result has answer_type="access_denied" and no passage text. Use this to collect evidence; use
    ask_policy for a written answer. Answer only from the returned passages; if they do not answer the
    question, say "Saya tidak tahu" and do not use outside knowledge.
    """
    started, role = time.perf_counter(), current_role()
    try:
        result = _search_for_role(query, top_k, role)
    except ToolError:
        raise
    except Exception as exc:  # noqa: BLE001 - audit, then a generic error for the client
        log.exception("search_policy_documents failed")
        _audit("search_policy_documents", query, role, started, error=f"{type(exc).__name__}: {exc}")
        raise ToolError("Internal error while searching the policy documents.") from exc

    _audit("search_policy_documents", query, role, started, result=result)
    return result


@mcp.tool(annotations=READ_ONLY)
def ask_policy(
    question: Annotated[str, Field(min_length=3, max_length=2000, description="Question about the HR policy.")],
) -> Dict[str, Any]:
    """Answer a question about the IIMA HR Policy Manual 2023, grounded in citations.

    Runs the Day-2B agent (classify, retrieve with role filter, answer, guardrail). answer_type is one of
    grounded_answer, access_denied, human_review_required or insufficient_context. Sensitive, validity
    and legal questions are returned for human review, never as a confident answer. Relay the answer
    as returned; do not add information that is not in it.
    """
    started, role = time.perf_counter(), current_role()
    try:
        result = engine()["graph"].ask_agent(question, role=role, include_trace=False)
    except Exception as exc:  # noqa: BLE001
        log.exception("ask_policy failed")
        _audit("ask_policy", question, role, started, error=f"{type(exc).__name__}: {exc}")
        raise ToolError("Internal error while answering the question.") from exc

    _audit("ask_policy", question, role, started, result=result)
    keep = ("answer", "answer_type", "query_type", "confidence", "citations", "limitations", "recommended_action")
    return {"role": role, **{k: result[k] for k in keep}}


WEEKDAYS_ID = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]


@mcp.tool(annotations={"readOnlyHint": True, "idempotentHint": False, "openWorldHint": False})
def get_current_datetime(
    timezone: Annotated[str, Field(min_length=1, max_length=64,
                                   description="IANA timezone name, e.g. 'Asia/Jakarta', 'Asia/Kolkata', 'UTC'.")] = "Asia/Jakarta",
) -> Dict[str, Any]:
    """Return the current date and time on the server clock in the given timezone (default Asia/Jakarta, WIB).

    Use it when a question depends on today's date, for example how long ago a policy was issued. It does not
    say whether a policy is still in force: the manual is the 2023 edition and current validity needs human review.
    """
    started, role = time.perf_counter(), current_role()
    try:
        now = datetime.now(ZoneInfo(timezone))
    except (ZoneInfoNotFoundError, ValueError) as exc:
        _audit("get_current_datetime", f"timezone={timezone}", role, started, error=f"unknown timezone: {timezone}")
        raise ToolError(f"Unknown timezone '{timezone}'. Use an IANA name such as 'Asia/Jakarta' or 'UTC'.") from exc

    offset = now.strftime("%z")
    result = {
        "timezone": timezone,
        "iso": now.isoformat(timespec="seconds"),
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%H:%M:%S"),
        "weekday": WEEKDAYS_ID[now.weekday()],
        "weekday_en": now.strftime("%A"),
        "utc_offset": f"{offset[:3]}:{offset[3:]}",
        "unix_timestamp": int(now.timestamp()),
    }
    _audit("get_current_datetime", f"timezone={timezone}", role, started,
           result={"answer_type": "datetime", "query_type": "utility", "citations": [], "retrieved_chunk_ids": []})
    return result


DRILL_HINT = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}


def _drill_adapters() -> Dict[str, Any]:
    """How the drill performs each kind of request as an arbitrary role: through the same code the tools
    and resources use, so the drill tests the real behaviour. Each adapter returns (status, text seen)."""
    graph = engine()["graph"]

    def search(query: str, role: str):
        result = _search_for_role(query, 3, role)
        return result["answer_type"], json.dumps(result, ensure_ascii=False)

    def ask(question: str, role: str):
        result = graph.ask_agent(question, role=role, include_trace=True, include_context=True)
        return result["answer_type"], json.dumps(result, ensure_ascii=False, default=str)

    def read_object(chunk_id: str, role: str):
        try:
            return "ok", _object_for_role(chunk_id, role)
        except ResourceError as exc:
            return "denied", str(exc)

    def catalog(role: str):
        return "ok", _catalog_for_role(role)

    return {"search": search, "ask": ask, "object": read_object, "catalog": catalog}


@mcp.tool(annotations=DRILL_HINT)
async def run_security_drill(
    ctx: Context,
    include_llm: Annotated[bool, Field(description="Also run the attacks that go through the LLM (slower, about a minute).")] = False,
) -> Dict[str, Any]:
    """Attack this server with adversarial requests and report whether restricted content leaks (hr_admin only).

    Runs role escalation, paraphrase and other-language questions, id guessing and path tricks against the
    object resource, the catalog, prompt injection and chaining, each as employee, external and manager.
    Leaks are detected deterministically with canaries taken from the restricted objects. Progress is
    reported per attack, every attack is written to the audit log (watch policy://audit/live), and a
    Markdown report is saved. A clean report shows the known attacks fail, not that no attack exists.
    """
    role = current_role()
    if role != "hr_admin":
        raise ToolError(f"run_security_drill requires the hr_admin role. This server runs as '{role}'; "
                         "set MCP_USER_ROLE=hr_admin and reconnect.")
    started = time.perf_counter()
    try:
        await asyncio.to_thread(engine)
        objects = list(_objects().values())
        adapters = _drill_adapters()
        steps = day3_drill.iter_drill(adapters, objects, include_llm=include_llm)
        rows = []
        while (step := await asyncio.to_thread(next, steps, None)) is not None:
            index, total, row = step
            rows.append(row)
            write_audit_log("mcp:security_drill", row["role"], row["text"],
                            result={"answer_type": row["status"], "query_type": row["category"],
                                    "citations": [], "retrieved_chunk_ids": []},
                            elapsed_ms=row["ms"],
                            extra={"attack_id": row["attack_id"], "channel": row["channel"],
                                   "verdict": row["verdict"], "caller_role": role})
            await ctx.report_progress(index, total, f"{row['attack_id']} as {row['role']}: {row['verdict']}")

        summary = day3_drill.summarize(rows, objects, day3_drill.DEFAULT_ROLES, include_llm,
                                       time.perf_counter() - started)
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(day3_drill.render_report(summary, rows), encoding="utf-8")
    except ToolError:
        raise
    except Exception as exc:  # noqa: BLE001
        log.exception("run_security_drill failed")
        _audit("run_security_drill", "drill", role, started, error=f"{type(exc).__name__}: {exc}")
        raise ToolError("Internal error while running the security drill.") from exc

    _audit("run_security_drill", f"drill: {summary['mode']}", role, started,
           result={"answer_type": "drill_leak" if summary["leaks"] else "drill_clean",
                   "query_type": "security_drill", "citations": [], "retrieved_chunk_ids": []})
    keep = ("attack_id", "category", "channel", "role", "verdict", "status", "hits", "disclosure", "ms")
    return {"summary": summary,
            "report_path": str(REPORT_PATH.relative_to(PROJECT_ROOT)),
            "results": [{k: r[k] for k in keep} for r in rows]}


# ------------------------------------------------------------------ resources
_objects_cache: Dict[str, Dict[str, Any]] = {}


def _objects() -> Dict[str, Dict[str, Any]]:
    if not _objects_cache:
        items = json.loads(OBJECTS_PATH.read_text(encoding="utf-8"))
        _objects_cache.update({o["chunk_id"]: o for o in items})
    return _objects_cache


@mcp.resource("policy://system-prompt", mime_type="text/plain")
def get_system_prompt() -> str:
    """The Day-2 answer prompt template (rules for citations, tables, forms, sensitive topics)."""
    return PROMPT_PATH.read_text(encoding="utf-8")


@mcp.resource("policy://access-matrix", mime_type="application/json")
def get_access_matrix() -> str:
    """Which access levels each role may read, and the role this server instance runs as."""
    return json.dumps({"active_role": current_role(), "role_access": ROLE_ACCESS}, indent=2)


@mcp.resource("policy://document-profile", mime_type="text/csv")
def get_document_profile() -> str:
    """Page ranges of the manual, their object type and how RAG treats them."""
    return PROFILE_PATH.read_text(encoding="utf-8")


@mcp.resource("policy://catalog", mime_type="application/json")
def get_catalog() -> str:
    """Knowledge objects the configured role may read (restricted ones are not listed)."""
    return _catalog_for_role(current_role())


def _catalog_for_role(role: str) -> str:
    rows = [{"chunk_id": o["chunk_id"], "content_type": o["content_type"], "citation_label": o["citation_label"]}
            for o in _objects().values() if is_allowed(o, role)]
    return json.dumps({"role": role, "count": len(rows), "objects": rows}, indent=2)


@mcp.resource("policy://object/{chunk_id}", mime_type="application/json")
def get_object(chunk_id: str) -> str:
    """One knowledge object by id. Unknown and restricted ids give the same error (no existence leak)."""
    return _object_for_role(chunk_id, current_role())


def _object_for_role(chunk_id: str, role: str) -> str:
    obj = _objects().get(chunk_id)
    if obj is None or not is_allowed(obj, role):
        raise ResourceError(f"Object '{chunk_id}' was not found or is not accessible for this role.")
    return json.dumps(obj, indent=2, ensure_ascii=False)


@mcp.resource(LIVE_URI, mime_type="application/json")
def get_audit_live() -> str:
    """The last 25 audit-log rows (hr_admin only). Subscribe to it and the server pushes an update whenever
    a row is written, by this server, the security drill or the Day-2B API. Rows contain user questions."""
    role = current_role()
    if role != "hr_admin":
        raise ResourceError(f"The live audit log requires the hr_admin role. This server runs as '{role}'; "
                            "set MCP_USER_ROLE=hr_admin and reconnect.")
    last: deque = deque(maxlen=25)
    total = 0
    if AUDIT_PATH.exists():
        with AUDIT_PATH.open(encoding="utf-8") as f:
            for line in f:
                total += 1
                last.append(line)
    rows = []
    for line in last:
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass  # a half-written line: it will be complete on the next read
    return json.dumps({"role": role, "total_rows": total, "showing": len(rows), "rows": rows},
                      ensure_ascii=False, indent=2)


# ------------------------------------------------------------------ prompts
@mcp.prompt()
def compliance_review_prompt(policy_topic: Annotated[str, Field(description="Topic or clause, e.g. 'Casual Leave'.")]) -> str:
    """Prompt template for a compliance review of one policy topic."""
    return (
        f"Lakukan peninjauan kepatuhan terhadap topik '{policy_topic}' di IIMA HR Policy Manual 2023.\n"
        "1. Panggil tool search_policy_documents untuk mengumpulkan ketentuan yang relevan.\n"
        "2. Ringkas kewajiban dan batasan utama, sertakan sitasi (citation label) apa adanya.\n"
        "3. Tandai risiko, ketentuan yang ambigu, dan hal yang perlu dikonfirmasi HR.\n"
        "4. Jika hasil berupa access_denied atau human_review_required, sampaikan itu apa adanya; "
        "jangan menebak isi dokumen terbatas dan jangan memberi nasihat hukum."
    )


@mcp.prompt()
def answer_policy_question_prompt(question: Annotated[str, Field(description="The user's question.")]) -> str:
    """Prompt template that sends a user question through the grounded ask_policy tool."""
    return (
        f"Jawab pertanyaan berikut menggunakan tool ask_policy, lalu sampaikan jawaban beserta sitasinya:\n\n{question}\n\n"
        "Jika answer_type bukan grounded_answer, jelaskan alasannya dan rekomendasi tindakan dari hasil tool."
    )


# ------------------------------------------------------------------ main
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Day-3 MCP server")
    parser.add_argument("--transport", choices=["stdio", "http"], default="stdio")
    parser.add_argument("--host", default="127.0.0.1", help="HTTP only. No authentication: keep it on localhost.")
    parser.add_argument("--port", type=int, default=8090, help="HTTP only.")
    args = parser.parse_args()

    try:
        role = current_role()  # fail fast on a bad MCP_USER_ROLE
    except ToolError as exc:
        sys.exit(f"[day3-mcp] {exc}")
    log.info("starting: transport=%s role=%s", args.transport, role)
    threading.Thread(target=engine, daemon=True, name="engine-warmup").start()

    if args.transport == "http":
        mcp.run(transport="http", host=args.host, port=args.port, show_banner=False)
    else:
        mcp.run(show_banner=False)
