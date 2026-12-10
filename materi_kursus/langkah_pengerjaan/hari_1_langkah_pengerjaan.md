# Langkah Pengerjaan Hari 1: Baseline RAG PoC

Dokumen ini mencatat urutan kerja Day-1 sebagaimana dijalankan di proyek `enterprise-document-intelligence`, lengkap dengan hasil yang diverifikasi dan masalah yang ditemui. Teks worksheet lengkap ada di `materi_kursus/day_1.md`.

**Tujuan:** membangun pipeline `PDF → parsing → chunking → Qdrant → RAG → jawaban` dan menemukan batas baseline untuk dokumen multimodal. Dokumen: IIMA HR Policy Manual 2023 (`data/raw/iima_hr_policy.pdf`, 7,5 MB, 208 halaman).

## Ringkasan urutan

| Tahap | Perintah / berkas | Keluaran |
|---|---|---|
| 0. Persiapan | struktur folder, `.venv`, `requirements.txt`, Qdrant, `.env` | lingkungan siap |
| 1. Profil dokumen | manual (worksheet 1) | `data/reports/multi_modal_document_profile.csv` |
| 2. Parsing | `python app/01_parse_pdf.py` | `data/parsed/iima_hr_policy_full.md` (sekitar 594 KB) |
| 3. Subset | `python app/02_create_day1_subset.py` | `data/parsed/iima_hr_policy_day1_subset.md` (sekitar 16 KB, Bab 6) |
| 4. Chunking | `python app/03_create_chunks.py` | `data/chunks/iima_hr_policy_day1_chunks.json` (14 chunk) |
| 5. Indexing | `python app/04_index_qdrant.py` | koleksi `iima_hr_policy_day1` |
| 6. Uji retrieval | `python app/05_test_retrieval.py` | skor dan chunk teratas |
| 7. RAG PoC | `python app/06_run_rag_poc.py` | jawaban dengan chunk sumber |
| 8. Gap analysis | `python app/07_run_gap_questions.py` | `data/reports/day1_gap_analysis.md` |

## Worksheet 0: persiapan lingkungan

1. **Folder:** `data/{raw,parsed,chunks,reports}`, `app`, `prompts`, `docker`.
2. **Virtual environment:** `python -m venv .venv`, lalu `source .venv/bin/activate`. **Selalu pakai `.venv` proyek**, bukan Python anaconda (lihat bagian masalah di bawah).
3. **Dependensi:** `pip install -r requirements.txt` (langchain, qdrant-client, sentence-transformers, docling, openai, python-dotenv, pandas, dll.).
4. **Qdrant:** `docker/docker-compose.yml` (image `qdrant/qdrant`, container `qdrant-day1`, port 6333/6334, penyimpanan `data/qdrant_storage`). Jalankan `docker compose up -d`, cek `curl http://localhost:6333`.
5. **Endpoint LLM:** berkas `.env` berisi `LLM_BASE_URL` (harus berakhiran `/v1`), `LLM_MODEL`, dan `LLM_API_KEY` bila gateway memerlukannya. Cek: `curl -s "$LLM_BASE_URL/models"`. Di proyek ini LLM adalah `Qwen/Qwen3-8B-AWQ` di vLLM.

## Worksheet 1: profil dokumen multimodal

Peserta membaca PDF dan mencatat jenis konten per bagian (narasi, tabel, form, diagram) di `multi_modal_document_profile.csv`. Hasilnya menjadi dasar untuk mengetahui apa yang tidak akan tertangkap baseline.

## Worksheet 2: parsing dan chunking

- **Parsing (Docling):** PDF diubah menjadi Markdown penuh.
- **Subset:** hanya Bab 6 (Leave and Attendance). Pencarian awal bab memakai **heading di awal baris** (`## CHAPTER 6`). Memakai pencarian teks biasa menghasilkan subset yang hanya berisi daftar isi, karena judul bab juga muncul di sana.
- **Chunking baseline:** potongan tetap 1.500 karakter dengan overlap 250, tanpa memperhatikan pasal. Hasilnya 14 chunk dengan kolom `chunk_id`, `document_id`, `document_title`, `content_type`, `chapter_title`, `source_file`, `created_at`, `text`.

## Worksheet 3: indexing dan RAG PoC

- **Embedding:** `BAAI/bge-small-en-v1.5` (model Inggris), dihitung lokal.
- **Indexing:** chunk masuk ke koleksi `iima_hr_policy_day1` di Qdrant.
- **Prompt:** `prompts/rag_baseline_prompt.txt` (jawab hanya dari konteks, sebut id chunk sumber).
- **RAG:** retrieve → bangun konteks → panggil LLM (klien OpenAI) → tampilkan jawaban dan sumber. Logika dipindah ke `app/rag_engine.py` agar dipakai ulang oleh skrip gap analysis.

## Worksheet 4: gap analysis

Delapan pertanyaan (narasi, tabel, form, visual, konteks tidak cukup) dijalankan dan dinilai manual. Hasil di `data/reports/day1_gap_analysis.md`:

| Penilaian | Jumlah | Contoh |
|---|---:|---|
| PASS | 1 | Casual Leave per tahun: 8 hari (benar, sumber chunk benar) |
| PARTIAL | 1 | Terlambat ketiga kali: konsekuensi benar tetapi kata "satu hari kerja (half-day)" kurang tepat |
| NEED_MULTIMODAL | 4 | Qualification AVP-HR, pay level AGM, Personal Data Form, struktur organisasi: ditolak karena tabel/form/diagram tidak ada di subset |
| REFUSE_OK | 2 | Berlaku 2026? dan sesuai hukum Indonesia?: menolak sesuai harapan |

## Keterbatasan yang sengaja dibiarkan

Chunking kasar, embedding bahasa Inggris untuk pertanyaan Indonesia, dan cakupan hanya Bab 6. Ketiganya menjadi bahan perbaikan di Day-2.

## Masalah yang ditemui dan perbaikannya

| Masalah | Penyebab | Perbaikan |
|---|---|---|
| Permintaan ke LLM gagal 404 | `LLM_BASE_URL` tanpa `/v1` | Tambahkan `/v1`; sudah tertulis di worksheet |
| Akses LiteLLM ditolak | API key harus *virtual key* berawalan `sk-` dan diizinkan untuk model di `LLM_MODEL`; nama model memakai alias LiteLLM | Pakai alias model yang benar dan key yang sah (catatan ada di worksheet 0.6 dan 3.2) |
| Subset berisi daftar isi saja | Pencarian teks biasa menemukan daftar isi lebih dulu | Cocokkan heading di awal baris |
| `python` menjalankan anaconda, paket tidak ditemukan | Lingkungan salah | Aktifkan `.venv` sebelum `pip` dan `python` |

## Checklist penutup

Qdrant berjalan; PDF terparsing; subset, chunk (14) dan koleksi `iima_hr_policy_day1` ada; RAG PoC menjawab; profil dokumen dan gap analysis selesai.
