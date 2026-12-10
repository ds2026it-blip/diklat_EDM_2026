"""Layanan kecil di host: menjalankan agent Day-4 (LangGraph + HITL) untuk Open WebUI Pipe.

Open WebUI (di Docker) tidak punya langgraph/fastmcp, jadi Pipe hanya meneruskan chat ke sini.
HITL lewat chat: saat graph berhenti di hitl_gate, layanan membalas "Setujui? ya/tidak";
pesan chat berikutnya ("ya"/"tidak") menjadi keputusan dan graph dilanjutkan.

Run:  .venv/bin/python app/day4_agent_service.py          (default 172.17.0.1:8091, MCP di 172.17.0.1:8090/mcp)
"""
import argparse
import asyncio
import os
from typing import Any, Dict

import uvicorn
from fastapi import FastAPI
from fastmcp import Client
from pydantic import BaseModel

from day4_mcp_agent import run_question

MCP_URL = os.getenv("DAY4_MCP_URL", "http://172.17.0.1:8090/mcp")
ROLE = os.getenv("DAY4_ROLE", "employee")       # label audit; role sebenarnya ditentukan server MCP
APPROVE_WORDS = ("ya", "y", "yes", "setuju", "setujui")
REJECT_WORDS = ("tidak", "tdk", "no", "n", "tolak")
HITL_MODE = os.getenv("DAY4_HITL", "chat")      # "chat": balas ya/tidak di Open WebUI; "terminal": jawab di terminal layanan
HITL_TIMEOUT = 600                               # detik; lewat ini dianggap ditolak

app = FastAPI()
sessions: Dict[str, Dict[str, Any]] = {}         # chat_id -> {task, future, prompt}


class ChatIn(BaseModel):
    chat_id: str
    message: str


async def _run(chat_id: str, question: str) -> Dict[str, Any]:
    s = sessions[chat_id]

    async def approver(req):
        calls = ", ".join(f"{c['name']}({c['arguments']})" for c in req["tool_calls"])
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


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--host", default="172.17.0.1")
    p.add_argument("--port", type=int, default=8091)
    p.add_argument("--hitl", choices=["chat", "terminal"], help="di mana keputusan HITL diberikan (default: chat)")
    a = p.parse_args()
    if a.hitl:
        HITL_MODE = a.hitl
    uvicorn.run(app, host=a.host, port=a.port)
