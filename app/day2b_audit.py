import hashlib
import json
import sys
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

from day2b_config import settings

_lock = threading.Lock()


def write_audit_log(endpoint: str, role: str, question: str,
                    result: Dict[str, Any] | None = None,
                    elapsed_ms: int | None = None,
                    error: str | None = None,
                    extra: Dict[str, Any] | None = None) -> None:
    """Append one JSON line per request. Never raises: an audit failure must not break the API."""
    record: Dict[str, Any] = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "endpoint": endpoint,
        "role": role,
        "question_sha256": hashlib.sha256(question.encode("utf-8")).hexdigest()[:16],
    }
    if settings.audit_log_question:
        record["question"] = question[:500]

    if result is not None:
        record.update({
            "answer_type": result.get("answer_type"),
            "query_type": result.get("query_type"),
            "citation_count": len(result.get("citations", [])),
            # Only objects the role was allowed to read are ever listed here.
            "retrieved_chunk_ids": result.get("retrieved_chunk_ids", []),
        })
    if elapsed_ms is not None:
        record["elapsed_ms"] = elapsed_ms
    if error:
        record["error"] = error[:300]
    if extra:
        record.update(extra)  # e.g. security-drill rows: attack_id, category, verdict

    try:
        path = Path(settings.audit_log_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with _lock, path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError as e:  # pragma: no cover - disk problems
        print(f"[WARN] audit log write failed: {e}", file=sys.stderr)  # stdout is the MCP stdio channel
