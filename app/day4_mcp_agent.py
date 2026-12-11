"""Day-4: a LangGraph ReAct agent that is an MCP *client* of the Day-3 server, with a human-in-the-loop gate.

    agent (LLM chooses a tool or answers) --(tool call)--> hitl_gate --(approved / not sensitive)--> mcp_tools --> agent
                |                                              |
                '--(final answer)--> END                       '--(rejected)--> END   (the MCP server is never called)

* The LLM (Day-1 vLLM endpoint) decides WHICH MCP tool to call and with what arguments (OpenAI tool calling).
* Before any tool call runs, `hitl_gate` checks the question and the tool arguments with the Day-2 classifier
  (plus pay/salary terms). A sensitive call stops the graph with LangGraph `interrupt()`; a human approves or
  rejects, and only then does the tool run.
* HITL is a review gate, NOT authorisation. The role is fixed by the MCP server process, so an approved
  question from an `employee` server still gets `access_denied` for restricted sources.
* The tool results and the system prompt keep the answer inside the RAG context ("Saya tidak tahu" otherwise).

Run:  python app/day4_mcp_agent.py "Bagaimana prosedur pengaduan pelecehan seksual?" --role employee
"""
import argparse
import asyncio
import json
import operator
import os
import re
import sys
import uuid
from pathlib import Path
from typing import Annotated, Any, Awaitable, Callable, Dict, List, Optional, TypedDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "app"))
os.chdir(PROJECT_ROOT)  # the Day-2 helpers use project-relative paths

from fastmcp import Client  # noqa: E402
from fastmcp.client.transports import PythonStdioTransport  # noqa: E402
from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402
from langgraph.graph import END, START, StateGraph  # noqa: E402
from langgraph.types import Command, interrupt  # noqa: E402

from day2b_audit import write_audit_log  # noqa: E402
from llm_utils import LLM_MAX_TOKENS, LLM_MODEL, llm  # noqa: E402
from query_classifier import classify_query  # noqa: E402

SERVER_FILE = PROJECT_ROOT / "app" / "base_mcp_server.py"
PROMPT_FILE = PROJECT_ROOT / "prompts" / "openwebui_system_prompt.txt"  # same grounding rules as the chat UI
# run_security_drill is hr_admin-only and heavy: an agent has no business calling it on its own.
ALLOWED_TOOLS = ("search_policy_documents", "ask_policy", "get_current_datetime")
MAX_STEPS = 5   # LLM calls per question

# Topics the classifier does not mark as sensitive but that HR wants a human to look at.
EXTRA_SENSITIVE = [r"\bpay level\b", r"\bgaji\b", r"\bsalary\b", r"\bremunerasi\b"]
EXTRA_SYSTEM = (
    "\n\nUntuk tanggal atau waktu saat ini, gunakan tool get_current_datetime."
    "\n\nPertanyaan luas atau berisi beberapa hal: jangan satu kueri 1-2 kata. Panggil tool beberapa kali dengan kueri "
    "Inggris yang spesifik (3-6 kata, mis. \"pay matrix levels scales of pay\", \"organizational structure chart\"), "
    "satu kueri per sub-topik, lalu gabungkan jawabannya. Jika hasil berupa deretan angka tanpa judul, cari ringkasan/"
    "header tabelnya dengan kueri lain sebelum menyimpulkan."
)


class AgentState(TypedDict, total=False):
    question: str
    user_role: str            # label for audit only; the real role is the MCP server's
    messages: Annotated[List[Dict[str, Any]], operator.add]   # OpenAI-format chat history
    steps: int
    needs_hitl: bool
    hitl_reason: str
    decision: Dict[str, Any]
    result: Dict[str, Any]    # set only when the run ends early (rejection, step limit)
    trace: Annotated[List[str], operator.add]


def _clean(text: str) -> str:
    return re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()


