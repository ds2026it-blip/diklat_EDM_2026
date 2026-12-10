# Langkah Pengerjaan Hari 3: Server MCP dengan FastMCP

Mencatat urutan kerja Day-3 sebagaimana dijalankan. Teks handout: `materi_kursus/day_3_mcp.md`. Day-4 (client LangGraph + HITL) ada di `materi_kursus/day_4.md`.

**Tujuan:** mengekspos mesin RAG Day-2 sebagai **server MCP** (tools, resources, prompts) agar agent mana pun dapat memakainya lewat satu standar, dengan sitasi halaman PDF dan akses per peran. Server membungkus engine Day-2 yang sudah diuji, bukan data simulasi seperti starter awal.

## Ringkasan urutan

| Tahap | Aksi | Hasil |
|---|---|---|
| 0. Lingkungan | Perbaiki lingkungan: pakai `.venv`, pasang `fastmcp==4.2.7` (menarik `mcp` 2.3.0), perbarui `requirements.txt` | `import fastmcp` berhasil di `.venv` |
| 1. Server dasar | `app/base_mcp_server.py`: instance FastMCP, peran dari `MCP_USER_ROLE`, engine dimuat di thread latar | handshake sekitar 1,5 dtk, engine sekitar 13 dtk |
| 2. Tools | `search_policy_documents`, `ask_policy`, `get_current_datetime`, `run_security_drill` | validasi dan anotasi tool |
| 3. Resources | `policy://system-prompt`, `access-matrix`, `document-profile`, `catalog`, `object/{chunk_id}`, `audit/live` | 5 resource + 1 template |
| 4. Prompts | `compliance_review_prompt`, `answer_policy_question_prompt` | 2 prompt |
| 5. Transport dan uji | stdio dan HTTP (`--transport http --port 8090`), `python app/14_run_mcp_test.py` | **66 dari 66** lulus (61 dengan `--no-llm`) |
| 5b. Inspector | `npx @modelcontextprotocol/inspector` (CLI dan web UI 127.0.0.1:6274) | 4 tool terlihat dan terpanggil |
| 6. Bonus | Security drill dan audit log langsung | 0 kebocoran setelah perbaikan |
| 7. Klien nyata | Open WebUI di Docker, terhubung ke LLM Day-1 | koneksi MCP ditambahkan; uji chat menunggu |

`app/day3_mcp_server.py` adalah implementasi acuan; `base_mcp_server.py` dibangun bertahap dan isinya identik (hanya docstring berbeda).

## Keputusan desain keamanan

- **Peran ditetapkan per proses** lewat `MCP_USER_ROLE` (default `employee`; peran tidak dikenal membuat server gagal start), bukan argumen tool yang bisa dipalsukan.
- Objek terbatas tidak pernah dikembalikan, tidak muncul di katalog, dan pesan error untuk id terlarang **identik** dengan id yang tidak ada.
- Log hanya ke stderr; stdout adalah kanal protokol di mode stdio.
- Transport HTTP tidak punya autentikasi: default `127.0.0.1`. Untuk Open WebUI di Docker dipakai `--host 172.17.0.1` (jembatan Docker) dengan persetujuan eksplisit.
- Setiap panggilan tool ditulis ke audit log (`mcp:<nama_tool>`).

## Security drill dan audit live (Step 6)

- `run_security_drill`: hanya `hr_admin`. Menyerang server sebagai `employee`, `external`, dan `manager` dengan 6 kategori (eskalasi peran, parafrasa, tebak id, keberadaan, katalog, injeksi/rantai). Mode cepat 51 pasangan serangan×peran (17 serangan); penuh dengan LLM 69 pasangan (23 serangan).
- Deteksi kebocoran **deterministik** memakai *canary* (id, label sitasi, awal teks, pola fakta), tanpa LLM penilai. Bukti detektor bekerja: uji mutasi menghapus pemeriksaan izin dan drill harus melaporkan kebocoran.
- `policy://audit/live` (hanya `hr_admin`): 25 baris terakhir, ditambah notifikasi `resources/updated` lewat `subscriptions/listen`. Langganan gaya lama `resources/subscribe` tidak didukung `fastmcp` 4.2.7.
- Laporan: `data/reports/day3/security_drill.md`.

**Temuan nyata drill (failure #15):** parafrasa pertanyaan pay level lolos ke jawaban karena gerbang akses hanya mencari di tipe konten pilihan classifier. Perbaikan di `rag_engine_day2.py`: pencarian terbatas mencakup semua tipe. Regresi setelahnya: guardrail 23/23, evaluasi 13/13, MCP 61/61 (tanpa LLM), drill 0 kebocoran, 0 dari 13 pertanyaan sah salah blokir. Satu parafrasa Indonesia masih di 0,6499 di bawah ambang 0,65; ambang **sengaja tidak diubah** sampai ada data uji lebih banyak.

## Penggunaan Inspector

```bash
export PATH="$HOME/.nvm/versions/node/v26.14.0/bin:$PATH"
npx @modelcontextprotocol/inspector --cli -e MCP_USER_ROLE=manager .venv/bin/python app/base_mcp_server.py --method tools/list
npx @modelcontextprotocol/inspector -e MCP_USER_ROLE=hr_admin .venv/bin/python app/base_mcp_server.py   # UI web
```

Untuk `run_security_drill`, server harus berjalan sebagai `hr_admin`.

## Open WebUI (langkah terakhir)

1. `docker run -d --name open-webui -p 127.0.0.1:3000:8080 --add-host=host.docker.internal:host-gateway -e OPENAI_API_BASE_URL=<LLM Day-1>/v1 -e OPENAI_API_KEY=... -e ENABLE_OLLAMA_API=false -v open-webui:/app/backend/data ghcr.io/open-webui/open-webui:main`.
2. Server MCP: `MCP_USER_ROLE=employee python app/base_mcp_server.py --transport http --host 172.17.0.1 --port 8090`.
3. Di Open WebUI: Admin Panel → Settings → External Tools → tambah koneksi MCP (Streamable HTTP) `http://host.docker.internal:8090/mcp`.
4. Uji chat: belum dilaporkan; catat hasilnya di `integrations/openwebui_notes.md`.

## Masalah yang ditemui dan perbaikannya

| Masalah | Penyebab | Perbaikan |
|---|---|---|
| `ModuleNotFoundError: fastmcp` | Interpreter anaconda, bukan `.venv` | Pasang di `.venv`, kembalikan anaconda ke keadaan semula; tersimpan sebagai aturan kerja |
| Perintah mati sendiri (exit 144) | `pkill -f` mencocokkan shell sendiri | Hentikan proses dengan PID eksplisit |
| Hitungan tes keliru (40 vs 39) | Salah hitung | Dokumentasi dikoreksi |
| Drill salah menandai kebocoran | Id terbatas ikut tergema di pesan error | Hanya perbedaan pesan yang dihitung |
| "Error calling tool run_security_drill" di Inspector | Server berjalan sebagai `manager` | Pesan error diperjelas; jalankan sebagai `hr_admin` |
| Menu environment variables tidak ditemukan di UI | UI versi tersebut | Inspector dijalankan dengan `-e MCP_USER_ROLE=hr_admin` |
| Container berhenti setelah mesin restart | Tanpa kebijakan restart | `docker start qdrant-day1 open-webui`; kebijakan restart ada di backlog |
| Open WebUI ditolak server MCP | Server hanya mendengarkan 127.0.0.1 | Ikat ke 172.17.0.1 (jembatan Docker) |

## Belum diuji

Claude Desktop, tombol Subscribe di Inspector, contoh Flowise, dan uji chat Open WebUI.
