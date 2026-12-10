# Backlog (per 10 Desember 2026)

Proyek ini adalah **latihan kursus**, bukan sistem produksi. Backlog dibagi menjadi yang layak dikerjakan dan yang cukup dicatat sebagai "catatan bila dibawa ke produksi".

## Masih layak (kecil)

| # | Item | Status |
|---|---|---|
| 1 | Uji Open WebUI dari chat: cuti ayah vs hukum Indonesia, pay level sebagai `employee`, jam Jakarta | Tool sudah terpanggil (terbukti di audit log). Tinggal dicoba sekali oleh pengguna. |
| 18 | Retrieval kata Indonesia ke manual Inggris | **Selesai 10 Des.** Kueri Indonesia diterjemahkan ke Inggris sebelum dicari (`search_text()` di `rag_engine_day2.py`; matikan dengan `DAY2_TRANSLATE_QUERY=false`). Pengukuran `app/17_eval_retrieval.py` pada 30 pertanyaan: hit@1 43% → 87%, hit@3 60% → 100%. Regresi penuh sengaja tidak ditunggu (latihan): hanya diuji langsung ("cuti ayah" kini menemukan pasal paternity). |
| 19 | ~~Cakupan 15 dari 208 halaman~~ | **Selesai 10 Des:** seluruh bab (halaman 11-208) diingest otomatis lewat `app/18_ingest_full_manual.py`: 335 potongan + 15 objek Day-2 = 350 titik. Penandaan sensitif otomatis berbasis kata kunci; laporan tinjauan: `data/reports/day2/full_ingest_report.md`. Tes regresi penuh belum dijalankan (hanya 8 pertanyaan cek cepat). |

## Selesai

| # | Item |
|---|---|
| 6 | Nomor halaman Day-2 memakai indeks PDF, terverifikasi ke PDF |
| 13 | Container Qdrant dan Open WebUI `unless-stopped`; `scripts/start_stack.sh` untuk server MCP |
| 16 | Satu perintah uji: `python app/16_run_all_tests.py` (`--no-llm`, `--only 14 15`) |
| 20 | Penguncian jawaban Open WebUI: aturan di server + prompt sistem + tool terpasang di preset |

## Keputusan manusia (cukup dicatat sebagai asumsi untuk latihan)

| # | Item | Catatan |
|---|---|---|
| 2 | Persetujuan matriks akses (role → access_level) | Asumsi AI; di dunia nyata HR yang menyetujui |
| 3 | Boleh tidaknya `access_denied` menyatakan bahwa sumber terbatas itu ada | Pilihan desain yang dicatat di failure log #10 |
| 4 | Skor evaluasi manual Day-2 diisi AI | Tinjau bila hasilnya dipakai untuk penilaian |
| 5 | Masalah admin LiteLLM (B-10) | Di luar proyek ini |

## Di luar lingkup latihan (catatan bila dibawa ke produksi)

- Autentikasi transport HTTP MCP (sekarang hanya lokal / jembatan Docker).
- Day-4: identitas pemberi persetujuan (`reviewer` masih string) dan aturan "penanya ≠ penyetuju".
- Day-4: checkpointer persisten (sekarang `InMemorySaver`).
- Heuristik sensitivitas HITL berbasis daftar istilah (parafrasa tanpa istilah lolos gerbang; server tetap menegakkan akses).
- Ambang `DAY2_ACCESS_DENIED_MIN_SCORE` (0,65) dan pertanyaan uji parafrasa tambahan (#7); failure log #12 dan #15 dibiarkan "sebagian".
- Pin versi image Open WebUI (sekarang v0.14.0, digest `sha256:e395a164...e5ee6c`).
- Tandai baris audit uji mutasi (`verdict: LEAK`): artefak tes.
- ~~Pembungkus Open WebUI Pipe untuk agent Day-4~~: selesai (`app/day4_agent_service.py` + `integrations/openwebui_day4_pipe.py`).

## Belum diuji

Claude Desktop, tombol Subscribe di MCP Inspector, contoh Flowise. Tidak wajib untuk latihan. (HITL lewat Open WebUI Pipe: **selesai dan diuji pengguna**, mode chat dan mode terminal; lihat langkah pengerjaan Hari 4 bagian 8.)
