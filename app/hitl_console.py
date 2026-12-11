"""Konsol II (TUI Textual): gerbang HITL. Menampilkan permintaan persetujuan dari pihak lain dan mekanik setuju/tolak.

Konsol ini TIDAK bertanya. Pertanyaan datang dari Konsol I (app/chat_console.py) atau klien lain (Open WebUI lewat Pipe) ke layanan agent;
bila gerbang HITL menahannya, permintaan masuk antrean di layanan, dan konsol ini mengambilnya.

  Terminal 1:  DAY4_ROLE=hr_admin .venv/bin/python app/day4_agent_service.py --hitl queue
  Terminal 2:  .venv/bin/python app/hitl_console.py [--url http://172.17.0.1:8091] [--reviewer nama]

Tombol: ↑/↓ pilih · y setujui · n tolak · c isi catatan (Enter selesai) · q keluar
"""
import argparse
import getpass
import time
from typing import Any, Dict, List

import httpx
from rich import box
from rich.console import Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import DataTable, Footer, Header, Input, Static

RISK = {"pay/salary topic": ("TOPIK GAJI", "yellow"), "sensitive_policy_question": ("KEBIJAKAN SENSITIF", "red")}


def risk(reason: str):
    return RISK.get(reason, (str(reason).upper(), "yellow"))


def bar(frac: float, width: int = 24) -> Text:
    n = int(width * max(0.0, min(1.0, frac)))
    color = "green" if frac > 0.5 else "yellow" if frac > 0.2 else "red"
    return Text("█" * n + "░" * (width - n), style=color)


