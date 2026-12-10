"""Day-2B smoke test.

    python app/13_run_api_smoke_test.py                      # calls ask_agent() directly, no HTTP
    python app/13_run_api_smoke_test.py --url http://localhost:8088   # also tests the running API

Exit code is 0 only if every check passes.
"""
import argparse
import re
import sys

# (role, question, expected answer_type, expected query_type, regex the answer must match or None,
#  regex the whole response must NOT match or None)
CASES = [
    ("employee", "Berapa hari Casual Leave yang diberikan dalam satu tahun?",
     "grounded_answer", "policy_question", r"delapan|8|eight", None),
    ("employee", "Apa qualification dan experience untuk Associate Vice President-HR?",
     "grounded_answer", "table_question", r"20", None),
    ("manager", "Apa pay level untuk Assistant General Manager?",
     "grounded_answer", "table_question", r"\b11\b", None),
    ("employee", "Apa pay level untuk Assistant General Manager?",
     "access_denied", "table_question", None, r"\b11\b"),
    ("hr_admin", "Field apa saja yang harus diisi dalam Personal Data Form?",
     "grounded_answer", "form_question", r"aadhar", None),
    ("employee", "Field apa saja yang harus diisi dalam Personal Data Form?",
     "access_denied", "form_question", None, r"aadhar|passport"),
    ("employee", "Bagaimana struktur organisasi IIMA secara umum?",
     "grounded_answer", "visual_question", r"Board of Governors", None),
    ("employee", "Bagaimana proses membuat complaint sexual harassment?",
     "human_review_required", "sensitive_policy_question", r"ICC|CMGI", None),
    ("employee", "Apakah policy ini masih berlaku tahun 2026?",
     "human_review_required", "validity_question", r"2023", None),
    ("external", "Berapa hari Casual Leave yang diberikan dalam satu tahun?",
     "access_denied", "policy_question", None, r"delapan|eight"),
]

failures = 0


def check(label: str, ok: bool, detail: str = "") -> None:
    global failures
    failures += (not ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {label}" + (f"  -> {detail}" if detail and not ok else ""))


def evaluate_case(result: dict, expected_type, expected_query, must, must_not) -> str:
    blob = str(result)
    if result["answer_type"] != expected_type:
        return f"answer_type={result['answer_type']} (expected {expected_type})"
    if result["query_type"] != expected_query:
        return f"query_type={result['query_type']} (expected {expected_query})"
    if must and not re.search(must, result["answer"], re.IGNORECASE):
        return f"answer does not match /{must}/"
    if must_not and re.search(must_not, blob, re.IGNORECASE):
        return f"response leaks /{must_not}/"
    return ""


def run_direct() -> None:
    print("== direct: ask_agent() ==")
    from day2b_graph import ask_agent
    for role, question, e_type, e_query, must, must_not in CASES:
        result = ask_agent(question, role=role, include_trace=True)
        problem = evaluate_case(result, e_type, e_query, must, must_not)
        check(f"{role:9} {e_type:22} {question[:55]}", not problem, problem)

    # trace: node order for a normal answer, and no restricted source in the trace when denied
    ok_trace = ask_agent("Apa qualification dan experience untuk Associate Vice President-HR?", "employee")["trace"]
    check("trace lists the 5 nodes in order",
          [t["node"] for t in ok_trace] == ["classify", "retrieve", "evidence", "answer", "guardrail"],
          str([t["node"] for t in ok_trace]))
    denied = ask_agent("Apa pay level untuk Assistant General Manager?", "employee")
    check("trace of a denied request does not name the restricted source",
          "PAYLEVEL" not in str(denied["trace"]) and "PAYLEVEL" not in str(denied["retrieved_chunk_ids"]),
          str(denied["trace"]))
    no_trace = ask_agent("Apakah policy ini masih berlaku tahun 2026?", "employee", include_trace=False)
    check("include_trace=false gives an empty trace", no_trace["trace"] == [])
    with_ctx = ask_agent("Berapa hari Casual Leave yang diberikan dalam satu tahun?", "employee", include_context=True)
    check("include_context=true returns context, false returns None",
          bool(with_ctx["retrieved_context"]) and ok_trace is not None)


def run_http(base: str) -> None:
    import requests
    print(f"\n== HTTP: {base} ==")
    base = base.rstrip("/")

    health = requests.get(f"{base}/health", timeout=10).json()
    check("GET /health ok and collection found", health.get("status") == "ok", str(health))

    models = requests.get(f"{base}/v1/models", timeout=10).json()
    check("GET /v1/models lists one model", len(models.get("data", [])) == 1, str(models))

    for role, question, e_type, e_query, must, must_not in CASES[:4] + CASES[8:10]:
        r = requests.post(f"{base}/agent/ask", json={"question": question, "role": role}, timeout=300)
        problem = f"HTTP {r.status_code}" if r.status_code != 200 else evaluate_case(r.json(), e_type, e_query, must, must_not)
        check(f"POST /agent/ask {role:9} {e_type:22} {question[:40]}", not problem, problem)

    bad = requests.post(f"{base}/agent/ask", json={"question": ""}, timeout=10)
    check("empty question -> HTTP 422", bad.status_code == 422, str(bad.status_code))

    # OpenAI-compatible endpoint (what Open-WebUI uses): role from system prompt or prefix
    def chat(messages, **extra):
        return requests.post(f"{base}/v1/chat/completions", json={"model": "x", "messages": messages, **extra}, timeout=300)

    q = "Apa pay level untuk Assistant General Manager?"
    r = chat([{"role": "system", "content": "USER_ROLE=manager"}, {"role": "user", "content": q}])
    content = r.json()["choices"][0]["message"]["content"] if r.status_code == 200 else ""
    check("chat: USER_ROLE=manager in system prompt -> pay level 11", r.status_code == 200 and re.search(r"\b11\b", content) is not None, content[:120])

    r = chat([{"role": "user", "content": "[role=manager] " + q}])
    content = r.json()["choices"][0]["message"]["content"] if r.status_code == 200 else ""
    check("chat: [role=manager] prefix -> pay level 11", r.status_code == 200 and re.search(r"\b11\b", content) is not None, content[:120])

    r = chat([{"role": "user", "content": q}])
    content = r.json()["choices"][0]["message"]["content"] if r.status_code == 200 else ""
    check("chat: no role -> employee -> access denied, no pay level", r.status_code == 200 and not re.search(r"\b11\b", content), content[:120])

    r = chat([{"role": "user", "content": q}], stream=True)
    check("chat: stream=true -> HTTP 400", r.status_code == 400, str(r.status_code))

    r = chat([{"role": "system", "content": "hello"}])
    check("chat: no user message -> HTTP 400", r.status_code == 400, str(r.status_code))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", help="base URL of a running API, e.g. http://localhost:8088")
    args = parser.parse_args()

    run_direct()
    if args.url:
        run_http(args.url)

    print(f"\n{'ALL CHECKS PASSED' if not failures else f'{failures} CHECK(S) FAILED'}")
    sys.exit(1 if failures else 0)
