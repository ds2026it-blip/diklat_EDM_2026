# Enterprise Document Intelligence: RAG Kebijakan HR IIMA

Proyek latihan kursus (Day-1 sampai Day-4): membangun sistem tanya-jawab di atas dokumen **IIMA HR Policy Manual 2023** (208 halaman, bahasa Inggris), dari RAG dasar sampai agent MCP dengan *human-in-the-loop*. Pertanyaan boleh dalam bahasa Indonesia; jawaban selalu dikunci ke isi dokumen, dengan sitasi nomor halaman PDF, dan dijawab "Saya tidak tahu" bila informasinya tidak ada.

> Ini proyek latihan, bukan produk. Beberapa hal sengaja tidak setingkat produksi (lihat [Batasan](#batasan)).

## Arsitektur

```
PDF → parse/chunk → Qdrant (vektor) ─┐
                                      ├─ Engine Day-2 (retrieval + guardrail + akses per peran)
LLM (Qwen3-8B, vLLM) ────────────────┘            │
                                                   ├─ Day-2B  API REST / LangGraph (+ audit log)
                                                   └─ Day-3   Server MCP (FastMCP: stdio & Streamable HTTP)
                                                                  │
                                      ┌───────────────────────────┴──────────────────────────┐
                                      │ Open WebUI (tool MCP langsung)    Day-4 agent LangGraph │
                                      │                                   ReAct + HITL (CLI/Pipe)│
                                      └──────────────────────────────────────────────────────┘
```

| Hari | Isi | Handout |
|---|---|---|
| 1 | RAG dasar: parsing PDF, chunking, Qdrant, jawaban bersitasi | [day_1.md](materi_kursus/day_1.md) |
| 2 | RAG multimodal-aware: objek pengetahuan (tabel, form, visual), guardrail, akses per peran, evaluasi | [day_2.md](materi_kursus/day_2.md) |
| 2B | API REST + graph LangGraph, audit log, klien Streamlit | [day_2_b.md](materi_kursus/day_2_b.md) |
| 3 | Server MCP (FastMCP), tools, resources, drill keamanan | [day_3_mcp.md](materi_kursus/day_3_mcp.md) |
| 4 | Agent ReAct LangGraph sebagai klien MCP dengan gerbang HITL (`interrupt()`) | [day_4.md](materi_kursus/day_4.md) |

Catatan kerja per hari (langkah, hasil uji, jebakan): [materi_kursus/langkah_pengerjaan/](materi_kursus/langkah_pengerjaan/). Daftar pekerjaan sisa: [data/governance/backlog.md](data/governance/backlog.md).

## Prasyarat

- Python 3.11, Docker
- Endpoint LLM yang kompatibel dengan OpenAI (latihan ini memakai `Qwen/Qwen3-8B-AWQ` di vLLM)
- Disarankan: Open WebUI (Docker) untuk antarmuka chat

## Menyiapkan

```bash
python3.11 -m venv .venv
.venv/bin/pip install -r requirements-day2b.txt     # mencakup requirements.txt, fastmcp, langgraph, FastAPI
cp .env.example .env                                  # isi LLM_BASE_URL dan LLM_MODEL
docker compose -f docker/docker-compose.yml up -d     # Qdrant di :6333
```

Indeks tidak ikut repo (`data/qdrant_storage/` diabaikan git), jadi buat ulang dari data yang sudah diproses:

```bash
.venv/bin/python app/04_index_qdrant.py        # indeks Day-1
.venv/bin/python app/09_index_day2_qdrant.py   # indeks Day-2 (15 objek tulisan tangan; membuat ulang koleksi)
.venv/bin/python app/18_ingest_full_manual.py  # tambah seluruh manual (335 potongan); jalankan SETELAH 09
```

Selalu pakai `.venv/bin/python`, bukan `python` dari sistem.

## Menjalankan

| Tujuan | Perintah |
|---|---|
| Demo RAG Day-1 / Day-2 | `.venv/bin/python app/06_run_rag_poc.py` / `app/10_run_day2_demo.py` |
| API Day-2B | `.venv/bin/python app/day2b_api.py` |
| Server MCP (stdio, lewat klien) | `.venv/bin/python app/base_mcp_server.py` |
| Agent Day-4 di terminal | `.venv/bin/python app/day4_mcp_agent.py "Bagaimana prosedur pengaduan pelecehan seksual?" --role employee` |
| Demo HITL otomatis | tambahkan `--auto approve` atau `--auto reject` |
| Semua layanan lokal sekaligus | `scripts/start_stack.sh [role]` (Qdrant, Open WebUI, server MCP HTTP, layanan agent) |

Peran (`employee`, `manager`, `hr_admin`, ...) ditentukan **per proses server MCP** lewat `MCP_USER_ROLE`, bukan per pengguna chat.

### Open WebUI

1. Daftarkan server MCP: Admin Panel → External Tools → `http://host.docker.internal:8090/mcp`, lalu **pasang tool itu di preset model** (terdaftar saja belum cukup). Function Calling: Native.
2. Tempel [prompts/openwebui_system_prompt.txt](prompts/openwebui_system_prompt.txt) sebagai prompt sistem.
3. (Opsional, agent Day-4 dengan HITL) pasang [integrations/openwebui_day4_pipe.py](integrations/openwebui_day4_pipe.py) di Admin Panel → Functions, **aktifkan toggle**, lalu pilih model "IIMA Day-4 Agent (HITL)". Keputusan HITL bisa dibalas di chat, di terminal layanan (`--hitl terminal`), atau lewat **dua konsol TUI** yang terpisah (tanpa Open WebUI):

| Terminal | Perintah | Peran |
|---|---|---|
| 1 | `DAY4_ROLE=hr_admin .venv/bin/python app/day4_agent_service.py --hitl queue` | layanan agent (menyimpan antrean HITL) |
| 2 | `.venv/bin/python app/chat_console.py` | **Konsol I**: tanya-jawab, pengganti Open WebUI ([chat_console.py](app/chat_console.py)) |
| 3 | `.venv/bin/python app/hitl_console.py --reviewer "nama"` | **Konsol II**: gerbang HITL, tombol `y`/`n`/`c` ([hitl_console.py](app/hitl_console.py)) |

Pertanyaan sensitif di Konsol I berstatus "menunggu persetujuan reviewer" sampai diputuskan di Konsol II.

**UI web (alternatif visual untuk kedua konsol).** Layanan agent juga menyajikan dua halaman web dari [app/web/](app/web/): Konsol I di `http://172.17.0.1:8091/ui/chat.html` (markdown, sitasi sebagai chip, lencana jenis jawaban, alur langkah agent, banner hitung mundur saat menunggu HITL) dan Konsol II di `/ui/reviewer.html` (antrean, cincin hitung mundur, argumen tool, tombol Y/N, bunyi bel, riwayat). Tanpa build step dan tanpa CDN. Jendela desktop tanpa browser: `.venv/bin/python app/desktop.py both` (PyWebView + Qt; di Linux butuh `sudo apt install libxcb-cursor0`, bila tidak ada otomatis membuka browser).

Rincian dan jebakan: [integrations/openwebui_notes.md](integrations/openwebui_notes.md) dan bagian 8 di [hari_4_langkah_pengerjaan.md](materi_kursus/langkah_pengerjaan/hari_4_langkah_pengerjaan.md).

## Pengujian

```bash
.venv/bin/python app/16_run_all_tests.py             # semua tes (butuh LLM; sekitar 10 menit)
.venv/bin/python app/16_run_all_tests.py --no-llm    # tanpa LLM
.venv/bin/python app/16_run_all_tests.py --only 15   # satu tes (mis. agent Day-4)
.venv/bin/python app/17_eval_retrieval.py            # evaluasi retrieval kata Indonesia
```

Log tiap lari disimpan di `data/reports/test_runs/` (tidak ikut git).

## Struktur folder

```
app/                 kode: engine, API, server MCP, agent, skrip tes (bernomor menurut urutan kerja)
data/                chunk, objek pengetahuan, evaluasi, laporan, governance (backlog, checklist)
docker/              docker-compose Qdrant
integrations/        Pipe Open WebUI, catatan Open WebUI, contoh Flowise
materi_kursus/       handout Day-1..4 dan catatan langkah pengerjaan
prompts/             prompt sistem dan prompt RAG
scripts/             start_stack.sh
```

## Konvensi

- **Sitasi memakai indeks halaman PDF** (nomor cetak + 10), bukan nomor cetak buku.
- Jawaban hanya dari konteks hasil pencarian; selain itu: "Saya tidak tahu: informasi ini tidak ada di IIMA HR Policy Manual 2023."
- HITL adalah gerbang review, **bukan otorisasi**: pertanyaan yang disetujui tetap mendapat `access_denied` bila peran server tidak berhak.

## Batasan

- Server MCP HTTP **tanpa autentikasi**; semua klien di mesin ikut berperan sama.
- Sesi HITL di layanan agent disimpan di memori; identitas reviewer hanya label.
- Potongan otomatis dari seluruh bab (`app/18_ingest_full_manual.py`) lebih berisik daripada 15 objek tulisan tangan, dan penandaan sensitifnya heuristik kata kunci (tinjau `data/reports/day2/full_ingest_report.md`).
- Pencarian memakai embedding bahasa Inggris (`bge-small-en-v1.5`); pertanyaan Indonesia diterjemahkan LLM ke bahasa Inggris dulu (mati dengan `DAY2_TRANSLATE_QUERY=false`).
- Belum diuji: Claude Desktop, tombol Subscribe di MCP Inspector, contoh Flowise.

Daftar lengkap ada di [backlog](data/governance/backlog.md).

## Data dan rahasia

`.env`, `.venv/`, indeks Qdrant, hasil tes, dan audit log tidak dilacak git (lihat [.gitignore](.gitignore)). Salin `.env.example` ke `.env` untuk konfigurasi lokal.
