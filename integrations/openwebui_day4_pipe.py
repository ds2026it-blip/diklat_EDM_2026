"""
title: IIMA Day-4 Agent (LangGraph + HITL)
description: Meneruskan chat ke layanan agent Day-4 di host (app/day4_agent_service.py). HITL: balas "ya"/"tidak".
requirements: requests
"""
import asyncio

import requests
from pydantic import BaseModel


class Pipe:
    class Valves(BaseModel):
        service_url: str = "http://host.docker.internal:8091/chat"

    def __init__(self):
        self.valves = self.Valves()

    def pipes(self):
        return [{"id": "iima-day4-agent", "name": "IIMA Day-4 Agent (HITL)"}]

    async def pipe(self, body: dict, __metadata__: dict = None, __task__=None) -> str:
        # Open WebUI memakai model yang sama untuk membuat judul chat; jangan jalankan agent untuk itu.
        if __task__:
            return "Chat IIMA"
        chat_id = (__metadata__ or {}).get("chat_id") or "default"
        message = body["messages"][-1]["content"]
        if isinstance(message, list):  # format konten multi-bagian
            message = " ".join(p.get("text", "") for p in message if isinstance(p, dict))

        def call():
            r = requests.post(self.valves.service_url, json={"chat_id": chat_id, "message": message}, timeout=300)
            r.raise_for_status()
            return r.json()["reply"]

        try:
            return await asyncio.to_thread(call)
        except Exception as e:  # noqa: BLE001
            return f"Layanan agent tidak terjangkau: {e}"
