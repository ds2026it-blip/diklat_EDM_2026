"""Konsol I (TUI Textual): tanya-jawab dengan agent Day-4, pengganti Open WebUI di terminal.

Pertanyaan dikirim ke layanan agent lewat /chat (jalur yang sama dengan Pipe Open WebUI). Bila gerbang HITL menahan
pertanyaan sensitif, konsol ini menunggu dan menampilkan statusnya; keputusan diberikan di Konsol II (hitl_console.py).

  Terminal 1:  DAY4_ROLE=hr_admin .venv/bin/python app/day4_agent_service.py --hitl queue
  Terminal 2:  .venv/bin/python app/chat_console.py          <- Konsol I (tanya-jawab)
  Terminal 3:  .venv/bin/python app/hitl_console.py          <- Konsol II (gerbang HITL)

Tombol: Enter kirim · Ctrl+N percakapan baru · Ctrl+L bersihkan layar · Ctrl+Q keluar
"""
import argparse
import re
import time
import uuid

import httpx
from rich import box
from rich.markdown import Markdown
from rich.panel import Panel
from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.widgets import Footer, Header, Input, Static

SPIN = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
TYPE_STYLE = {"access_denied": "red", "hitl_rejected": "red", "human_review_required": "yellow",
              "search_results": "green", "llm_answer": "green"}


class ChatConsole(App):
    TITLE = "IIMA · Konsol I · Tanya-Jawab"
    CSS = """
    #log { height: 1fr; padding: 0 1; }
    #status { height: 1; padding: 0 2; color: $text-muted; }
    #ask { margin: 0 1 1 1; border: round $accent; }
    .msg { margin: 0 0 1 0; }
    """
    BINDINGS = [
        Binding("ctrl+n", "new_chat", "Percakapan baru"),
        Binding("ctrl+l", "clear", "Bersihkan"),
        Binding("ctrl+q", "quit", "Keluar"),
    ]

    def __init__(self, url: str):
        super().__init__()
        self.url = url.rstrip("/")
        self.chat_id = uuid.uuid4().hex[:12]
        self.busy = False
        self.t0 = 0.0
        self.tick_n = 0
        self.stage = ""
        self.hitl_left = None

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield VerticalScroll(id="log")
        yield Static("", id="status")
        yield Input(placeholder="Tanyakan sesuatu tentang IIMA HR Policy Manual 2023…  (Enter untuk kirim)", id="ask")
        yield Footer()

    async def on_mount(self) -> None:
        self.query_one("#ask").focus()
        self.set_interval(0.15, self.tick)
        self.set_interval(1.0, self.poll_hitl)
        await self.load_info()
        self.say_system("Selamat datang. Tanyakan apa saja tentang manual kebijakan HR. Jawaban hanya dari isi manual, "
                        "dengan sitasi halaman PDF; selain itu agent menjawab \"tidak tahu\". "
                        "Pertanyaan sensitif (mis. gaji) ditahan sampai disetujui di Konsol II.")

    async def load_info(self) -> None:
        try:
            async with httpx.AsyncClient(timeout=4) as c:
                i = (await c.get(f"{self.url}/info")).json()
            self.sub_title = f"● {self.url} · peran {i['role_label']} · HITL: {i['hitl_mode']} · sesi {self.chat_id}"
        except Exception:
            self.sub_title = f"✘ tidak tersambung ke {self.url}"

    # ---------- pesan ----------
    def add(self, widget: Static) -> None:
        log = self.query_one("#log", VerticalScroll)
        widget.add_class("msg")
        log.mount(widget)
        log.scroll_end(animate=False)

    def say_system(self, text: str) -> None:
        self.add(Static(Panel(Text(text, style="grey62"), border_style="grey37", box=box.ROUNDED, title="info", title_align="left")))

    def say_user(self, text: str) -> None:
        self.add(Static(Panel(Text(text, style="bold white"), border_style="cyan", box=box.ROUNDED,
                              title=f"Anda · {time.strftime('%H:%M')}", title_align="right")))

    def say_agent(self, reply: str, seconds: float) -> None:
        body, _, meta = reply.rpartition("\n\n---\n")
        if not body:
            body, meta = reply, ""
        m = re.match(r"_\[(\w+)\] langkah: (.*)_", meta.strip())
        kind, steps = (m.group(1), m.group(2)) if m else ("", "")
        color = TYPE_STYLE.get(kind, "green")
        subtitle = Text.assemble((f" {kind} ", f"bold black on {color}"), ("  ", ""), (steps, "grey50"),
                                 (f"  · {seconds:.1f}s", "grey50")) if kind else Text(f"{seconds:.1f}s", style="grey50")
        self.add(Static(Panel(Markdown(body), border_style=color, box=box.ROUNDED, title="Agent IIMA", title_align="left",
                              subtitle=subtitle, subtitle_align="left")))

    # ---------- status ----------
    def tick(self) -> None:
        st = self.query_one("#status", Static)
        if not self.busy:
            st.update("")
            return
        self.tick_n += 1
        spin = SPIN[self.tick_n % len(SPIN)]
        el = time.monotonic() - self.t0
        if self.hitl_left is not None:
            st.update(Text.assemble((f"{spin} ⏳ menunggu persetujuan reviewer di Konsol II", "bold yellow"),
                                    (f" · sisa {int(self.hitl_left)}s · {el:.0f}s", "grey50")))
        else:
            st.update(Text.assemble((f"{spin} agent bekerja…", "bold cyan"), (f" {el:.0f}s", "grey50")))

    async def poll_hitl(self) -> None:
        if not self.busy:
            return
        try:
            async with httpx.AsyncClient(timeout=3) as c:
                pend = (await c.get(f"{self.url}/hitl/pending")).json()
        except Exception:
            return
        mine = [e for e in pend if e["chat_id"] == self.chat_id]
        self.hitl_left = mine[0]["remaining"] if mine else None

    # ---------- aksi ----------
    async def on_input_submitted(self, event: Input.Submitted) -> None:
        q = event.value.strip()
        if not q or self.busy:
            return
        event.input.value = ""
        self.say_user(q)
        self.busy, self.t0, self.hitl_left = True, time.monotonic(), None
        self.ask(q)

    @work(exclusive=True)
    async def ask(self, q: str) -> None:
        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=320) as c:
                r = await c.post(f"{self.url}/chat", json={"chat_id": self.chat_id, "message": q})
                r.raise_for_status()
                reply = r.json()["reply"]
        except Exception as e:
            reply = f"**Gagal menghubungi layanan agent**: {type(e).__name__}: {e}\n\n_[error] langkah: -_"
        self.busy, self.hitl_left = False, None
        self.say_agent(reply, time.monotonic() - t0)
        self.query_one("#ask", Input).focus()

    async def action_new_chat(self) -> None:
        self.chat_id = uuid.uuid4().hex[:12]
        await self.action_clear()
        await self.load_info()
        self.say_system("Percakapan baru dimulai.")

    async def action_clear(self) -> None:
        await self.query_one("#log", VerticalScroll).remove_children()


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://172.17.0.1:8091", help="alamat layanan agent Day-4")
    a = p.parse_args()
    ChatConsole(a.url).run()


if __name__ == "__main__":
    main()
