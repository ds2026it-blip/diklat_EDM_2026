# Langkah Pengerjaan Hari 4: Agent LangGraph + HITL dan Penguncian Jawaban

Catatan kerja 10 Desember 2026. Handout: `materi_kursus/day_4.md`. Backlog: `data/governance/backlog.md`.

**Tujuan hari ini:** (1) menyesuaikan handout Day-4 dengan progres Day-1 sampai Day-3, (2) membangun agent LangGraph yang menjadi client MCP dengan gerbang *human-in-the-loop*, (3) mengunci jawaban Open WebUI agar hanya berasal dari konteks RAG.

## Ringkasan urutan

| # | Pekerjaan | Hasil |
|---|---|---|
| 1 | Menyalakan ulang Qdrant, Open WebUI, server MCP (mesin sempat restart) | 15 titik utuh; Open WebUI 200; MCP di 172.17.0.1:8090 |
| 2 | Analisis dan penulisan ulang `materi_kursus/day_4.md` | Hari 5 → Hari 4; SSE → Streamable HTTP/stdio; HITL `interrupt()` |
| 3 | Membangun `app/day4_mcp_agent.py` | semula alur deterministik; **diubah atas permintaan menjadi agent ReAct berbasis LLM** (agent → HITL → tool MCP → agent) |
| 4 | Menulis `app/15_run_day4_test.py` | **11 dari 11** lulus (3 lari berturut-turut) |
| 5 | Menyusun backlog `data/governance/backlog.md` | 17 butir awal, kini 20 |
| 6 | Dokumentasi langkah kerja Hari 1–3 di folder ini | 3 berkas |
| 7 | Mengunci jawaban Open WebUI ke konteks RAG | aturan di server + prompt sistem preset |
| 8 | Agent Day-4 di dalam Open WebUI lewat Pipe, HITL lewat chat atau terminal | layanan `app/day4_agent_service.py` + `integrations/openwebui_day4_pipe.py` (bagian 8) |

## 1. Menyalakan ulang layanan

Setelah mesin restart, container Qdrant dan Open WebUI berstatus exit 255 dan server MCP tidak berjalan.
`docker start qdrant-day1 open-webui`, lalu server MCP HTTP: `MCP_USER_ROLE=employee python app/base_mcp_server.py --transport http --host 172.17.0.1 --port 8090`. Diverifikasi: koleksi `iima_hr_policy_day2` berisi 15 titik, container dapat menjangkau server MCP.

## 2. Penyesuaian handout Day-4

Ketidaksesuaian starter dan perbaikannya:

| Starter | Masalah | Perbaikan |
|---|---|---|
| "Hari 5 Sesi 2 / H5-S2" | Bukan hari ke-4 | Hari 4 Sesi 2 (H4-S2) |
| Server SSE `localhost:8000/sse` | Server Day-3 tidak punya endpoint SSE | `fastmcp.Client` lewat stdio atau `http://host:8090/mcp` |
| HITL hanya `print` | Tidak menghentikan alur | `interrupt()` + checkpointer; keputusan masuk audit log |
| LLM `aix.ruangbelajarinixindo.id` | Bukan LLM proyek | Mengikuti `.env` (Day-1) |
| "ReAct agent" | Versi pertama saya membuatnya deterministik (klasifikasi → gerbang → tool) karena LLM 8B dianggap kurang andal memilih tool | **Dikoreksi atas permintaan pengguna:** LLM tetap yang memilih tool (ReAct). Kehandalan dijaga prompt sistem, aturan penguncian dari server, dan tes perilaku; gerbang HITL tetap berbasis aturan |
| Nama `solution_mcp_langgraph_hitl.py` | Tidak konsisten | `app/day4_mcp_agent.py` |

## 3. Agent ReAct LangGraph + HITL (`app/day4_mcp_agent.py`)

Alur: `agent` (LLM) → `hitl_gate` → `mcp_tools` → kembali ke `agent`, sampai LLM menjawab (maksimal 5 langkah).

