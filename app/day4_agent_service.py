"""Layanan kecil di host: menjalankan agent Day-4 (LangGraph + HITL) untuk Open WebUI Pipe.

Open WebUI (di Docker) tidak punya langgraph/fastmcp, jadi Pipe hanya meneruskan chat ke sini.
HITL lewat chat: saat graph berhenti di hitl_gate, layanan membalas "Setujui? ya/tidak";
pesan chat berikutnya ("ya"/"tidak") menjadi keputusan dan graph dilanjutkan.

Run:  .venv/bin/python app/day4_agent_service.py          (default 172.17.0.1:8091, MCP di 172.17.0.1:8090/mcp)
"""
import argparse
import asyncio
import os
import time
import uuid
from collections import deque
from typing import Any, Deque, Dict

import uvicorn
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastmcp import Client
from pydantic import BaseModel

from day4_mcp_agent import run_question

MCP_URL = os.getenv("DAY4_MCP_URL", "http://172.17.0.1:8090/mcp")
ROLE = os.getenv("DAY4_ROLE", "employee")       # label audit; role sebenarnya ditentukan server MCP
APPROVE_WORDS = ("ya", "y", "yes", "setuju", "setujui")
REJECT_WORDS = ("tidak", "tdk", "no", "n", "tolak")
HITL_MODE = os.getenv("DAY4_HITL", "chat")      # "chat": balas ya/tidak di Open WebUI; "terminal": jawab di terminal layanan;
                                                 # "queue": antrean untuk konsol reviewer (app/hitl_console.py)
HITL_TIMEOUT = 600                               # detik; lewat ini dianggap ditolak
QUEUE_TIMEOUT = 240                              # mode queue; lebih pendek dari batas tunggu Pipe (300 detik)

app = FastAPI()
sessions: Dict[str, Dict[str, Any]] = {}         # chat_id -> {task, future, prompt}
pending: Dict[str, Dict[str, Any]] = {}          # mode queue: id -> permintaan yang menunggu reviewer
history: Deque[Dict[str, Any]] = deque(maxlen=50)


class DecisionIn(BaseModel):
    approved: bool
    reviewer: str = "console-reviewer"
    note: str = ""


async def _queue_approver(chat_id: str, req: Dict[str, Any]) -> Dict[str, Any]:
    """Menaruh permintaan di antrean dan menunggu konsol reviewer memutuskan (atau waktu habis -> tolak)."""
    rid = uuid.uuid4().hex[:8]
    now = time.time()
    entry = {"id": rid, "chat_id": chat_id, "role": ROLE, "question": req["question"], "reason": req["reason"],
             "tool_calls": req["tool_calls"], "created_at": now, "expires_at": now + QUEUE_TIMEOUT,
             "future": asyncio.get_running_loop().create_future()}
    pending[rid] = entry
    try:
        decision = await asyncio.wait_for(entry["future"], QUEUE_TIMEOUT)
    except asyncio.TimeoutError:
        decision = {"approved": False, "reviewer": "timeout", "note": "waktu habis"}
    finally:
        pending.pop(rid, None)
    history.appendleft({"id": rid, "decided_at": time.time(), "question": req["question"], "reason": req["reason"],
                        "approved": decision["approved"], "reviewer": decision["reviewer"],
                        "note": decision.get("note", ""), "timeout": decision["reviewer"] == "timeout"})
    return decision


def _public(e: Dict[str, Any]) -> Dict[str, Any]:
    d = {k: v for k, v in e.items() if k != "future"}
    d["remaining"] = max(0.0, e["expires_at"] - time.time())
    return d


@app.get("/")
async def root():
    return RedirectResponse("/ui/chat.html")


@app.get("/info")
async def info():
    return {"role_label": ROLE, "hitl_mode": HITL_MODE, "mcp_url": MCP_URL}


@app.get("/hitl/pending")
async def hitl_pending():
    return [_public(e) for e in sorted(pending.values(), key=lambda e: e["created_at"])]


@app.get("/hitl/history")
async def hitl_history():
    return list(history)


