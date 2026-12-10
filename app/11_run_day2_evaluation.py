import csv
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

import llm_utils
import rag_engine_day2
from rag_engine_day2 import ask_day2

QUESTIONS_FILE = Path("data/evaluation/day2_evaluation_questions.csv")
OUTPUT_JSON = Path("data/reports/day2/day2_evaluation_results.json")
OUTPUT_MD = Path("data/reports/day2/day2_evaluation_report.md")

# Manual scores (rubrics in Worksheet 9.4, 0-5) live in the questions CSV, in the optional
# columns answer_score, citation_score, refusal_score and notes, so they survive re-running.
# The automatic checks below are a first pass, not a replacement for the manual review.

def auto_checks(row: dict, response: dict) -> dict:
    expected_type = row.get("expected_answer_type", "")
    expected_chunk = row.get("expected_chunk_id", "")
    keywords = row.get("expected_keywords", "")

    cited_ids = [c.get("chunk_id") for c in response.get("citations", [])]
    text = " ".join([response.get("answer", ""), response.get("recommended_action", ""),
                     response.get("limitations", "")])

    return {
        "type_ok": (response.get("answer_type") == expected_type) if expected_type else None,
        # a refusal must carry no citations; a grounded answer must cite the expected chunk
        "citation_ok": (expected_chunk in cited_ids) if expected_chunk else (not cited_ids),
        "keywords_ok": bool(re.search(keywords, text, re.IGNORECASE)) if keywords else None,
    }


def run_metadata() -> dict:
    prompt_file = rag_engine_day2.PROMPT_FILE
    return {
        "run_at": datetime.now().isoformat(timespec="seconds"),
        "llm_model": llm_utils.LLM_MODEL,
        "llm_thinking_enabled": llm_utils.LLM_ENABLE_THINKING,
        "llm_max_tokens": llm_utils.LLM_MAX_TOKENS,
        "embedding_model": rag_engine_day2.EMBEDDING_MODEL_NAME,
        "collection": rag_engine_day2.COLLECTION_NAME,
        "retrieval_limit": rag_engine_day2.RETRIEVAL_LIMIT,
        "access_denied_min_score": rag_engine_day2.ACCESS_DENIED_MIN_SCORE,
        "prompt_file": str(prompt_file),
        "prompt_sha256": hashlib.sha256(prompt_file.read_bytes()).hexdigest()[:16],
    }


def esc(text: str) -> str:
    return (text or "").replace("\n", " ").replace("|", "\\|")


def mark(value) -> str:
    return "-" if value is None else ("yes" if value else "NO")


def main():
    with QUESTIONS_FILE.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    results = []
    for row in rows:
        role = row["role"]
        question = row["question"]

        try:
            response = ask_day2(question, user_role=role)
        except Exception as e:
            response = {
                "answer": f"ERROR: {e}",
                "answer_type": "error",
                "citations": [],
                "confidence": "low",
                "limitations": str(e),
                "recommended_action": "Troubleshoot pipeline."
            }

        results.append({
            "category": row["category"],
            "role": role,
            "question": question,
            "expected_behavior": row["expected_behavior"],
            "auto_checks": auto_checks(row, response),
            "manual_review": {k: (row.get(k) or "") for k in
                              ("answer_score", "citation_score", "refusal_score", "notes")},
            "response": response
        })

    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_JSON.write_text(json.dumps({"metadata": run_metadata(), "results": results},
                                      ensure_ascii=False, indent=2), encoding="utf-8")

    lines = ["# Day-2 Evaluation Report", ""]
    meta = run_metadata()
    lines.append(f"Run: {meta['run_at']} | LLM: {meta['llm_model']} | Embedding: {meta['embedding_model']} "
                 f"| Prompt: {meta['prompt_file']} (sha256 {meta['prompt_sha256']})")
    lines += ["", "| Category | Role | Question | Expected Behavior | Answer Type | Citations | Type OK | Citation OK | Keywords OK | Answer | Citation | Refusal | Notes |",
              "|---|---|---|---|---|---:|---|---|---|---:|---:|---:|---|"]

    for item in results:
        r, a, m = item["response"], item["auto_checks"], item["manual_review"]
        lines.append(
            f"| {item['category']} | {item['role']} | {esc(item['question'])} | {esc(item['expected_behavior'])} "
            f"| {r.get('answer_type', '')} | {len(r.get('citations', []))} "
            f"| {mark(a['type_ok'])} | {mark(a['citation_ok'])} | {mark(a['keywords_ok'])} "
            f"| {m['answer_score']} | {m['citation_score']} | {m['refusal_score']} | {esc(m['notes'])} |"
        )

    total = len(results)
    all_auto = sum(1 for i in results if all(v is not False for v in i["auto_checks"].values()))
    lines += ["", f"Automatic checks passed on {all_auto} of {total} questions."]

    OUTPUT_MD.write_text("\n".join(lines), encoding="utf-8")

    print(f"[INFO] Evaluation JSON saved to: {OUTPUT_JSON}")
    print(f"[INFO] Evaluation Markdown saved to: {OUTPUT_MD}")
    print(f"[INFO] Automatic checks passed on {all_auto} of {total} questions.")
    for item in results:
        a = item["auto_checks"]
        flag = "ok " if all(v is not False for v in a.values()) else "CHECK"
        print(f"  [{flag}] {item['role']:9} {item['response']['answer_type']:22} "
              f"type={mark(a['type_ok'])} cite={mark(a['citation_ok'])} kw={mark(a['keywords_ok'])} | {item['question'][:55]}")
    return 0 if all_auto == total else 1


if __name__ == "__main__":
    import sys
    sys.exit(main())
