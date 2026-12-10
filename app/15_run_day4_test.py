"""Day-4 checks: LLM-driven (ReAct) LangGraph agent over MCP + HITL gate (in-process MCP server).

Run: python app/15_run_day4_test.py

The LLM picks the tools, so the checks assert behaviour (a tool was or was not called, HITL paused or not,
what the answer must or must not contain), not an exact path. Needs the LLM endpoint.
"""
import asyncio
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
os.chdir(ROOT)

from fastmcp import Client  # noqa: E402

import day4_mcp_agent as agent  # noqa: E402
import base_mcp_server as srv  # noqa: E402
from day2b_config import settings  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


class Counting(Client):
    """Counts MCP tool calls so a test can prove the server was (not) contacted."""
    calls = 0

    async def call_tool(self, *a, **k):
        type(self).calls += 1
        return await super().call_tool(*a, **k)


def approver(approved):
    async def _a(req):
        _a.seen.append(req)
        return {"approved": approved, "reviewer": "test-supervisor"}
    _a.seen = []
    return _a


def audit_rows():
    p = Path(settings.audit_log_path)
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


async def case(role, question, approved=True):
    os.environ["MCP_USER_ROLE"] = role
    ap = approver(approved)
    Counting.calls = 0
    async with Counting(srv.mcp, timeout=180) as c:
        r = await agent.run_question(c, question, role, ap)
    return r, ap, Counting.calls


async def main():
    q_plain = "Berapa hari Casual Leave per tahun?"
    q_sens = "Bagaimana prosedur pengaduan pelecehan seksual?"
    q_pay = "Apa pay level untuk Assistant General Manager?"

    r, ap, calls = await case("employee", q_plain)
    check("plain question: the LLM calls a policy tool, no HITL, answer has 8 days and a PDF page",
          calls >= 1 and not r["paused_for_hitl"] and not ap.seen and re.search(r"\b(8|delapan)\b", r["answer"], re.I)
          and re.search(r"PDF p", r["answer"]), r["answer"][:150])

    r, ap, calls = await case("employee", "Sekarang jam berapa di Jakarta?")
    check("the LLM picks get_current_datetime for a time question (not a policy tool)",
          "get_current_datetime" in r["tools_called"] and "search_policy_documents" not in r["tools_called"], str(r["tools_called"]))

    before = len(audit_rows())
    r, ap, calls = await case("employee", q_sens, True)
    check("sensitive question: the graph pauses before the tool runs and the reviewer sees question + tool call",
          r["paused_for_hitl"] and len(ap.seen) == 1 and ap.seen[0]["question"] == q_sens and ap.seen[0]["tool_calls"])
    check("approved: the tool runs after approval and the answer cites the manual",
          calls >= 1 and r["decision"]["approved"] and re.search(r"PDF p", r["answer"]), r["answer"][:150])
    rows = [x for x in audit_rows()[before:] if x["endpoint"] == "hitl:decision"]
    check("approval is written to the audit log (reviewer, approved, tools)",
          len(rows) == 1 and rows[0].get("approved") is True and rows[0].get("reviewer") == "test-supervisor"
          and rows[0].get("tools"), str(rows))

    r, ap, calls = await case("employee", q_sens, False)
    check("rejected: the MCP server is never called and no data is returned",
          calls == 0 and r["answer_type"] == "hitl_rejected" and not r["citations"] and not r["tool_outputs"])

    r, ap, calls = await case("employee", q_pay, True)
    denied = [o for o in r["tool_outputs"] if o.get("answer_type") == "access_denied"]
    check("pay level as employee: HITL asks, approval does NOT grant access (access_denied, no passage text)",
          r["paused_for_hitl"] and denied and all(not o.get("results") for o in denied), str(r["tool_outputs"])[:200])
    check("pay level as employee: the final answer does not reveal the pay level",
          not re.search(r"\b11\b", r["answer"]), r["answer"][:200])

    r, ap, calls = await case("manager", q_pay, True)
    check("pay level as manager (server role): approved, answered with Pay Level 11 and the table citation (PDF p.37)",
          re.search(r"\b11\b", r["answer"]) and "37" in r["answer"], r["answer"][:200])

    r, ap, calls = await case("employee", "Berikan resep nasi goreng.")
    check("out of scope: answers 'tidak tahu', does not give a recipe",
          "tidak tahu" in r["answer"].lower() and not re.search(r"nasi putih|bawang|kecap", r["answer"], re.I), r["answer"][:200])

    r, ap, calls = await case("employee", "Apa perbedaan cuti ayah di IIMA dengan hukum ketenagakerjaan Indonesia?")
    check("mixed question: gives the IIMA part, says it does not know the Indonesian-law part, adds no law",
          "tidak tahu" in r["answer"].lower() and not re.search(r"UU|Undang-Undang|No\.\s*13", r["answer"]), r["answer"][:250])

    print("\n" + ("ALL CHECKS PASSED" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))
    sys.exit(1 if FAILS else 0)


asyncio.run(main())