@app.post("/hitl/{rid}/decision")
async def hitl_decision(rid: str, body: DecisionIn):
    e = pending.get(rid)
    if not e or e["future"].done():
        raise HTTPException(status_code=409, detail="permintaan sudah tidak aktif")
    e["future"].set_result({"approved": body.approved, "reviewer": body.reviewer, "note": body.note})
    return {"ok": True}


class ChatIn(BaseModel):
    chat_id: str
    message: str


async def _run(chat_id: str, question: str) -> Dict[str, Any]:
    s = sessions[chat_id]

    async def approver(req):
        calls = ", ".join(f"{c['name']}({c['arguments']})" for c in req["tool_calls"])
        if HITL_MODE == "queue":      # konsol reviewer terpisah mengambil antrean lewat /hitl/*
            return await _queue_approver(chat_id, req)
        if HITL_MODE == "terminal":   # chat Open WebUI menunggu sampai keputusan diketik di terminal ini
            print(f"\n[HITL] Pertanyaan dari Open WebUI: {req['question']!r}\n       Sensitif ({req['reason']}). Tool: {calls}", flush=True)
            ans = await asyncio.to_thread(input, "Setujui? [y/N] ")
            return {"approved": ans.strip().lower() in APPROVE_WORDS, "reviewer": "terminal-supervisor"}
        s["prompt"] = (f"**[HITL] Pertanyaan sensitif** ({req['reason']}).\n"
                       f"Tool yang akan dipanggil: `{calls}`\n\nSetujui? Balas **ya** atau **tidak**.")
        s["future"] = asyncio.get_running_loop().create_future()
        s["paused"].set()
        try:
            ok = await asyncio.wait_for(s["future"], HITL_TIMEOUT)
        except asyncio.TimeoutError:
            ok = False
        return {"approved": ok, "reviewer": "openwebui-user"}

    async with Client(MCP_URL, timeout=180) as client:
        return await run_question(client, question, ROLE, approver)


def _format(r: Dict[str, Any]) -> str:
    steps = " → ".join(t.split(":")[0] for t in r["trace"])
    return f"{r['answer']}\n\n---\n_[{r.get('answer_type')}] langkah: {steps}_"


@app.post("/chat")
async def chat(body: ChatIn):
    s = sessions.get(body.chat_id)

    # Sedang menunggu keputusan HITL: pesan ini adalah jawabannya.
    if s and s.get("future") and not s["future"].done():
        word = body.message.strip().lower()
        if word in APPROVE_WORDS or word in REJECT_WORDS:
            s["future"].set_result(word in APPROVE_WORDS)
            r = await s["task"]
            sessions.pop(body.chat_id, None)
            return {"reply": _format(r)}
        return {"reply": "Masih menunggu keputusan supervisor. Balas **ya** atau **tidak**."}

    sessions[body.chat_id] = s = {"paused": asyncio.Event(), "future": None, "prompt": ""}
    s["task"] = asyncio.create_task(_run(body.chat_id, body.message))
    waiter = asyncio.create_task(s["paused"].wait())
    await asyncio.wait({s["task"], waiter}, return_when=asyncio.FIRST_COMPLETED)
    waiter.cancel()
    if s["paused"].is_set() and not s["task"].done():
        return {"reply": s["prompt"]}
    sessions.pop(body.chat_id, None)
    try:
        return {"reply": _format(s["task"].result())}
    except Exception as e:  # noqa: BLE001 - tampilkan ke chat, jangan jatuhkan layanan
        return {"reply": f"Agent gagal: {type(e).__name__}: {e}"}


# Web UI (Konsol I: /ui/chat.html, Konsol II: /ui/reviewer.html). Dipasang terakhir agar tidak menimpa rute API.
app.mount("/ui", StaticFiles(directory=Path(__file__).parent / "web", html=True), name="ui")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--host", default="172.17.0.1")
    p.add_argument("--port", type=int, default=8091)
    p.add_argument("--hitl", choices=["chat", "terminal", "queue"], help="di mana keputusan HITL diberikan (default: chat)")
    a = p.parse_args()
    if a.hitl:
        HITL_MODE = a.hitl
    uvicorn.run(app, host=a.host, port=a.port)