- **agent:** LLM Day-1 (Qwen3-8B) menerima tiga tool MCP (`search_policy_documents`, `ask_policy`, `get_current_datetime`) dalam format function calling dan memutuskan sendiri tool dan argumennya. `run_security_drill` sengaja tidak ditawarkan. Prompt sistemnya sama dengan preset Open WebUI (`prompts/openwebui_system_prompt.txt`), jadi aturan "hanya dari hasil tool, kalau tidak ada katakan *Saya tidak tahu*" berlaku juga di sini.
- **hitl_gate:** sebelum tool dieksekusi, `query_classifier` Day-2 memeriksa pertanyaan **dan argumen tool pilihan LLM** (ditambah topik gaji/pay level). Bila sensitif, `interrupt()` menghentikan graph; dilanjutkan dengan `Command(resume={"approved": ..., "reviewer": ...})`. Keputusan ditulis ke audit log (`hitl:decision`, termasuk daftar tool). Keputusan "perlu persetujuan" dibuat oleh aturan, bukan LLM, sehingga LLM tidak bisa melewatinya.
- **mcp_tools:** memanggil tool lewat client MCP (diteruskan di `config["configurable"]`, bukan di state); error tool dikembalikan ke LLM sebagai teks.
- **Prinsip:** HITL adalah gerbang review, **bukan otorisasi**. Peran tetap milik server MCP.
- **Perbaikan kecil:** `Tool.inputSchema` memunculkan `FastMCPDeprecationWarning`; diganti `input_schema` (mcp 2.x).

Contoh perilaku (CLI): "Casual Leave per tahun" → LLM memanggil `search_policy_documents({"query": "casual leave"})`, jawaban 8 hari; "jam berapa di Jakarta" → `get_current_datetime`; "pengaduan pelecehan seksual" → LLM memilih kueri Inggris "sexual harassment reporting procedure", gerbang berhenti, ditolak → server tidak dipanggil.

## 4. Pengujian otomatis

`python app/15_run_day4_test.py` (in-process, engine dimuat sekali): 11 pemeriksaan. Karena LLM yang memilih tool, tes memeriksa **perilaku** (tool terpanggil atau tidak, HITL berhenti atau tidak, isi jawaban), bukan urutan langkah. Isinya: kueri biasa; pemilihan `get_current_datetime`; HITL berhenti dan pemeriksa melihat pertanyaan dan tool; setuju; audit log; tolak (jumlah panggilan tool = 0); pay level `employee` (tetap `access_denied`, angka tidak bocor) dan `manager` (pay level 11, p.37); di luar cakupan ("tidak tahu"); pertanyaan campuran cuti ayah vs hukum Indonesia (tanpa UU). Tiga lari berturut-turut: 11/11.

## 5. Backlog

Disusun di `data/governance/backlog.md` dalam tiga tingkat (P1 keputusan/verifikasi, P2 sebelum dipakai di luar kelas, P3 kerapian), dengan pemilik per butir (Tim atau Manusia) dan daftar yang belum diuji.

## 6. Mengunci jawaban Open WebUI ke konteks RAG

**Masalah (dilaporkan pengguna):** pertanyaan "perbedaan cuti ayah di IIMA dengan hukum Indonesia" dijawab panjang dan bebas: mencampur UU Ketenagakerjaan No. 13/2003, praktik perusahaan lain, dan saran umum yang tidak ada di manual.

**Reproduksi dan akar masalah:**
- `ask_policy` sudah benar: menolak sebagai `human_review_required` (pertanyaan hukum eksternal).
- `search_policy_documents` mengembalikan pasal 5.7.1 (paternity leave 15 hari). Model Open WebUI memakai passage itu lalu **menambahkan pengetahuannya sendiri**. Server MCP tidak bisa memaksa model klien; ia hanya bisa memberi instruksi.

**Perbaikan, dua lapis:**

1. **Di server (berlaku untuk klien mana pun)** pada `day3_mcp_server.py` dan `base_mcp_server.py` (isi sama): konstanta `GROUNDING_RULE` dimasukkan ke `instructions` server, deskripsi kedua tool, dan setiap hasil pencarian (`usage_rule`). Isinya: jawab hanya dari passage; jangan menambah fakta/hukum dari pengetahuan sendiri; bila tidak terjawab katakan "Saya tidak tahu: informasi ini tidak ada di IIMA HR Policy Manual 2023."; sitasi tiap klaim; manual berbahasa Inggris, jadi cari dengan kata kunci Inggris.
2. **Di Open WebUI:** prompt sistem `prompts/openwebui_system_prompt.txt` dipasang di preset model (Workspace → Models; Function Calling = Native; temperature 0,2; lampirkan tool MCP). Langkah lengkap di `integrations/openwebui_notes.md`.

