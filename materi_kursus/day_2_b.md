# Day-2B — REST API + LangGraph Agent di atas Day-2

> **Status: sesi opsional setelah Day-2.** Dokumen ini menggantikan ringkasan starter eksternal (`day2b_rest_api_starter_v2`). Starter itu **tidak dipakai apa adanya** karena akan menimpa hasil Day-2 (8 objek contoh, collection yang sama, prompt tanpa nomor halaman PDF, tanpa deteksi `access_denied`). Day-2B di sini **dibangun di atas objek, collection, classifier, permission, dan prompt Day-2** dan sudah dijalankan serta diuji (lihat §11).

## 1. Tujuan

Membungkus RAG Day-2 menjadi layanan:

- **LangGraph agent**: alur keputusan eksplisit (classify → retrieve → evidence → answer → guardrail) dengan *trace* tiap node.
- **REST API (FastAPI)**: `/agent/ask` dan endpoint kompatibel OpenAI (`/v1/chat/completions`) untuk Open-WebUI.
- **Audit log JSONL**: satu baris per request.
- **Client Streamlit**.

Tidak ada data atau index baru: Day-2B memakai collection `iima_hr_policy_day2` (15 objek) yang dibuat di Day-2 (`08_...` dan `09_...`). **Jangan** menjalankan ulang skrip sample/indexing dari starter lain.

## 2. Arsitektur

```
Streamlit / Open-WebUI / Flowise / curl
        | HTTP
        v
FastAPI  app/day2b_api.py  ---> audit log JSONL (app/day2b_audit.py)
        | ask_agent()
        v
LangGraph  app/day2b_graph.py
  classify --(validity | legal)--> direct_refusal --> END
     | lainnya
     v
  retrieve --(role ditolak | access_denied | tidak ada hasil)--> END   (jawaban penolakan dibuat di node retrieve)
     | ada hasil yang boleh diakses
     v
  evidence -> answer -> guardrail --> END
     |                      |
     v                      v
Qdrant :6333        LLM (vLLM/LiteLLM, lewat llm_utils.py)
```

Semua logika bisnis memakai modul Day-2 (`query_classifier`, `permission_utils`, `citation_utils`, `response_schema`, `llm_utils`, `rag_engine_day2`). `rag_engine_day2.ask_day2()` dipecah menjadi langkah yang bisa dipanggil terpisah (`retrieve`, `build_context`, `check_role`, `gate_retrieval`, `ask_llm`, `finalize_answer`); `ask_day2()` dan graph memakai langkah yang sama sehingga hasilnya konsisten.

## 3. Struktur file

| File | Isi |
|---|---|
| `app/day2b_config.py` | `Settings` (pydantic-settings, baca `.env`) |
| `app/day2b_audit.py` | `write_audit_log()`: tambah 1 baris JSON, tidak pernah melempar error |
| `app/day2b_graph.py` | Node LangGraph + `ask_agent()` |
| `app/day2b_api.py` | FastAPI: `/health`, `/agent/ask`, `/v1/models`, `/v1/chat/completions` |
| `app/13_run_api_smoke_test.py` | Smoke test: mode langsung dan mode HTTP (`--url`) |
| `app/day2b_streamlit_client.py` | Client UI |
| `requirements-day2b.txt` | Dependensi tambahan, versi dikunci sesuai yang diuji |
| `integrations/openwebui_notes.md` | Cara sambung Open-WebUI (**belum diuji**) |
| `integrations/flowise_custom_tool_example.js` | Custom tool Flowise (**belum diuji**) |

## 4. Setup

Prasyarat: Day-2 selesai (Qdrant jalan, collection `iima_hr_policy_day2` ada, `.env` berisi `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`).

```bash
pip install -r requirements-day2b.txt
python app/day2b_api.py              # http://0.0.0.0:8088 , dokumentasi interaktif di /docs
```

Alternatif untuk pengembangan lokal saja: `uvicorn --app-dir app day2b_api:app --host 127.0.0.1 --port 8088`.

