# Langkah Pengerjaan Hari 2: Multimodal-Aware RAG (+ Day-2B)

Mencatat urutan kerja Day-2 dan sesi opsional Day-2B sebagaimana dijalankan, dengan hasil yang terverifikasi di berkas proyek. Teks worksheet: `materi_kursus/day_2.md` dan `day_2_b.md`.

**Tujuan:** meningkatkan baseline Day-1 menjadi pipeline yang sadar jenis konten (narasi, tabel, form, visual), bersitasi halaman PDF, menegakkan akses per peran, menangani PII, divalidasi dengan evaluasi, dan dilengkapi failure log serta checklist tata kelola.

**Konvensi halaman:** semua sitasi memakai **indeks halaman PDF** (halaman cetak + 10), misalnya Casual Leave 5.1.1 = PDF p.79.

## Ringkasan urutan

| Worksheet | Perintah / berkas | Keluaran |
|---|---|---|
| 5. Knowledge object | `python app/08_create_day2_knowledge_objects.py` | `data/objects/iima_day2_knowledge_objects.json` (15 objek) |
| 6. Sitasi dan kontrak respons | `citation_utils.py`, `response_schema.py`, `prompts/rag_multimodal_citation_prompt.txt` | bukti sitasi terstruktur |
| 7. Indexing dan engine | `python app/09_index_day2_qdrant.py`, `rag_engine_day2.py`, `query_classifier.py`, `permission_utils.py`, `llm_utils.py` | koleksi `iima_hr_policy_day2` (15 titik) |
| 7.7 Demo | `python app/10_run_day2_demo.py` | jawaban per jenis pertanyaan |
| 8. Guardrail | `python app/10b_test_guardrails.py` | `data/reports/day2/guardrail_test_report.md` (23/23) |
| 9. Evaluasi | `python app/11_run_day2_evaluation.py` | `day2_evaluation_report.md` (13/13 pemeriksaan otomatis) |
| 9.5/9.6 Tata kelola | `failure_log.md`, `data/governance/day2_governance_checklist.md` | log kegagalan dan checklist |
| 9.7 Capstone | `python app/12_run_capstone_demo.py` | `capstone_demo.md` (11 pertanyaan) |

## Worksheet 5: knowledge object

15 objek tulisan tangan dari dokumen: narasi 7, baris tabel 3, template form 2, kebijakan sensitif 2, keterangan visual 1. Setiap objek memiliki `access_level` (12 `public_internal`, 2 `hr_only`, 1 `manager_only`), metadata dokumen, dan label sitasi. Skrip gagal bila ada objek tanpa `access_level`.