**Pengukuran** (simulasi alur tool ala Open WebUI terhadap Qwen3-8B, tanpa dan dengan prompt):

| Pertanyaan | Hanya aturan server | Server + prompt sistem |
|---|---|---|
| Cuti ayah vs hukum Indonesia | Tidak ada lagi jawaban bebas hukum Indonesia; menyebut bahwa informasi hukum tidak ada | Sama, dalam bahasa Indonesia dengan sitasi PDF p.83 |
| Berapa hari cuti ayah | 15 hari, sitasi benar | 15 hari, sitasi benar |
| Cuti melahirkan | Jawaban Inggris dan tautan sitasi palsu `example.com` | Bahasa Indonesia, 180 hari, sitasi benar |
| Aturan cuti sakit | Mengarang "Sick leave (Casual Leave)" | "Saya tidak tahu" (benar: tidak ada di 15 objek) |
| Resep nasi goreng (putaran awal) | "Saya tidak tahu" | "Saya tidak tahu" dengan alasan di luar cakupan |

**Temuan sampingan:** sebelum petunjuk kata kunci Inggris ditambahkan, "Berapa hari cuti ayah?" dijawab "tidak tahu" padahal pasalnya ada, karena retrieval kata Indonesia ke manual Inggris lemah (failure #3). Dimitigasi dengan petunjuk, perbaikan sebenarnya masuk backlog (#18). Qwen3 juga mengembalikan jawaban kosong bila thinking dimatikan (keluaran masuk `reasoning`), sama seperti catatan Day-2.

**Verifikasi setelah perubahan:** `14_run_mcp_test.py` lulus semua (66/66 dengan LLM), `15_run_day4_test.py` 7/7; server MCP HTTP di-restart agar Open WebUI memakai aturan baru. Baris "Traceback" di keluaran tes MCP berasal dari `ResourceError` yang sengaja dipicu tes id terlarang; bukan kegagalan.

**Batas:** ini kontrol berbasis prompt, bukan jaminan. Kunci keras: hanya aktifkan tool `ask_policy` (keluarannya sudah dijaga guardrail) atau pakai endpoint Day-2B `/v1/chat/completions`.

**Verifikasi di Open WebUI nyata (10 Des):** jawaban pertama "Saya tidak tahu" untuk "berapa lama maternity leave?" ternyata bukan salah prompt: audit log tidak memuat satu pun panggilan dari Open WebUI, dan database Open WebUI menunjukkan preset hanya berisi prompt sistem (tanpa tool terpasang, Function Calling bukan Native, kapabilitas web search dan code interpreter masih aktif). Koneksi MCP yang terdaftar di Admin Panel belum otomatis dipakai; tool harus dipasang di preset (atau di-toggle per chat). Setelah dipasang dan kapabilitas dimatikan, jawaban berbasis IIMA dikonfirmasi pengguna, dan audit log mencatat `mcp:search_policy_documents` (11:08:34, kueri "paternity leave", peran `employee`).

## 7. Backlog lanjutan (10 Des)

- **#6 Nomor halaman Day-2:** ternyata sudah dikonversi; yang dilakukan adalah verifikasi ke PDF 208 halaman. Pasal naratif cocok kata demi kata (p.63, 78, 79, 80, 83); objek tabel, form, dan visual dicek lewat istilah khas (Scales of Pay hanya di p.5 dan p.37; Joining Report di p.50; Board of Governors di p.14). Tidak ada yang salah.
- **#13 Restart:** `qdrant-day1` dan `open-webui` kini `unless-stopped`. Skrip `scripts/start_stack.sh [role]` menyalakan container dan server MCP HTTP (idempoten; mengenali server yang sudah berjalan).
- **#14 Pin image:** versi Open WebUI v0.14.0 dan digest-nya dicatat di backlog; container belum dibuat ulang.

- **#16 Satu perintah uji:** `app/16_run_all_tests.py` menjalankan 10b, 11, 13, 14, 15 sebagai proses terpisah, menyimpan log per tes, dan keluar 0 hanya bila semuanya lulus. Sebelumnya 10b dan 11 selalu berakhir "sukses" walau ada kegagalan; keduanya kini memberi kode keluar yang benar. Runner diuji dengan tes palsu yang gagal (exit 1, ditandai FAIL). Lari penuh 10 Des: 5 dari 5 lulus (95 + 82 + 78 + 290 + 62 detik). Opsi: `--no-llm`, `--only <id>`.

- **#18 Retrieval kata Indonesia:** diukur dulu dengan `app/17_eval_retrieval.py` dan 30 pertanyaan berlabel (`data/evaluation/retrieval_questions_id.csv`): kueri Indonesia langsung hit@1 43% / hit@3 60%; setelah LLM menerjemahkan kueri ke Inggris 87% / 100% (batas atas dengan kueri Inggris asli: 100%). Dipasang di `rag_engine_day2.py` (`search_text()`, dengan cadangan ke kueri asli bila terjemahan gagal; matikan dengan `DAY2_TRANSLATE_QUERY=false`). Cukup diuji langsung ("cuti ayah" kini menemukan pasal paternity, skor 0,80); regresi penuh tidak dilanjutkan karena ini proyek latihan.
- **Backlog diringkas:** butir setingkat produksi (autentikasi HTTP, checkpointer persisten, identitas pemberi persetujuan, dll.) dipindah ke "di luar lingkup latihan".

## 8. Agent Day-4 di Open WebUI lewat Pipe (HITL di chat atau di terminal)

Sampai bagian 7, agent LangGraph hanya bisa dijalankan dari CLI, sedangkan Open WebUI memakai jalur lain. Bagian ini menyambungkan keduanya dan menjawab pertanyaan peserta: "bagaimana memakai agent Day-4 dari Open WebUI?"

### 8.1 Dua jalur yang berbeda (penting untuk dipahami)

| | Jalur A: Open WebUI → MCP langsung | Jalur B: Open WebUI → Pipe → agent Day-4 |
|---|---|---|
| Siapa agent-nya | LLM Open WebUI sendiri (native function calling) | Graph LangGraph di host |
| Gerbang HITL | **Tidak ada** | **Ada** (`hitl_gate` + `interrupt()`) |
| Pengaman | prompt sistem + `access_denied` dari server | HITL + prompt sistem + `access_denied` |
| Cara memilih | model preset Qwen + tool "RAG IIMA" | model "IIMA Day-4 Agent (HITL)" |
| Tanda di chat | "Explored ..._search_policy_documents" | prompt "[HITL] ... Setujui?" dan baris `langkah: agent → hitl_gate → ...` |

Ringkasnya: jalur A mengandalkan kepatuhan LLM pada prompt; jalur B menaruh gerbang deterministik (kode, bukan prompt) di depan tool.

### 8.2 Masalah desain: Pipe berjalan di dalam container

Pipe (Function) Open WebUI dieksekusi **di dalam container Docker**. Container itu tidak punya `langgraph`, `fastmcp`, `sentence-transformers`, maupun kode proyek, dan tidak seharusnya diisi semuanya. Solusinya dua bagian tipis:

```
Open WebUI (Docker)                          Host
┌──────────────┐   POST /chat   ┌───────────────────────┐   MCP    ┌──────────────┐
│ Pipe (tipis) │ ─────────────► │ day4_agent_service.py │ ───────► │ server MCP   │
│  ~40 baris   │ ◄───────────── │  FastAPI + LangGraph  │  :8090   │ Day-3        │
└──────────────┘   balasan      └───────────────────────┘          └──────────────┘
                                         │ LLM Day-1 (Qwen3)
```

- **Layanan** `app/day4_agent_service.py` (FastAPI, `172.17.0.1:8091`): memanggil `run_question(...)` dari `day4_mcp_agent.py` tanpa mengubahnya, dengan `fastmcp.Client` ke `http://172.17.0.1:8090/mcp`.
- **Pipe** `integrations/openwebui_day4_pipe.py`: hanya mengirim `{chat_id, message}` ke `http://host.docker.internal:8091/chat` dan menampilkan balasannya.

Konsep yang dipelajari: batas proses. Kode yang butuh dependensi berat tinggal di host; sisi Docker cukup berupa adaptor HTTP.

### 8.3 Bagaimana `interrupt()` bisa bekerja di chat

Chat itu satu arah (pesan masuk, balasan keluar), padahal `interrupt()` perlu keputusan **di tengah** proses. Trik yang dipakai: `run_question` menerima fungsi `approver` (sudah ada sejak Day-4). Layanan mengisinya dengan dua versi:

**Mode `chat` (default).**
1. Pesan pertama memulai `run_question` sebagai *asyncio task* per `chat_id`.
2. Saat graph berhenti di `hitl_gate`, `approver` menyimpan prompt, membuat `asyncio.Future`, mengisyaratkan "terjeda" lalu menunggu `Future` itu.
3. Layanan membalas prompt "Setujui? Balas ya atau tidak" dan permintaan HTTP selesai; task tetap hidup di memori.
4. Pesan berikutnya dari chat yang sama ("ya"/"tidak") mengisi `Future`; task melanjutkan graph (`Command(resume=...)`) dan balasan akhirnya dikirim.
5. Bila tidak ada jawaban 600 detik, dianggap ditolak.

**Mode `terminal`** (`--hitl terminal` atau `DAY4_HITL=terminal`). `approver` mencetak pertanyaan dan tool yang akan dipanggil di terminal layanan, lalu `input("Setujui? [y/N] ")` lewat `asyncio.to_thread`. Chat Open WebUI menunggu (permintaan HTTP tertahan) sampai keputusan diketik. Reviewer tercatat `terminal-supervisor` di audit log. Cocok untuk demo: penanya di browser, supervisor di terminal.

Alasan tidak mengubah `day4_mcp_agent.py`: pola `approver` sudah memisahkan "cara meminta keputusan" dari "logika graph". Itu contoh desain yang memudahkan penggantian antarmuka (CLI, chat, terminal).

### 8.4 Langkah pemasangan

1. Pastikan server MCP HTTP hidup (`scripts/start_stack.sh [role]`).
2. Jalankan layanan agent:
   - mode chat: otomatis lewat `scripts/start_stack.sh` (latar belakang), atau
   - mode terminal (harus di terminal sendiri karena butuh `input()`):
     `DAY4_ROLE=hr_admin .venv/bin/python app/day4_agent_service.py --hitl terminal`
3. Di Open WebUI: **Admin Panel → Functions → +**, tempel seluruh `integrations/openwebui_day4_pipe.py`, simpan.
4. **Aktifkan toggle** fungsi itu (lihat jebakan 1).
5. Chat baru, pilih model **IIMA Day-4 Agent (HITL)**, tanyakan: "Apa pay level untuk Assistant General Manager?"

Variabel lingkungan layanan: `DAY4_MCP_URL` (default `http://172.17.0.1:8090/mcp`), `DAY4_ROLE` (label audit, default `employee`), `DAY4_HITL` (`chat` atau `terminal`). Opsi CLI: `--host`, `--port`, `--hitl`.

### 8.5 Hasil uji

| Uji | Hasil |
|---|---|
| Dua giliran HTTP (curl) mode chat: pertanyaan pay level → balas "ya" | Giliran 1: prompt HITL; giliran 2: jawaban dengan `langkah: agent → hitl_gate → mcp_tools → agent` |
| Open WebUI, model Pipe, role server `employee` | Prompt HITL tampil di chat; setelah "ya" hasilnya `access_denied` (benar: HITL bukan otorisasi) |
| Open WebUI, jalur langsung Qwen, role `employee` | "Saya tidak tahu" tanpa prompt HITL (jalur A tidak punya gerbang) |
| Server MCP diganti ke `hr_admin`, uji pay level AGM | Pencarian mengembalikan `IIMA-HR-PAYLEVEL-AGM`; dikonfirmasi berfungsi oleh pengguna |
| Mode terminal (`--hitl terminal`), pertanyaan dari Open WebUI, jawaban `y` di terminal | Dikonfirmasi berfungsi oleh pengguna |

Demo CLI dua jalur HITL pada pertanyaan yang sama (role `manager`): `--auto approve` → agent → hitl_gate (disetujui) → mcp_tools → agent; `--auto reject` → agent → hitl_gate (ditolak) → selesai, **0 panggilan tool**, jawaban `hitl_rejected`.

### 8.6 Mengganti peran server MCP

Peran ditentukan **per proses server** (`MCP_USER_ROLE`), bukan per pengguna chat. Mengganti peran = mematikan server dan menyalakannya lagi:

```
kill <PID>                       # PID dari: ss -ltnp | grep :8090  (jangan pakai pkill -f)
scripts/start_stack.sh hr_admin  # peran tertinggi; tunggu sekitar 15 detik engine memuat
```

Dampak: karena HTTP tidak punya autentikasi, **semua** klien di mesin ini ikut berperan sama. Pada `hr_admin`, tool `run_security_drill` ikut terlihat di jalur A (agent Day-4 aman karena tidak memasukkannya ke `ALLOWED_TOOLS`). Kembalikan ke `employee` setelah demo.

Pelajaran dari pertanyaan pay level: "Apa isi pay level untuk manager?" dijawab "tidak tahu" bahkan sebagai `hr_admin`/`manager`, karena manual hanya memuat baris *Assistant General Manager* (pay level 11), bukan "Manager" umum. Itu grounding yang benar, bukan bug. Pertanyaan uji yang sesuai: "Apa pay level untuk Assistant General Manager?"

### 8.7 Jebakan yang ditemui

1. **Model Pipe tidak muncul di daftar.** Fungsi yang baru dibuat berstatus nonaktif. Log Open WebUI hanya menunjukkan `POST /api/v1/functions/create`, tanpa permintaan toggle. Solusi: aktifkan toggle di Admin Panel → Functions (dan "Global" bila ada), lalu refresh keras.
2. **Pembuatan judul chat memanggil Pipe.** Open WebUI memakai model yang sama untuk judul dan tag. Pipe memeriksa argumen `__task__` dan, bila ada, langsung membalas "Chat IIMA" supaya agent (dan HITL) tidak terpicu untuk tugas latar belakang.
3. **Container tidak bisa memakai dependensi proyek.** Itu alasan arsitektur dua bagian di 8.2, bukan menambah `requirements:` berat di Pipe.
4. **Layanan harus bisa dijangkau dari container.** Diikat ke `172.17.0.1` (bridge Docker) dan diakses sebagai `host.docker.internal`, sama seperti server MCP di port 8090.
5. **Mode terminal tidak bisa jalan di latar belakang** (`nohup`): tidak ada terminal untuk `input()`. Matikan layanan lama dengan PID eksplisit (`ss -ltnp | grep :8091`), lalu jalankan di terminal sendiri. Perintah `pkill -f`/`pgrep -f` menangkap shell sendiri (exit 144).
6. **Batas waktu.** Pipe menunggu maksimal 300 detik; jawab HITL di terminal sebelum itu atau chat menampilkan "Layanan agent tidak terjangkau".
7. **Label peran di audit** mengikuti `DAY4_ROLE`, bukan peran server sebenarnya. Setel `DAY4_ROLE` sesuai server bila ingin log konsisten.

### 8.8 Batasan yang diterima (proyek latihan)

Sesi HITL mode chat disimpan di memori proses (hilang bila layanan restart); port 8091 tanpa autentikasi; identitas reviewer hanya label (`openwebui-user`, `terminal-supervisor`); pesan selain "ya/tidak" saat menunggu hanya dibalas pengingat. Semuanya sudah tercatat di daftar "di luar lingkup latihan" pada backlog.

### 8.9 Catatan konsep: SSE vs Streamable HTTP

Handout asli memakai `mcp.client.sse.sse_client` ke `http://localhost:8000/sse` lalu membuat `ClientSession` dan `initialize()` manual. Versi kita memakai `fastmcp.Client`:

```python
# starter lama (SSE; usang di spesifikasi MCP; server kita tidak punya /sse)
async with sse_client("http://localhost:8000/sse") as (read, write):
    async with ClientSession(read, write) as session:
        await session.initialize()
        tools = await session.list_tools()

# versi kita (stdio atau Streamable HTTP /mcp; initialize otomatis)
async with Client("http://host:8090/mcp") as client:
    tools = await client.list_tools()
```

Logika agent (ReAct, HITL, gerbang) tidak terpengaruh; hanya cara menyambung yang berbeda.

### 8.10 Latihan mandiri untuk peserta

1. Ubah `EXTRA_SENSITIVE` di `day4_mcp_agent.py` agar kata "bonus" memicu HITL; uji dari Open WebUI.
2. Jalankan layanan dengan `--hitl terminal`, lalu tolak (`n`) pertanyaan pay level; amati bahwa audit log tidak memuat `mcp:search_policy_documents` sesudahnya.
3. Bandingkan jawaban pertanyaan pay level pada jalur A dan jalur B. Mana yang meminta persetujuan? Mengapa?
4. Ganti peran server ke `manager`, ulangi pertanyaan "pay level Assistant General Manager"; catat perbedaan jawaban dibanding `employee`.
5. (Tantangan) Buat `approver` ketiga yang menulis keputusan ke berkas, bukan meminta input.

## 9. Ingest seluruh bab dengan penandaan sensitif otomatis

Sebelumnya sistem hanya tahu 15 objek tulisan tangan (sebagian besar Chapter 6). `app/18_ingest_full_manual.py` menambah seluruh manual:

1. **Teks per halaman dengan `pypdf`**, karena markdown hasil Docling tidak punya penanda halaman, padahal sitasi wajib memakai halaman PDF. Bab dideteksi dari baris `CHAPTER N` (halaman 11 sampai 208; halaman 1-10 adalah sampul dan daftar isi, tidak diindeks). Judul bab dari daftar isi.
2. **Pemotongan ~1200 karakter per bab**, berhenti di judul (huruf kapital/bernomor) bila potongan sudah ≥500 karakter; potongan <120 karakter digabung ke sebelumnya. Hasil: 335 potongan (min 160, median 1204, maks 1302 karakter).
3. **Metadata** sama seperti objek Day-2: bab, halaman, `citation_label` (`...Chapter N — judul, bagian, PDF p.X`), `retrieval_priority: medium`, `source_object_type: auto_chunk`. ID `IIMA-HR-AUTO-Cbb-nnn`, id titik mulai 1000.
4. **Penandaan sensitif (heuristik kata kunci)**: form data pribadi/nominasi/deklarasi → `hr_only`; tabel *Scales of Pay* (Chapter 3) → `manager_only`; kata kunci pelecehan/disiplin/pengaduan (dan seluruh Chapter 20) → tipe `sensitive_policy` tetap `public_internal`.
5. **Indeks**: menambah ke koleksi `iima_hr_policy_day2` tanpa menyentuh 15 objek lama (titik `auto_chunk` lama dihapus dulu, jadi skrip idempoten). Total 350 titik. `09_index_day2_qdrant.py` membuat ulang koleksi, jadi jalankan `18` lagi sesudahnya.

**Pelajaran penting (aturan pertama terlalu lebar).** Percobaan pertama menandai 17 potongan sebagai terbatas, termasuk pasal cuti melahirkan (hanya karena menyebut "medical certificate") dan bagian *Penalties* (karena menyebut "pay scale"). Gerbang `access_denied` memblokir bila potongan terbatas lebih relevan daripada semua potongan yang boleh dibaca, jadi penandaan berlebihan membuat pertanyaan umum ikut ditolak. Aturan dipersempit hingga 4 potongan terbatas (form deklarasi/nominasi, satu tabel skala gaji, satu nominasi superannuation). Laporan peninjauan: `data/reports/day2/full_ingest_report.md`.

**Cek cepat sebagai `employee`:** cuti ayah tetap ke objek `PATERNITY-5.7.1` (0,89); pay level AGM tetap diblokir (`PAYLEVEL-AGM` 0,81); pertanyaan baru dari bab lain menemukan potongan yang benar (fasilitas medis p.117, rumah dinas p.153, training induksi p.163, retensi dokumen p.206, LTC p.132). "Prosedur klaim LTC" menempatkan potongan yang benar di urutan 2-3, bukan 1, karena singkatan LTC. **Belum dilakukan:** regresi penuh (`16_run_all_tests.py`); tes lama dirancang untuk 15 objek, jadi skor dan ambang `access_denied` bisa bergeser.

## Yang masih terbuka (lihat backlog)

- ~~Preset model Open WebUI~~: selesai dan terverifikasi lewat audit log. Masih disarankan mengulang contoh cuti ayah vs hukum Indonesia dan pertanyaan pay level sebagai `employee`.
- HITL: identitas pemberi persetujuan dan checkpointer persisten (Pipe dan HITL via Open WebUI: selesai, bagian 8).
- Retrieval Indonesia → Inggris. Cakupan 15 halaman sudah diperluas ke seluruh manual (bagian 9).
- Keputusan manusia: matriks akses, kebijakan pengungkapan keberadaan dokumen, skor evaluasi manual, B-10 LiteLLM.