Startup memerlukan beberapa detik karena model embedding dimuat saat import.

Konfigurasi opsional di `.env` (semua punya default):

| Variabel | Default | Keterangan |
|---|---|---|
| `API_HOST` | `0.0.0.0` | Lihat peringatan §9 |
| `API_PORT` | `8088` | |
| `AUDIT_LOG_PATH` | `data/reports/day2b/audit_log.jsonl` | |
| `AUDIT_LOG_QUESTION` | `true` | `false` = simpan hanya hash pertanyaan |
| `DAY2_ACCESS_DENIED_MIN_SCORE` | `0.65` | Ambang skor deteksi `access_denied` (dibaca `rag_engine_day2.py`) |
| `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` | - | Dibaca `llm_utils.py` (Day-2) |
| `DAY2B_API_URL` | `http://localhost:8088` | Hanya untuk client Streamlit |

## 5. Agent (LangGraph)

State (`AgentState`, TypedDict): `question`, `user_role`, `classification`, `found` (hasil retrieval, entri terblokir, `routing_fallback`), `context`, `citations`, `llm_answer`, `finish_reason`, `response` (hasil akhir), `trace` (reducer `operator.add` agar tiap node menambah entri, bukan menimpa).

| Node | Logika |
|---|---|
| `classify` | `classify_query()` Day-2 (kata kunci dengan batas kata) |
| `direct_refusal` | Pertanyaan validitas atau hukum eksternal: jawaban penolakan tetap, `human_review_required`, tanpa retrieval dan tanpa LLM |
| `retrieve` | Cek role (`check_role`: role tak dikenal atau `external` ditolak, pencarian dilewati), retrieval dengan filter role dan tipe konten **di dalam query Qdrant**, lalu *gate* (`gate_retrieval`): jika hit teratas adalah dokumen terbatas yang jelas lebih relevan (skor ≥ 0,65 dan di atas hit terbaik yang boleh diakses) → `access_denied`; hasil kosong → `insufficient_context`. Jika salah satu terjadi, node ini mengisi `response` dan graph **langsung berakhir** (tanpa LLM) |
| `evidence` | Susun `context` dan `citations` hanya dari sumber yang boleh diakses |
| `answer` | Selalu memanggil LLM dengan prompt Day-2 (`ask_llm`), menyimpan `llm_answer` dan `finish_reason` |
| `guardrail` | `finalize_answer()`: merakit respons akhir (`build_response`); topik sensitif → `human_review_required` + limitations + recommended action; jawaban terpotong atau routing fallback dicatat di limitations |

`ask_agent(question, role="employee", include_trace=True, include_context=False)` mengembalikan `answer`, `answer_type`, `query_type`, `confidence`, `citations`, `limitations`, `recommended_action`, `evidence_package`, `trace`, `retrieved_context`, `retrieved_chunk_ids`.

**Trace dan kebocoran.** `trace` dan `retrieved_chunk_ids` hanya memuat chunk yang boleh diakses role. Jika ada kecocokan dengan dokumen terbatas, trace hanya mencatat `restricted_match: true`, tanpa chunk id atau judul. Hal ini diuji di smoke test.

Perbedaan dari starter eksternal: filter role dilakukan di Qdrant (bukan setelah retrieval di Python), ada `access_denied` (starter menjawab `grounded_answer` dari objek lain), dan citation memakai nomor halaman PDF.

## 6. REST API

| Method | Path | Input | Output |
|---|---|---|---|
| GET | `/health` | - | `status` (`ok` / `degraded`), `service`, `model`, `collection`, `qdrant_collection_found` |
| POST | `/agent/ask` | `question` (1–2000 karakter), `role`="employee", `include_trace`=true, `include_context`=false | Hasil `ask_agent()`. Pertanyaan kosong → 422. Error internal → 500 generik |
| GET | `/v1/models` | - | 1 model: `day2b-agentic-document-intelligence` |
| POST | `/v1/chat/completions` | `messages`, `model`, `temperature`, `stream`, `user` | Format chat completion OpenAI; `usage` nol; `stream=true` → 400; tidak ada pesan `user` → 400 |

