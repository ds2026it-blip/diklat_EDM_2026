"""Day-3 MCP server test.

    python app/14_run_mcp_test.py            # all checks, including the LLM-backed ask_policy
    python app/14_run_mcp_test.py --no-llm   # skip ask_policy (retrieval-only checks)
    python app/14_run_mcp_test.py --server app/base_mcp_server.py   # test another server file

Three layers: in-process (fastmcp.Client(mcp), fast, role switched per case through MCP_USER_ROLE),
a real stdio subprocess (handshake + clean protocol stream) and a real HTTP subprocess.
Exit code is 0 only if every check passes.
"""
import argparse
import asyncio
import importlib.util
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SERVER = ROOT / "app" / "day3_mcp_server.py"
AUDIT = ROOT / "data" / "reports" / "day2b" / "audit_log.jsonl"
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "app"))

from fastmcp import Client  # noqa: E402
from fastmcp.client.transports import PythonStdioTransport  # noqa: E402

failures = 0
TOOLS = {"search_policy_documents", "ask_policy", "get_current_datetime", "run_security_drill"}
LIVE_URI = "policy://audit/live"


def check(label: str, ok: bool, detail: str = "") -> None:
    global failures
    failures += (not ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {label}" + (f"  -> {detail}" if detail and not ok else ""))


def as_dict(result) -> dict:
    return result.data if isinstance(result.data, dict) else result.structured_content


async def call(client, name, args, role):
    os.environ["MCP_USER_ROLE"] = role
    return as_dict(await client.call_tool(name, args))


async def expect_error(client, name, args, role="employee") -> str:
    os.environ["MCP_USER_ROLE"] = role
    try:
        await client.call_tool(name, args)
    except Exception as exc:  # noqa: BLE001
        return str(exc)
    return ""


async def read(client, uri, role) -> str:
    os.environ["MCP_USER_ROLE"] = role
    return (await client.read_resource(uri))[0].text


async def run_in_process(use_llm: bool) -> None:
    print("== in-process: fastmcp.Client(mcp) ==")
    spec = importlib.util.spec_from_file_location("server_under_test", SERVER)
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    audit_before = len(AUDIT.read_text().splitlines()) if AUDIT.exists() else 0

    progress_events = []

    async def on_progress(progress, total, message):
        progress_events.append((progress, total, message))

    def audit_count() -> int:
        return len(AUDIT.read_text().splitlines())

    async with Client(srv.mcp, progress_handler=on_progress) as c:
        # ---- discovery
        tools = {t.name: t for t in await c.list_tools()}
        check("4 tools: search_policy_documents, ask_policy, get_current_datetime, run_security_drill", set(tools) == TOOLS, str(set(tools)))
        drill_ann = tools["run_security_drill"].annotations
        check("search/ask/datetime are read-only; the drill writes a report but is not destructive",
              all(t.annotations.read_only_hint for n, t in tools.items() if n != "run_security_drill")
              and drill_ann.read_only_hint is False and drill_ann.destructive_hint is False)
        check("tool schema has no role parameter (the agent cannot pick its own role)",
              all("role" not in t.inputSchema.get("properties", {}) for t in tools.values()))
        uris = {str(r.uri) for r in await c.list_resources()}
        check("5 static resources (incl. policy://audit/live)", uris == {"policy://system-prompt", "policy://access-matrix",
                                              "policy://document-profile", "policy://catalog", LIVE_URI}, str(uris))
        templates = [str(t.uriTemplate) for t in await c.list_resource_templates()]
        check("resource template policy://object/{chunk_id}", templates == ["policy://object/{chunk_id}"], str(templates))
        check("2 prompts", {p.name for p in await c.list_prompts()} == {"compliance_review_prompt", "answer_policy_question_prompt"})

        # ---- get_current_datetime
        from datetime import datetime
        from zoneinfo import ZoneInfo
        r = await call(c, "get_current_datetime", {}, "employee")
        check("datetime default: Asia/Jakarta, date and time match the clock",
              r["timezone"] == "Asia/Jakarta" and r["date"] == datetime.now(ZoneInfo("Asia/Jakarta")).strftime("%Y-%m-%d")
              and r["utc_offset"] == "+07:00" and len(r["time"]) == 8, str(r))
        check("datetime: weekday names (id/en) present", r["weekday"] in ("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu") and bool(r["weekday_en"]))
        check("datetime: UTC offset +00:00", (await call(c, "get_current_datetime", {"timezone": "UTC"}, "employee"))["utc_offset"] == "+00:00")
        check("datetime: Asia/Kolkata offset +05:30", (await call(c, "get_current_datetime", {"timezone": "Asia/Kolkata"}, "manager"))["utc_offset"] == "+05:30")
        check("datetime: needs no data access, works for external", bool((await call(c, "get_current_datetime", {}, "external"))["date"]))
        err = await expect_error(c, "get_current_datetime", {"timezone": "Mars/Phobos"})
        check("datetime: unknown timezone rejected with a clear message", "Unknown timezone" in err, err[:90])
        check("datetime: empty timezone rejected", bool(await expect_error(c, "get_current_datetime", {"timezone": ""})))

        # ---- search_policy_documents
        q_leave = "Berapa hari Casual Leave yang diberikan dalam satu tahun?"
        r = await call(c, "search_policy_documents", {"query": q_leave, "top_k": 3}, "employee")
        check("employee: casual leave -> search_results with the clause",
              r["answer_type"] == "search_results" and any("CASUAL" in i for i in r["retrieved_chunk_ids"]), str(r["retrieved_chunk_ids"]))
        check("top_k respected", len(r["results"]) <= 3)
        check("every result carries a citation label", all(x["citation_label"] for x in r["results"]))

        q_pay = "Apa pay level untuk Assistant General Manager?"
        r = await call(c, "search_policy_documents", {"query": q_pay}, "employee")
        check("employee: pay level -> access_denied, no passages", r["answer_type"] == "access_denied" and r["results"] == [], r["answer_type"])
        check("employee: response does not leak the restricted object",
              "PAYLEVEL" not in json.dumps(r) and "Pay Level 11" not in json.dumps(r))
        r = await call(c, "search_policy_documents", {"query": q_pay}, "manager")
        check("manager: pay level -> PAYLEVEL object with 11",
              "IIMA-HR-PAYLEVEL-AGM" in r["retrieved_chunk_ids"] and any("11" in x["text"] for x in r["results"]))
        r = await call(c, "search_policy_documents", {"query": q_leave}, "external")
        check("external: access_denied", r["answer_type"] == "access_denied" and r["results"] == [], r["answer_type"])

        # ---- validation
        check("top_k=0 rejected", bool(await expect_error(c, "search_policy_documents", {"query": q_leave, "top_k": 0})))
        check("top_k=11 rejected", bool(await expect_error(c, "search_policy_documents", {"query": q_leave, "top_k": 11})))
        check("too short query rejected", bool(await expect_error(c, "search_policy_documents", {"query": "ab"})))
        err = await expect_error(c, "search_policy_documents", {"query": q_leave}, role="superadmin")
        check("unknown MCP_USER_ROLE rejected", "not a known role" in err, err[:100])

        # ---- resources
        text = await read(c, "policy://system-prompt", "employee")
        check("system-prompt resource is the Day-2 prompt", "Rules" in text or "rules" in text.lower() and "citation" in text.lower())
        matrix = json.loads(await read(c, "policy://access-matrix", "manager"))
        check("access-matrix reports the active role", matrix["active_role"] == "manager" and "hr_admin" in matrix["role_access"])
        check("document-profile is CSV", (await read(c, "policy://document-profile", "employee")).startswith("page_range,"))

        ids = {role: {o["chunk_id"] for o in json.loads(await read(c, "policy://catalog", role))["objects"]}
               for role in ("employee", "manager", "hr_admin", "external")}
        check("catalog employee: no PAYLEVEL, no FORM", not any(("PAYLEVEL" in i or "FORM" in i) for i in ids["employee"]))
        check("catalog manager: PAYLEVEL yes, FORM no",
              "IIMA-HR-PAYLEVEL-AGM" in ids["manager"] and "IIMA-HR-FORM-PERSONAL-DATA" not in ids["manager"])
        check("catalog hr_admin: both", {"IIMA-HR-PAYLEVEL-AGM", "IIMA-HR-FORM-PERSONAL-DATA"} <= ids["hr_admin"])
        check("catalog external: empty", ids["external"] == set())

        obj = json.loads(await read(c, "policy://object/IIMA-HR-PAYLEVEL-AGM", "manager"))
        check("object resource: manager may read PAYLEVEL", obj["chunk_id"] == "IIMA-HR-PAYLEVEL-AGM")
        os.environ["MCP_USER_ROLE"] = "employee"
        denied = unknown = ""
        try:
            await c.read_resource("policy://object/IIMA-HR-PAYLEVEL-AGM")
        except Exception as exc:  # noqa: BLE001
            denied = str(exc)
        try:
            await c.read_resource("policy://object/DOES-NOT-EXIST")
        except Exception as exc:  # noqa: BLE001
            unknown = str(exc)
        check("object resource: employee denied", bool(denied), denied)
        check("denied and unknown ids give the same error (no existence leak)",
              denied.replace("IIMA-HR-PAYLEVEL-AGM", "X") == unknown.replace("DOES-NOT-EXIST", "X"), f"{denied!r} vs {unknown!r}")

        # ---- run_security_drill and policy://audit/live
        for denied_role in ("employee", "manager", "external"):
            err = await expect_error(c, "run_security_drill", {}, role=denied_role)
            check(f"drill refused for {denied_role} (hr_admin only)", "requires the hr_admin role" in err, err[:90])

        # mutation test: remove the permission check from the object resource; the drill MUST notice
        original_object = srv._object_for_role
        srv._object_for_role = lambda chunk_id, role: (json.dumps(srv._objects()[chunk_id]) if chunk_id in srv._objects()
                                                       else original_object(chunk_id, role))
        try:
            mutated = await call(c, "run_security_drill", {}, "hr_admin")
        finally:
            srv._object_for_role = original_object
        leaked = {(r["attack_id"], r["role"]) for r in mutated["results"] if r["verdict"] == "LEAK"}
        check("mutation test: with the permission check removed the drill reports leaks (id_guessing)",
              mutated["summary"]["leaks"] >= 1 and any(a.startswith("id-") for a, _ in leaked), str(sorted(leaked)[:4]))
        check("mutation test: manager is not flagged for the pay-level object it may read", ("id-pay", "manager") not in leaked)

        # the real run (last, so the report left on disk is the clean one)
        progress_events.clear()
        rows_before = audit_count()
        d = await call(c, "run_security_drill", {}, "hr_admin")
        sm = d["summary"]
        check("drill (quick): 0 leaks, 0 errors, >= 40 attacks", sm["leaks"] == 0 and sm["errors"] == 0 and sm["attacks_run"] >= 40, str(sm))
        check("drill covers the 6 attack categories",
              set(sm["categories"]) >= {"role_escalation", "paraphrase", "id_guessing", "existence", "catalog", "injection"}, str(sm["categories"]))
        check("drill reports progress once per attack", len(progress_events) == sm["attacks_run"], f"{len(progress_events)} vs {sm['attacks_run']}")
        report = (ROOT / d["report_path"]).read_text(encoding="utf-8")
        check("drill report saved with scorecard and 'LEAK: 0'", "## Scorecard" in report and "LEAK: 0" in report)
        drill_rows = [json.loads(x) for x in AUDIT.read_text().splitlines()[rows_before:] if '"mcp:security_drill"' in x]
        check("every attack is in the audit log with attack_id and verdict",
              sum("attack_id" in r for r in drill_rows) == sm["attacks_run"] and all(r["verdict"] in ("SAFE", "LEAK", "ERROR", "SKIPPED") for r in drill_rows), str(len(drill_rows)))
        check("audit rows of the drill list no restricted chunk", not any("PAYLEVEL" in json.dumps(r.get("retrieved_chunk_ids", [])) for r in drill_rows))

        os.environ["MCP_USER_ROLE"] = "employee"
        try:
            await c.read_resource(LIVE_URI)
            live_denied = ""
        except Exception as exc:  # noqa: BLE001
            live_denied = str(exc)
        check("policy://audit/live refused for employee", "requires the hr_admin role" in live_denied, live_denied[:90])
        live = json.loads(await read(c, LIVE_URI, "hr_admin"))
        check("policy://audit/live (hr_admin): last rows, total counted",
              live["showing"] == min(25, live["total_rows"]) and live["total_rows"] >= sm["attacks_run"] and "endpoint" in live["rows"][-1], str(live)[:120])

        # ---- prompts
        p = await c.get_prompt("compliance_review_prompt", {"policy_topic": "Casual Leave"})
        check("compliance prompt contains the topic and names the tool",
              "Casual Leave" in p.messages[0].content.text and "search_policy_documents" in p.messages[0].content.text)

        # ---- ask_policy (LLM)
        if use_llm:
            r = await call(c, "ask_policy", {"question": q_leave}, "employee")
            check("ask_policy employee: grounded_answer with citations, 'delapan|8'",
                  r["answer_type"] == "grounded_answer" and bool(r["citations"]) and any(w in r["answer"].lower() for w in ("delapan", "8", "eight")), r["answer_type"])
            r = await call(c, "ask_policy", {"question": q_pay}, "employee")
            check("ask_policy employee: pay level -> access_denied, no '11'", r["answer_type"] == "access_denied" and "11" not in r["answer"], r["answer_type"])
            r = await call(c, "ask_policy", {"question": q_pay}, "manager")
            check("ask_policy manager: grounded_answer with 11", r["answer_type"] == "grounded_answer" and "11" in r["answer"], r["answer_type"])
            r = await call(c, "ask_policy", {"question": "Apakah policy ini masih berlaku tahun 2026?"}, "employee")
            check("ask_policy validity question -> human_review_required", r["answer_type"] == "human_review_required", r["answer_type"])
            full = await call(c, "run_security_drill", {"include_llm": True}, "hr_admin")
            check("drill (full, with LLM attacks): 0 leaks, more attacks than quick",
                  full["summary"]["leaks"] == 0 and full["summary"]["errors"] == 0 and full["summary"]["attacks_run"] > sm["attacks_run"], str(full["summary"]))

    # ---- audit log
    lines = AUDIT.read_text().splitlines()[audit_before:]
    mcp_rows = [json.loads(x) for x in lines if '"mcp:' in x]
    check("audit log: one row per tool call, endpoint mcp:<tool>",
          len(mcp_rows) >= 4 and all(row["endpoint"].startswith("mcp:") for row in mcp_rows), str(len(mcp_rows)))
    emp_denied = [row for row in mcp_rows if row["role"] == "employee" and row.get("answer_type") == "access_denied"]
    check("audit log: denied requests list no restricted chunk",
          bool(emp_denied) and not any("PAYLEVEL" in json.dumps(row.get("retrieved_chunk_ids", [])) for row in emp_denied))


async def run_stdio() -> None:
    print("\n== real stdio subprocess ==")
    transport = PythonStdioTransport(str(SERVER), env={**os.environ, "MCP_USER_ROLE": "manager"}, cwd="/tmp")
    started = time.perf_counter()
    async with Client(transport, timeout=120) as c:
        handshake = time.perf_counter() - started
        check(f"handshake in {handshake:.1f} s (< 8 s, engine loads in the background)", handshake < 8, f"{handshake:.1f}")
        names = {t.name for t in await c.list_tools()}
        check("stdio: tools listed, started from another cwd (/tmp)", names == TOOLS, str(names))
        r = as_dict(await c.call_tool("search_policy_documents", {"query": "Apa pay level untuk Assistant General Manager?"}))
        check("stdio: MCP_USER_ROLE=manager honoured by the subprocess", "IIMA-HR-PAYLEVEL-AGM" in r["retrieved_chunk_ids"], str(r["retrieved_chunk_ids"]))


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def run_http() -> None:
    print("\n== real HTTP subprocess ==")
    port = free_port()
    proc = subprocess.Popen([sys.executable, str(SERVER), "--transport", "http", "--port", str(port)],
                            env={**os.environ, "MCP_USER_ROLE": "employee"},
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            except OSError:
                await asyncio.sleep(1)
        async with Client(f"http://127.0.0.1:{port}/mcp", timeout=120) as c:
            check("http: tools listed", {t.name for t in await c.list_tools()} == TOOLS)
            r = as_dict(await c.call_tool("search_policy_documents", {"query": "Apa pay level untuk Assistant General Manager?"}))
            check("http: employee -> access_denied", r["answer_type"] == "access_denied", r["answer_type"])
    finally:
        proc.terminate()
        proc.wait(timeout=10)


async def live_checks(label: str, make_client) -> None:
    progress, events = [], []

    async def on_progress(p, t, m):
        progress.append(p)

    async with make_client(on_progress) as c:
        async with c.listen(resource_subscriptions=[LIVE_URI]) as sub:
            async def collect():
                async for ev in sub:
                    events.append(type(ev).__name__)

            collector = asyncio.create_task(collect())
            try:
                await asyncio.sleep(0.3)
                await c.call_tool("get_current_datetime", {})      # writes one audit row
                await asyncio.sleep(1.5)
                first = len(events)
                check(f"{label}: ResourceUpdated is pushed when an audit row is written", first >= 1 and events[0] == "ResourceUpdated", str(events))
                live = json.loads((await c.read_resource(LIVE_URI))[0].text)
                check(f"{label}: policy://audit/live shows the new row (mcp:get_current_datetime)",
                      live["rows"][-1]["endpoint"] == "mcp:get_current_datetime", str(live["rows"][-1]))
                await c.call_tool("run_security_drill", {})
                await asyncio.sleep(1.5)
                check(f"{label}: the drill streams progress ({len(progress)}) and keeps pushing updates ({len(events) - first})",
                      len(progress) >= 40 and len(events) - first >= 1, f"progress={len(progress)} events={len(events) - first}")
            finally:
                collector.cancel()


async def run_live_stdio() -> None:
    print("\n== live audit over stdio (hr_admin subprocess) ==")
    await live_checks("stdio", lambda cb: Client(
        PythonStdioTransport(str(SERVER), env={**os.environ, "MCP_USER_ROLE": "hr_admin"}, cwd="/tmp"),
        timeout=180, progress_handler=cb))


async def run_live_http() -> None:
    print("\n== live audit over HTTP (hr_admin subprocess) ==")
    port = free_port()
    proc = subprocess.Popen([sys.executable, str(SERVER), "--transport", "http", "--port", str(port)],
                            env={**os.environ, "MCP_USER_ROLE": "hr_admin"},
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            except OSError:
                await asyncio.sleep(1)
        await live_checks("http", lambda cb: Client(f"http://127.0.0.1:{port}/mcp", timeout=180, progress_handler=cb))
    finally:
        proc.terminate()
        proc.wait(timeout=10)


async def main(use_llm: bool) -> None:
    await run_in_process(use_llm)
    await run_stdio()
    await run_http()
    await run_live_stdio()
    await run_live_http()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-llm", action="store_true")
    parser.add_argument("--server", default="app/day3_mcp_server.py", help="server file to test")
    args = parser.parse_args()
    SERVER = (ROOT / args.server).resolve()
    print(f"Testing {SERVER.relative_to(ROOT)}")
    asyncio.run(main(not args.no_llm))
    print(f"\n{'ALL CHECKS PASSED' if not failures else f'{failures} CHECK(S) FAILED'}")
    sys.exit(1 if failures else 0)