class HitlConsole(App):
    TITLE = "IIMA · Konsol II · Gerbang HITL"
    CSS = """
    #main { height: 1fr; }
    #left { width: 46%; }
    #right { width: 54%; }
    #queue { height: 1fr; border: round $accent; }
    #detail { height: 1fr; padding: 0 1; }
    #note { margin: 0 1; border: round $surface-lighten-2; }
    #history { height: 10; border: round $surface-lighten-2; }
    DataTable { background: $surface; }
    """
    BINDINGS = [
        Binding("y", "approve", "Setujui", show=True),
        Binding("n", "reject", "Tolak", show=True),
        Binding("c", "note", "Catatan", show=True),
        Binding("q", "quit", "Keluar", show=True),
    ]

    def __init__(self, url: str, reviewer: str):
        super().__init__()
        self.url = url.rstrip("/")
        self.reviewer = reviewer
        self.items: List[Dict[str, Any]] = []     # antrean saat ini (urutan = baris tabel)
        self.known: set = set()
        self.recv = time.monotonic()
        self.online = False
        self.http = httpx.AsyncClient(timeout=5)

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal(id="main"):
            with Vertical(id="left"):
                yield DataTable(id="queue", cursor_type="row", zebra_stripes=True)
            with Vertical(id="right"):
                yield Static(id="detail")
                yield Input(placeholder="Catatan reviewer (opsional) · tekan c untuk mengisi", id="note")
        yield DataTable(id="history", cursor_type="none", zebra_stripes=True)
        yield Footer()

    def on_mount(self) -> None:
        q = self.query_one("#queue", DataTable)
        q.border_title = "Antrean persetujuan"
        q.add_columns("Sisa", "Risiko", "Pertanyaan")
        h = self.query_one("#history", DataTable)
        h.border_title = "Riwayat keputusan"
        h.add_columns("Jam", "Hasil", "Reviewer", "Pertanyaan", "Catatan")
        self.query_one("#queue").focus()
        self.set_interval(1.0, self.poll)
        self.set_interval(0.25, self.tick)
        self.call_later(self.poll)

    # ---------- data ----------
    async def poll(self) -> None:
        try:
            pend = (await self.http.get(f"{self.url}/hitl/pending")).json()
            hist = (await self.http.get(f"{self.url}/hitl/history")).json()
        except Exception:
            if self.is_running:
                self.online = False
                self.sub_title = f"✘ terputus dari {self.url}"
            return
        if not self.is_running:      # aplikasi sedang ditutup; jangan sentuh widget
            return
        self.online = True
        self.recv = time.monotonic()
        self.sub_title = f"● tersambung ke {self.url} · reviewer: {self.reviewer}"
        new = [e for e in pend if e["id"] not in self.known]
        if new:
            self.bell()
            self.notify(f"{len(new)} permintaan persetujuan baru", severity="warning", timeout=4)
        self.known |= {e["id"] for e in pend}
        self.render_queue(pend)
        self.render_history(hist)

    def selected_id(self) -> str | None:
        q = self.query_one("#queue", DataTable)
        return self.items[q.cursor_row]["id"] if self.items and 0 <= q.cursor_row < len(self.items) else None

    def render_queue(self, pend: List[Dict[str, Any]]) -> None:
        keep = self.selected_id()
        self.items = pend
        q = self.query_one("#queue", DataTable)
        q.clear()
        for e in pend:
            label, color = risk(e["reason"])
            q.add_row(Text(f"{int(e['remaining']):>3d}s", style="bold"), Text(label, style=f"bold {color}"),
                      e["question"][:60], key=e["id"])
        if keep:
            for i, e in enumerate(pend):
                if e["id"] == keep:
                    q.move_cursor(row=i)
        self.refresh_detail()

    def render_history(self, hist: List[Dict[str, Any]]) -> None:
        h = self.query_one("#history", DataTable)
        h.clear()
        for e in hist[:30]:
            mark = Text("⏱ habis", style="yellow") if e["timeout"] else (
                Text("✔ setuju", style="bold green") if e["approved"] else Text("✘ tolak", style="bold red"))
            h.add_row(time.strftime("%H:%M:%S", time.localtime(e["decided_at"])), mark, e["reviewer"],
                      e["question"][:50], e.get("note", "")[:30])

    # ---------- tampilan ----------
    def tick(self) -> None:
        # perbarui hitung mundur tanpa menunggu poll berikutnya
        if not self.items or not self.is_running:
            return
        q = self.query_one("#queue", DataTable)
        age = time.monotonic() - self.recv
        for i, e in enumerate(self.items):
            try:
                q.update_cell_at((i, 0), Text(f"{max(0, int(e['remaining'] - age)):>3d}s", style="bold"))
            except Exception:
                pass
        self.refresh_detail()

    def refresh_detail(self) -> None:
        d = self.query_one("#detail", Static)
        rid = self.selected_id()
        e = next((x for x in self.items if x["id"] == rid), None)
        if not e:
            d.update(Panel(Text("\nTidak ada permintaan yang menunggu.\nPertanyaan datang dari klien lain (mis. Open WebUI);\n"
                                "konsol ini berbunyi dan menampilkannya di sini.", style="grey50", justify="center"),
                           title="Detail", border_style="grey37", box=box.ROUNDED))
            return
        label, color = risk(e["reason"])
        remaining = max(0.0, e["remaining"] - (time.monotonic() - self.recv))
        total = max(1.0, e["expires_at"] - e["created_at"])
        tools = Table(box=box.SIMPLE_HEAD, expand=True, header_style="bold cyan")
        tools.add_column("Tool", style="bold", no_wrap=True)
        tools.add_column("Argumen")
        import json
        for c in e["tool_calls"]:
            try:
                args = ", ".join(f"{k}={v!r}" for k, v in json.loads(c["arguments"]).items())
            except (ValueError, TypeError):
                args = str(c["arguments"])
            tools.add_row(c["name"], args)
        meta = Text.assemble(("sesi ", "grey50"), (e["chat_id"][:12], "white"), ("  peran ", "grey50"), (e["role"], "white"),
                             ("  diminta ", "grey50"), (time.strftime("%H:%M:%S", time.localtime(e["created_at"])), "white"))
        d.update(Panel(Group(
            Text.assemble((f" ⚠ {label} ", f"bold black on {color}")), "",
            Panel(Text(e["question"], style="bold white"), title="Pertanyaan", title_align="left", border_style="grey50"),
            Panel(tools, title="Tool yang akan dipanggil", title_align="left", border_style="grey50"),
            Text.assemble((f"{int(remaining):>3d}s ", "bold"), bar(remaining / total)), meta, "",
            Text.assemble(("[y]", "bold green"), " setujui   ", ("[n]", "bold red"), " tolak   ", ("[c]", "bold cyan"), " catatan"),
            Text("HITL = gerbang review, bukan otorisasi; server tetap menegakkan akses.", style="grey50"),
        ), title=f"Detail · {e['id']}", border_style=color, box=box.ROUNDED))

    def on_data_table_row_highlighted(self, event) -> None:
        if event.data_table.id == "queue":
            self.refresh_detail()

    async def on_unmount(self) -> None:
        await self.http.aclose()

    # ---------- aksi ----------
    def action_note(self) -> None:
        self.query_one("#note", Input).focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self.query_one("#queue").focus()

    async def decide(self, approved: bool) -> None:
        rid = self.selected_id()
        if not rid:
            self.notify("Tidak ada permintaan yang dipilih", severity="warning")
            return
        note = self.query_one("#note", Input)
        try:
            r = await self.http.post(f"{self.url}/hitl/{rid}/decision",
                                     json={"approved": approved, "reviewer": self.reviewer, "note": note.value})
        except Exception as ex:
            self.notify(f"Gagal mengirim: {ex}", severity="error")
            return
        if r.status_code == 200:
            self.notify("✔ Disetujui" if approved else "✘ Ditolak", severity="information", timeout=2)
            note.value = ""
        else:
            self.notify("Permintaan sudah tidak aktif (waktu habis atau sudah diputuskan)", severity="warning")
        if self.is_running:
            await self.poll()

    async def action_approve(self) -> None:
        await self.decide(True)

    async def action_reject(self) -> None:
        await self.decide(False)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://172.17.0.1:8091", help="alamat layanan agent Day-4")
    p.add_argument("--reviewer", default=getpass.getuser(), help="nama reviewer yang dicatat di audit log")
    a = p.parse_args()
    HitlConsole(a.url, a.reviewer).run()


if __name__ == "__main__":
    main()