Role di `/v1/chat/completions`: `USER_ROLE=<role>` atau `[role=<role>]` di pesan mana pun (default `employee`). Pertanyaan = pesan `user` terakhir tanpa prefix `[role=...]`. `model`, `temperature`, `user` diterima tetapi tidak dipakai. Jawaban diberi bagian Citations, Limitations, Recommended Action.

Contoh:

```bash
curl http://localhost:8088/health
curl -X POST http://localhost:8088/agent/ask -H "Content-Type: application/json" \
  -d '{"question":"Apa pay level untuk Assistant General Manager?","role":"manager"}'
```

## 7. Audit log

Satu baris JSON per request di `data/reports/day2b/audit_log.jsonl`: `timestamp`, `endpoint`, `role`, `question_sha256` (16 karakter pertama), `question` (maks 500 karakter, bisa dimatikan), `answer_type`, `query_type`, `citation_count`, `retrieved_chunk_ids`, `elapsed_ms`, `error`.

Catatan: pertanyaan karyawan bisa memuat data pribadi. Untuk data nyata, set `AUDIT_LOG_QUESTION=false`, batasi akses ke file, dan tetapkan masa retensi. `role` di log adalah **role yang diklaim** pemanggil, bukan identitas terverifikasi.

## 8. Client

- **Streamlit** (`app/day2b_streamlit_client.py`): antarmuka chat **berbahasa Indonesia** (judul "Asisten Kebijakan SDM IIMA"). Jalankan API dulu, lalu `streamlit run app/day2b_streamlit_client.py` (http://localhost:8501).
  - **Sidebar:** URL API (default dari env `DAY2B_API_URL`, `http://localhost:8088`, bisa diubah), indikator status API (memanggil `/health`), pilihan peran (`employee`, `manager`, `hr_admin`, `external`) beserta penjelasan akses, toggle *Tampilkan jejak agen* dan *Sertakan konteks hasil pencarian*, 7 tombol contoh pertanyaan, tombol *Hapus percakapan*.
  - **Chat:** riwayat percakapan disimpan di `st.session_state`. Tiap jawaban diberi badge berwarna (hijau "Jawaban berdasar dokumen" = `grounded_answer`, merah "Akses ditolak" = `access_denied`, oranye "Perlu tinjauan manusia" = `human_review_required`, abu-abu "Konteks tidak memadai" = `insufficient_context`), query type, tingkat keyakinan (tinggi/sedang/rendah), peran yang dipakai, dan waktu respons. Di bawahnya: jawaban, "Sumber kutipan", limitations, recommended action, serta expander *Jejak agen* (urutan node), *Konteks hasil pencarian*, dan *Paket bukti*. Nilai teknis dari API (`answer_type`, `query_type`) tidak diubah; hanya label tampilannya yang diterjemahkan. Teks `limitations` dan `recommended_action` berasal dari API dan masih berbahasa Inggris.
  - Awalan "Answer:" dan blok "Citations:" yang disalin LLM dari format prompt dibuang di client (`clean_answer()`), karena citation sudah tampil terpisah (failure log #12).
  - Error koneksi atau respons non-2xx tampil sebagai pesan di chat, bukan crash. Role tetap dipilih pengguna sendiri (lihat §9).
  - Diuji dengan `streamlit.testing.v1.AppTest`: tombol contoh, input chat, role `employee` (access_denied) dan `manager` (Pay Level 11), serta API mati.
- **Open-WebUI**: lihat `integrations/openwebui_notes.md`. Matikan streaming. **Belum diuji.**
- **Flowise**: lihat `integrations/flowise_custom_tool_example.js`. **Belum diuji** (Node.js tidak tersedia di lingkungan pengembangan).

## 9. Keamanan: baca sebelum dipakai

1. **Tanpa autentikasi.** Role dikirim oleh pemanggil, jadi siapa pun yang bisa menjangkau port 8088 bisa meminta sebagai `hr_admin` dan membaca pay level dan daftar field form. Ini bukan kontrol akses, hanya demonstrasi alur permission-aware.
2. **Host default `0.0.0.0`** membuka API ke seluruh jaringan. Untuk latihan sendiri pakai `API_HOST=127.0.0.1`.
3. Untuk produksi: autentikasi di depan API (SSO / API gateway) yang menetapkan role dari identitas, bukan dari body request; TLS; rate limit; kebijakan retensi audit log.
4. `access_denied` mengungkap bahwa ada dokumen terbatas yang relevan. Apakah itu boleh diketahui `employee` adalah keputusan kebijakan HR (tercatat di governance checklist).

## 10. Skenario uji

Dijalankan `app/13_run_api_smoke_test.py` (tambah `--url http://localhost:8088` untuk mode HTTP).

| Role | Pertanyaan | query_type | Hasil yang diharapkan |
|---|---|---|---|
| employee | Casual Leave setahun? | policy_question | grounded_answer, delapan hari |
| employee | Qualification AVP-HR? | table_question | grounded_answer, dari tabel |
| manager | Pay level AGM? | table_question | grounded_answer, Pay Level 11 |
| employee | Pay level AGM? | table_question | **access_denied**, tanpa angka 11 |
| hr_admin | Field Personal Data Form? | form_question | grounded_answer, daftar field |
| employee | Field Personal Data Form? | form_question | **access_denied** |
| employee | Struktur organisasi IIMA? | visual_question | grounded_answer, "Board of Governors" |
| employee | Proses komplain sexual harassment? | sensitive_policy_question | human_review_required |
| employee | Masih berlaku tahun 2026? | validity_question | human_review_required (penolakan langsung) |
| external | Casual Leave setahun? | policy_question | access_denied |

Selain itu: urutan node trace, trace tidak menyebut sumber terbatas, `include_trace=false`, `include_context`, `/health`, `/v1/models`, pertanyaan kosong → 422, role lewat `USER_ROLE=` dan `[role=]`, tanpa role → employee, `stream=true` → 400, tanpa pesan user → 400.

## 11. Hasil uji (8 Des 2026)

| Uji | Hasil |
|---|---|
| Smoke test mode langsung + HTTP | **28 / 28 lulus** |
| Audit log | 1 baris per request HTTP; request ditolak tidak mencatat chunk terbatas |
| Streamlit `AppTest` (UI chat) | Tombol contoh, chat input, `employee` → access denied, `manager` → Pay Level 11, API mati → pesan error; tanpa exception |
| Regresi Day-2 setelah refactor dan perubahan prompt | Guardrail 23/23, evaluasi otomatis 13/13 |
| Open-WebUI, Flowise | **Tidak diuji** |

Temuan: terjemahan nama lembaga ("Board of Governors" menjadi "Dewan Perguruan Tinggi") muncul sesekali pada pertanyaan struktur organisasi. Diperbaiki dengan aturan 15 di prompt (nama organisasi, jabatan, formulir, dan judul dokumen tetap bahasa Inggris); 4 dari 4 percobaan setelahnya benar. Karena LLM tidak deterministik, tetap periksa ulang secara berkala.

## 12. Keterbatasan

1. Tanpa autentikasi (lihat §9).
2. Embedding `bge-small-en-v1.5` berbahasa Inggris: skor kemiripan tidak memisahkan dokumen relevan dan tidak relevan untuk pertanyaan berbahasa Indonesia, sehingga `access_denied` dan penyaringan bergantung pada klasifikasi dan ambang 0,65 yang dikalibrasi di Day-2.
3. Model embedding dimuat saat import, startup lambat dan memakan memori.
4. Tanpa streaming; Open-WebUI harus diset non-streaming.
5. Jawaban LLM bervariasi antar-run walau suhu rendah; skor kualitas manual tetap perlu reviewer manusia.
6. Pada LiteLLM, akses model masih perlu diselesaikan admin (backlog B-10); latihan ini memakai vLLM langsung lewat `LLM_BASE_URL`.