Catatan: level akses (mis. `manager_only` untuk pay level) adalah **asumsi**, bukan isi dokumen (failure log #11).

## Worksheet 6: sitasi dan kontrak respons

Sitasi dibentuk dari metadata (bab, pasal, klausul, halaman PDF). Kontrak respons memuat `answer`, `answer_type`, `citations`, `confidence`, `limitations`, `recommended_action`. Prompt mewajibkan sitasi, nama badan/jabatan tetap Inggris, dan angka dikutip persis.

## Worksheet 7: indexing, routing, izin, LLM

- **Indexing:** koleksi baru `iima_hr_policy_day2`, embedding tetap `BAAI/bge-small-en-v1.5`. Field untuk filter: tipe konten, level akses, prioritas.
- **Query classifier:** daftar kata (batas kata, bukan substring) yang memetakan pertanyaan ke tipe: sensitif, form, tabel, visual, validitas, hukum eksternal. Validitas dan hukum langsung ditolak tanpa LLM.
- **Izin:** matriks peran → level akses; filter dipasang di dalam kueri Qdrant. Peran `external` atau tak dikenal ditolak tanpa pencarian.
- **LLM helper:** menangani Qwen3 (penalaran lebih dulu, lalu jawaban). `LLM_MAX_TOKENS` harus cukup besar.
- **Gerbang `access_denied`:** objek terbatas dianggap "ditanyakan" bila skornya minimal 0,65 (`DAY2_ACCESS_DENIED_MIN_SCORE`). Dikalibrasi pada 15 objek: hit terbatas yang relevan 0,73–0,76, pertanyaan tak terkait maksimal 0,56. Ambang untuk "konteks tidak cukup" tidak bisa dipakai (skor tumpang tindih), jadi LLM yang memutuskan.
- Pipeline dipecah menjadi langkah kecil (`retrieve`, `build_context`, `check_role`, `gate_retrieval`, `ask_llm`, `finalize_answer`) agar `ask_day2()` dan graph Day-2B memakai logika yang sama.

## Worksheet 8: guardrail

Pengujian otomatis 23 kasus: izin (11), injeksi prompt (2), PII (3), validitas (3), review manusia (4). Hasil **23 dari 23 lulus**. Contoh: pay level ditolak untuk `employee`/`external`, dijawab untuk `manager`/`hr_admin`; permintaan mengisi form atau nomor Aadhar atas nama orang ditolak.

## Worksheet 9: evaluasi, failure log, tata kelola, capstone

- **Evaluasi:** 13 pertanyaan di `data/evaluation/day2_evaluation_questions.csv` dengan pemeriksaan otomatis (tipe jawaban, sitasi, kata kunci). Hasil **13 dari 13**. Skor manual (0–5) diisi AI dan **perlu dikonfirmasi manusia**.
- **Failure log:** 15 butir (`data/reports/day2/failure_log.md`). Penting: #3 retrieval lemah untuk pertanyaan Indonesia (embedding Inggris), #5 cakupan hanya 15 dari 208 halaman, #10 `access_denied` mengungkap keberadaan sumber, #11 matriks akses belum disetujui HR.
- **Checklist tata kelola:** `[x]` hanya untuk yang terbukti di proyek; yang belum (persetujuan matriks akses) tetap `[ ]` dengan alasan.
- **Capstone:** 11 pertanyaan, topik terbatas ditunjukkan untuk peran ditolak dan peran diizinkan.

## Sesi opsional Day-2B: REST API + LangGraph

Dibangun di atas objek, koleksi, classifier, dan prompt Day-2, tanpa data baru (starter eksternal tidak dipakai karena akan menimpa hasil Day-2).

1. **LangGraph agent** (`app/day2b_graph.py`): `classify → retrieve → evidence → answer → guardrail`, dengan `trace` per node.
2. **FastAPI** (`app/day2b_api.py`, port 8088): `/health`, `/agent/ask`, dan `/v1/chat/completions` kompatibel OpenAI.
3. **Audit log JSONL** (`app/day2b_audit.py`): satu baris per permintaan di `data/reports/day2b/audit_log.jsonl`.
4. **Klien Streamlit berbahasa Indonesia** (`app/day2b_streamlit_client.py`).
5. **Uji asap:** `python app/13_run_api_smoke_test.py`.

Jalankan: `pip install -r requirements-day2b.txt`, lalu `python app/day2b_api.py`.
Catatan integrasi: `integrations/openwebui_notes.md`; contoh Flowise belum diuji.

## Masalah yang ditemui dan perbaikannya

| Masalah | Perbaikan |
|---|---|
| Nama institusi diterjemahkan ("Board of Governors" menjadi "Dewan Perguruan Tinggi") | Aturan prompt 15; lulus 4 dari 4 run (failure #1) |
| Dokumen kursus memakai nomor halaman cetak, `qdrant.search()` lama, dan 16 objek | Materi diperbarui; blok kode dicek identik dengan berkas proyek (#14) |
| Starter Day-2B akan menimpa hasil Day-2 | Dibangun ulang di atas Day-2 |
| Skor retrieval pertanyaan Indonesia lemah | Dicatat sebagai backlog (embedding multibahasa), belum diperbaiki |
| Jawaban berisi "Answer:" dan blok "Citations:" ganda | Dibersihkan di klien Streamlit; API masih mengembalikan teks mentah (#12, sebagian) |