def agent(state: AgentState, config) -> Dict[str, Any]:
    """The LLM sees the question, the tool results so far and the MCP tool list, and picks the next move."""
    tools = config["configurable"]["tools"]
    system = PROMPT_FILE.read_text(encoding="utf-8") + EXTRA_SYSTEM
    resp = llm.chat.completions.create(
        model=LLM_MODEL, temperature=0.1, max_tokens=LLM_MAX_TOKENS, tools=tools,
        messages=[{"role": "system", "content": system}, *state["messages"]])
    choice = resp.choices[0]
    msg = choice.message
    content = _clean(msg.content or "")
    if not content and not msg.tool_calls and choice.finish_reason == "stop":
        content = _clean(getattr(msg, "reasoning", None) or getattr(msg, "reasoning_content", None) or "")
    out: Dict[str, Any] = {"steps": state.get("steps", 0) + 1}
    if msg.tool_calls:
        calls = [{"id": tc.id, "type": "function",
                  "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                 for tc in msg.tool_calls]
        out["messages"] = [{"role": "assistant", "content": content, "tool_calls": calls}]
        out["trace"] = ["agent: LLM calls " + ", ".join(f"{c['function']['name']}({c['function']['arguments']})" for c in calls)]
    else:
        out["messages"] = [{"role": "assistant", "content": content}]
        out["trace"] = ["agent: LLM gives the final answer"]
    return out


def _pending_calls(state: AgentState) -> List[Dict[str, Any]]:
    return state["messages"][-1].get("tool_calls") or []


def hitl_gate(state: AgentState) -> Dict[str, Any]:
    """Checks the pending tool calls. If sensitive, stops the graph; on resume `interrupt()` returns the decision.

    Everything before `interrupt()` runs again on resume, so it must not have side effects.
    """
    calls = _pending_calls(state)
    text = state["question"] + " " + " ".join(c["function"]["arguments"] for c in calls)
    c = classify_query(text)
    extra = any(re.search(p, text.lower()) for p in EXTRA_SENSITIVE)
    if not (c["requires_human_review"] or extra):
        return {"needs_hitl": False, "trace": ["hitl_gate: not sensitive, tool call goes ahead"]}

    reason = "sensitive_policy_question" if c["requires_human_review"] else "pay/salary topic"
    decision = interrupt({"question": state["question"], "reason": reason,
                          "tool_calls": [{"name": x["function"]["name"], "arguments": x["function"]["arguments"]} for x in calls]})
    approved = bool(decision.get("approved"))
    reviewer = str(decision.get("reviewer", "unknown"))
    write_audit_log("hitl:decision", state["user_role"], state["question"],
                    extra={"approved": approved, "reviewer": reviewer, "reason": reason,
                           "note": str(decision.get("note", "")),
                           "tools": [x["function"]["name"] for x in calls]})
    update: Dict[str, Any] = {"needs_hitl": True, "hitl_reason": reason,
                              "decision": {"approved": approved, "reviewer": reviewer},
                              "trace": [f"hitl_gate: sensitive ({reason}), {'approved' if approved else 'rejected'} by {reviewer}"]}
    if not approved:
        update["result"] = {
            "answer": "Permintaan ini memerlukan persetujuan supervisor dan ditolak. "
                      "Tidak ada data yang diambil dari sistem kebijakan.",
            "answer_type": "hitl_rejected", "citations": []}
    return update


async def mcp_tools(state: AgentState, config) -> Dict[str, Any]:
    client: Client = config["configurable"]["mcp"]
    tool_msgs, notes = [], []
    for call in _pending_calls(state):
        name = call["function"]["name"]
        try:
            args = json.loads(call["function"]["arguments"] or "{}")
            res = await client.call_tool(name, args)
            payload = res.data if res.data is not None else res.structured_content
            body = json.dumps(payload, ensure_ascii=False)
            note = f"mcp_tools: {name} -> {(payload or {}).get('answer_type', 'ok') if isinstance(payload, dict) else 'ok'}"
        except Exception as exc:  # noqa: BLE001 - the LLM should see the error and answer honestly
            body = json.dumps({"error": f"{type(exc).__name__}: {exc}"})
            note = f"mcp_tools: {name} -> error"
        tool_msgs.append({"role": "tool", "tool_call_id": call["id"], "content": body})
        notes.append(note)
    return {"messages": tool_msgs, "trace": notes}


def route_after_agent(state: AgentState) -> str:
    if not _pending_calls(state):
        return "end"
    if state.get("steps", 0) >= MAX_STEPS:
        return "limit"
    return "hitl_gate"


def route_after_hitl(state: AgentState) -> str:
    return "end" if state.get("result") else "mcp_tools"


def step_limit(state: AgentState) -> Dict[str, Any]:
    return {"result": {"answer": "Saya tidak tahu: agent berhenti karena melebihi batas langkah.",
                       "answer_type": "step_limit", "citations": []},
            "trace": ["agent: step limit reached"]}


def build_graph():
    g = StateGraph(AgentState)
    g.add_node("agent", agent)
    g.add_node("hitl_gate", hitl_gate)
    g.add_node("mcp_tools", mcp_tools)
    g.add_node("step_limit", step_limit)
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", route_after_agent, {"hitl_gate": "hitl_gate", "limit": "step_limit", "end": END})
    g.add_conditional_edges("hitl_gate", route_after_hitl, {"mcp_tools": "mcp_tools", "end": END})
    g.add_edge("mcp_tools", "agent")
    g.add_edge("step_limit", END)
    return g.compile(checkpointer=InMemorySaver())


Approver = Callable[[Dict[str, Any]], Awaitable[Dict[str, Any]]]


async def openai_tools(client: Client) -> List[Dict[str, Any]]:
    """The MCP tool list in the OpenAI function-calling format."""
    return [{"type": "function", "function": {"name": t.name, "description": t.description or "",
                                              "parameters": t.input_schema}}
            for t in await client.list_tools() if t.name in ALLOWED_TOOLS]


def _tool_outputs(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    outs = []
    for m in messages:
        if m.get("role") == "tool":
            try:
                outs.append(json.loads(m["content"]))
            except (ValueError, TypeError):
                pass
    return outs


async def run_question(client: Client, question: str, role: str, approver: Approver) -> Dict[str, Any]:
    """Drive the graph; whenever it stops at the HITL gate, ask `approver` and resume."""
    graph = build_graph()
    cfg = {"configurable": {"thread_id": str(uuid.uuid4()), "mcp": client, "tools": await openai_tools(client)}}
    out = await graph.ainvoke({"question": question, "user_role": role, "steps": 0, "trace": [],
                               "messages": [{"role": "user", "content": question}]}, cfg)
    paused = False
    while out.get("__interrupt__"):
        paused = True
        decision = await approver(out["__interrupt__"][0].value)
        out = await graph.ainvoke(Command(resume=decision), cfg)

    outs = _tool_outputs(out["messages"])
    tool_names = [c["function"]["name"] for m in out["messages"] for c in (m.get("tool_calls") or [])]
    result = out.get("result") or {
        "answer": out["messages"][-1].get("content", ""),
        "answer_type": (outs[-1].get("answer_type") if outs and isinstance(outs[-1], dict) else None) or "llm_answer",
        "citations": [c for o in outs if isinstance(o, dict) for c in (o.get("citations") or [])],
    }
    return {**result, "paused_for_hitl": paused, "decision": out.get("decision"), "trace": out["trace"],
            "tools_called": tool_names, "tool_outputs": outs}


def make_transport(role: str, server_url: Optional[str]):
    if server_url:
        return server_url
    return PythonStdioTransport(str(SERVER_FILE), env={**os.environ, "MCP_USER_ROLE": role}, cwd=str(PROJECT_ROOT))


async def _cli_approver(req: Dict[str, Any]) -> Dict[str, Any]:
    calls = ", ".join(f"{c['name']}({c['arguments']})" for c in req["tool_calls"])
    print(f"\n[HITL] Kueri sensitif ({req['reason']}): {req['question']!r}\n       Tool yang akan dipanggil: {calls}",
          file=sys.stderr)
    ans = await asyncio.to_thread(input, "Setujui? [y/N] ")
    return {"approved": ans.strip().lower() in ("y", "ya", "yes"), "reviewer": "cli-supervisor"}


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("question")
    p.add_argument("--role", default="employee", help="role of the stdio MCP server this client launches")
    p.add_argument("--server-url", help="use a running HTTP server instead, e.g. http://127.0.0.1:8090/mcp")
    p.add_argument("--auto", choices=["approve", "reject"], help="answer the HITL prompt without asking")
    a = p.parse_args()

    async def approver(req):
        if a.auto:
            return {"approved": a.auto == "approve", "reviewer": f"auto-{a.auto}"}
        return await _cli_approver(req)

    async with Client(make_transport(a.role, a.server_url), timeout=180) as client:
        r = await run_question(client, a.question, a.role, approver)
    print("\n".join(r["trace"]))
    print(f"\n[{r.get('answer_type')}] {r.get('answer')}")


if __name__ == "__main__":
    asyncio.run(main())
