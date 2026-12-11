"""Pembungkus desktop untuk web UI (PyWebView + Qt): jendela asli tanpa browser, tanpa Node/Electron.

  .venv/bin/python app/desktop.py chat         # Konsol I (tanya-jawab)
  .venv/bin/python app/desktop.py reviewer     # Konsol II (gerbang HITL)
  .venv/bin/python app/desktop.py both         # dua jendela sekaligus

Layanan agent harus sudah jalan (default http://172.17.0.1:8091). Tanpa pywebview, UI tetap bisa dibuka di browser.
"""
import argparse
import sys
import webbrowser

PAGES = {"chat": ("IIMA · Tanya-Jawab", "chat.html", (1180, 820)),
         "reviewer": ("IIMA · Gerbang HITL", "reviewer.html", (1280, 800))}

ap = argparse.ArgumentParser()
ap.add_argument("which", choices=["chat", "reviewer", "both"], nargs="?", default="chat")
ap.add_argument("--url", default="http://172.17.0.1:8091")
a = ap.parse_args()
names = ["chat", "reviewer"] if a.which == "both" else [a.which]
urls = [f"{a.url.rstrip('/')}/ui/{PAGES[n][1]}" for n in names]

def _qt_ready() -> bool:
    """Qt >= 6.5 di Linux/X11 butuh libxcb-cursor0; tanpanya proses abort (core dump), jadi dicek dulu."""
    if not sys.platform.startswith("linux"):
        return True
    import subprocess
    out = subprocess.run(["ldconfig", "-p"], capture_output=True, text=True).stdout
    return "libxcb-cursor.so.0" in out


try:
    if not _qt_ready():
        raise ImportError("libxcb-cursor0 belum terpasang: sudo apt install libxcb-cursor0")
    import webview
except ImportError as e:
    print(f"Jendela desktop tidak tersedia ({e}); membuka di browser.")
    for u in urls:
        webbrowser.open(u)
    sys.exit(0)

for n, u in zip(names, urls):
    title, _, (w, h) = PAGES[n]
    webview.create_window(title, u, width=w, height=h, background_color="#0b0f17")
webview.start()
