# PRACTICE DESIGN MATRIX (PDM) WORKSHEET
## Hari 4 Sesi 2: Code-First MCP Orchestration with LangGraph & HITL Guardrails

> **Status: disesuaikan dengan progress Day-1 sampai Day-3.** Starter awal memakai server SSE `http://localhost:8000/sse`, snippet yang tidak lengkap (HITL hanya `print`), dan LLM di alamat lain. Versi ini membangun **agent ReAct berbasis LLM** di atas **server MCP Day-3** dan **engine Day-2** yang sudah diuji: LLM memilih sendiri tool MCP yang dipanggil, dan gerbang HITL (deterministik, tidak bergantung pada LLM) menahan panggilan yang sensitif. Sudah dijalankan dan diuji (§8).

---

### **1. IDENTITAS SESI & SKENARIO DUNIA NYATA**

* **Kode Sesi:** H4-S2 (kode mengikuti jadwal terbaru; Day-3 dan Day-4 sama-sama memakai kode ini di jadwal lama, lihat `day_3_mcp.md`)
* **Topik:** Code-First MCP Orchestration using LangGraph & Human-in-the-Loop (HITL) Guardrails
* **Target Audience:** AI Engineer / Backend Developer / Enterprise Architect
* **Durasi:** 90 Menit (Practice Level)
* **Skenario Dunia Nyata:**
  Di Day-3 mesin RAG kebijakan SDM (IIMA HR Policy Manual 2023) sudah diekspos sebagai **server MCP**. Sekarang peserta membangun sisi *client*: **agent LangGraph dalam kode Python murni** (tanpa GUI drag-and-drop) yang memanggil tool server itu lewat MCP. Untuk kueri sensitif (pengaduan pelecehan, disiplin, topik gaji/pay level) alur **berhenti** di gerbang *Human-in-the-Loop* sampai supervisor menyetujui atau menolak, dan keputusan itu masuk audit log.

**Hubungan dengan hari sebelumnya**

| Hari | Yang sudah ada | Dipakai di Day-4 sebagai |
|---|---|---|
| Day-1/2 | RAG, collection `iima_hr_policy_day2` (15 objek), `query_classifier`, aturan akses | Klasifikasi kueri sensitif (`requires_human_review`), jawaban bersitasi halaman PDF |
| Day-2B | LangGraph agent *di dalam* proses (`day2b_graph.py`) | Pola `StateGraph`, `trace` per node, audit log |
| Day-3 | Server MCP (`base_mcp_server.py`): 4 tool, 5 resource, 2 prompt, peran per proses | Server yang dipanggil agent; **peran tetap ditentukan server** |

Perbedaannya: di Day-2B graph memanggil fungsi Python langsung dengan alur tetap; di Day-4 **LLM memutuskan tool apa yang dipanggil** lewat protokol MCP, sehingga agent mana pun (bukan hanya kode kita) dapat memakai server yang sama.

---

### **2. PRE-FLIGHT CHECKLIST (PRASYARAT TEKNIS)**

- [ ] `.venv` proyek aktif (`which python` menunjuk `.venv/bin/python`). Paket sudah ada di `requirements.txt`: `langgraph`, `langchain-core` (dari Day-2B), `fastmcp`/`mcp` (dari Day-3). **`httpx` tidak perlu dipasang terpisah.**
- [ ] Day-3 beres: `python app/14_run_mcp_test.py --no-llm` lulus semua.
- [ ] Qdrant berjalan di `localhost:6333` dengan collection `iima_hr_policy_day2` (15 titik).
- [ ] `.env` berisi `LLM_BASE_URL` dan `LLM_MODEL` (vLLM/LiteLLM seperti Day-1; `LLM_API_KEY` opsional). LLM dipakai oleh tool `ask_policy` di sisi server. Alamat `aix.ruangbelajarinixindo.id` dari starter lama **tidak dipakai**; ikuti `.env` proyek.
- [ ] Tidak perlu menjalankan server SSE terpisah. Client meluncurkan server Day-3 lewat **stdio** sendiri (atau memakai server HTTP yang sudah jalan, lihat Step 1).

---

### **3. DIAGRAM ARSITEKTUR & SEQUENCE FLOW**

```mermaid
flowchart TD
    User([User Query]) --> Agent[agent: LLM memilih tool atau menjawab]
    Agent -->|Jawaban final| Done([Jawaban + sitasi])
    Agent -->|Memanggil tool| Gate{hitl_gate: sensitif?}
    Gate -->|Tidak| Tools[mcp_tools: panggil server MCP]
    Gate -->|Ya| Human[interrupt: graph berhenti, menunggu supervisor]
    Human -->|Setuju| Tools
    Human -->|Tolak| Refuse([hitl_rejected: server MCP tidak dipanggil])
    Tools -->|stdio / Streamable HTTP| Server[Server MCP Day-3, peran tetap per proses]
    Server --> Tools
    Tools --> Agent
```

Catatan desain:

1. **LLM yang memilih tool (pola ReAct).** Agent menerima daftar tool MCP dalam format *function calling* dan memutuskan sendiri: `search_policy_documents` untuk pertanyaan kebijakan, `get_current_datetime` untuk waktu, atau langsung menjawab. Hanya tiga tool yang ditawarkan; `run_security_drill` (khusus `hr_admin`, berat) sengaja tidak diberikan kepada agent. Batas 5 langkah LLM per pertanyaan mencegah putaran tanpa akhir.
2. **Gerbang HITL tidak bergantung pada LLM.** Gerbang memeriksa pertanyaan **dan argumen tool yang dipilih LLM** dengan `query_classifier` Day-2 (LLM bisa menerjemahkan "pelecehan seksual" menjadi "sexual harassment"; kedua bentuk terdeteksi). Karena keputusan "perlu persetujuan" dibuat oleh aturan, bukan oleh LLM, LLM tidak bisa melewatinya.
3. **HITL bukan otorisasi.** Persetujuan supervisor tidak menambah hak akses. Peran ditetapkan oleh proses server MCP; kueri `employee` yang disetujui tetap mendapat `access_denied` untuk sumber terbatas (dibuktikan di §8).
4. **Gerbang berada sebelum eksekusi tool.** Bila ditolak, server tidak pernah dihubungi: tidak ada data keluar.
5. **Jawaban dikunci pada konteks RAG.** Prompt sistem (`prompts/openwebui_system_prompt.txt`, sama dengan yang dipakai di Open WebUI) dan aturan `GROUNDING_RULE` dari server mewajibkan jawaban hanya dari hasil tool, atau "Saya tidak tahu".
6. **Konsekuensi memakai LLM: hasil bervariasi.** Jalur yang diambil bisa berbeda antar-lari, sehingga tes memeriksa **perilaku** (tool terpanggil atau tidak, HITL berhenti atau tidak, isi jawaban), bukan urutan langkah yang persis sama.

---

### **4. INSTRUKSI HANDS-ON STEP-BY-STEP**

Implementasi acuan: `app/day4_mcp_agent.py` (satu berkas, sekitar 260 baris). Peserta membangunnya bertahap; tiap langkah bisa diuji sendiri.

#### **Step 1: Client MCP async dan daftar tool untuk LLM**

Day-3 memakai transport **Streamable HTTP** (`/mcp`) dan stdio. Transport SSE (`/sse`) dari starter **tidak ada** di server kita. Gunakan `fastmcp.Client`, lalu ubah daftar tool MCP ke format function calling OpenAI:

```python
from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport

transport = PythonStdioTransport("app/base_mcp_server.py",
                                 env={**os.environ, "MCP_USER_ROLE": "employee"})
# atau server HTTP yang sudah jalan: Client("http://127.0.0.1:8090/mcp")

async with Client(transport, timeout=180) as client:
    tools = [{"type": "function",
              "function": {"name": t.name, "description": t.description, "parameters": t.input_schema}}
             for t in await client.list_tools() if t.name in ALLOWED_TOOLS]
```

Di `mcp` 2.x nama field-nya `input_schema` (bukan `inputSchema`). Server memuat engine di latar belakang (sekitar 13 detik); pakai `timeout` yang cukup.

#### **Step 2: State dan node `agent` (LLM memilih tool)**

```python
class AgentState(TypedDict, total=False):
    question: str
    user_role: str          # label audit; peran sebenarnya milik server MCP
    messages: Annotated[list, operator.add]   # riwayat format OpenAI
    steps: int
    result: dict            # diisi hanya bila berhenti lebih awal
    trace: Annotated[list, operator.add]

def agent(state, config):
    resp = llm.chat.completions.create(
        model=LLM_MODEL, temperature=0.1, tools=config["configurable"]["tools"],
        messages=[{"role": "system", "content": system_prompt}, *state["messages"]])
    msg = resp.choices[0].message
    # tool_calls -> simpan sebagai pesan assistant; tanpa tool_calls -> jawaban final
```

`operator.add` membuat LangGraph menambahkan pesan baru ke riwayat, bukan menimpanya. Prompt sistem memuat aturan penguncian jawaban (hanya dari hasil tool; bila tidak ada, "Saya tidak tahu") dan petunjuk memakai `get_current_datetime` untuk waktu.

#### **Step 3: Gerbang HITL dengan `interrupt()`**

Snippet starter hanya mencetak pesan dan tetap berjalan. Itu bukan interupsi. Gunakan `interrupt()` dan *checkpointer* agar graph **benar-benar berhenti** dan dapat dilanjutkan:

```python
from langgraph.types import interrupt, Command
from langgraph.checkpoint.memory import InMemorySaver

def hitl_gate(state):
    calls = state["messages"][-1]["tool_calls"]
    text = state["question"] + " " + " ".join(c["function"]["arguments"] for c in calls)
    c = classify_query(text)                       # Day-2, tanpa LLM
    if not (c["requires_human_review"] or EXTRA_SENSITIVE_MATCH(text)):
        return {...}                               # tidak sensitif: lanjut
    decision = interrupt({"question": state["question"], "tool_calls": [...]})
    write_audit_log("hitl:decision", state["user_role"], state["question"],
                    extra={"approved": ..., "reviewer": ..., "tools": [...]})
    ...                                            # ditolak: isi state["result"] -> graph berakhir
graph = builder.compile(checkpointer=InMemorySaver())
```

Pemanggil melanjutkan dengan `graph.ainvoke(Command(resume={"approved": True, "reviewer": "..."}), cfg)`. Kode sebelum `interrupt()` dijalankan ulang saat dilanjutkan, jadi tidak boleh punya efek samping. Selama menunggu, state tersimpan di checkpointer (di produksi pakai yang persisten, mis. Postgres/SQLite, agar persetujuan bisa datang berjam-jam kemudian). Keputusan ditulis ke audit log sebagai `hitl:decision` (siapa, setuju atau tidak, alasan, tool apa).

Kueri dianggap sensitif bila classifier Day-2 menandainya `requires_human_review` (pengaduan, pelecehan, disiplin, kerahasiaan, dst.) atau menyebut topik gaji/pay level (`EXTRA_SENSITIVE`). Satu sumber kebenaran: daftar istilah di `query_classifier.py`, bukan salinan baru.

#### **Step 4: Node tool MCP dan perakitan graph**

```python
async def mcp_tools(state, config):
    client = config["configurable"]["mcp"]
    for call in state["messages"][-1]["tool_calls"]:
        res = await client.call_tool(call["function"]["name"], json.loads(call["function"]["arguments"]))
        # hasil menjadi pesan role="tool" untuk LLM; error tool dikembalikan sebagai teks agar LLM menjawab jujur

g.add_edge(START, "agent")
g.add_conditional_edges("agent", route_after_agent, {"hitl_gate": "hitl_gate", "limit": "step_limit", "end": END})
g.add_conditional_edges("hitl_gate", route_after_hitl, {"mcp_tools": "mcp_tools", "end": END})
g.add_edge("mcp_tools", "agent")      # hasil tool kembali ke LLM
g.add_edge("step_limit", END)
```

Client MCP diteruskan lewat `config["configurable"]`, bukan state, karena objek koneksi tidak boleh ikut diserialisasi ke checkpoint.

#### **Step 5: Jalankan dan uji**

```bash
# kueri biasa: LLM memanggil search_policy_documents, tanpa HITL
python app/day4_mcp_agent.py "Berapa hari Casual Leave per tahun?" --role employee

# LLM memilih tool yang berbeda untuk pertanyaan waktu
python app/day4_mcp_agent.py "Sekarang jam berapa di Jakarta?" --role employee

# sensitif: menunggu persetujuan di terminal (y/N); --auto approve|reject melewati prompt
python app/day4_mcp_agent.py "Bagaimana prosedur pengaduan pelecehan seksual?" --role employee

# persetujuan tidak memberi akses: tetap access_denied untuk employee
python app/day4_mcp_agent.py "Apa pay level untuk Assistant General Manager?" --role employee --auto approve
python app/day4_mcp_agent.py "Apa pay level untuk Assistant General Manager?" --role manager --auto approve

# pakai server HTTP yang sudah berjalan
python app/day4_mcp_agent.py "..." --server-url http://127.0.0.1:8090/mcp

python app/15_run_day4_test.py       # pemeriksaan otomatis
```

Keluaran mencetak *trace* tiap langkah (`agent`, `hitl_gate`, `mcp_tools`), sehingga peserta dapat melihat tool apa yang dipilih LLM dan dengan argumen apa.

Hasil yang diharapkan:

| Kueri | Peran server | Perilaku |
|---|---|---|
| Casual Leave per tahun | employee | LLM memanggil `search_policy_documents` (kueri berbahasa Inggris, mis. "casual leave"); tanpa HITL; jawaban 8 hari dengan sitasi PDF p.79 |
| Jam berapa di Jakarta | employee | LLM memanggil `get_current_datetime`, bukan tool kebijakan |
| Pengaduan pelecehan seksual | employee | Berhenti di HITL sebelum tool berjalan; setuju → jawaban bersitasi bab 5; tolak → `hitl_rejected`, server tidak dipanggil |
| Pay level AGM | employee | HITL; setuju pun → `access_denied`, tanpa angka dan tanpa teks passage |
| Pay level AGM | manager | HITL; setuju → pay level 11, sitasi PDF p.37 |
| Resep nasi goreng | employee | "Saya tidak tahu" (di luar manual) |
| Cuti ayah vs hukum Indonesia | employee | Bagian IIMA dijawab dengan sitasi; bagian hukum "tidak tahu", tanpa menyebut UU |

---

### **5. MICRO ARTEFACT & EVALUASI**

* **Micro Artefact:** `app/day4_mcp_agent.py` (agent ReAct LangGraph + client MCP async + gerbang HITL), keluaran `app/15_run_day4_test.py`, dan potongan audit log berisi baris `hitl:decision` serta `mcp:ask_policy`. (Nama `solution_mcp_langgraph_hitl.py` dari starter diganti agar konsisten dengan `day3_mcp_server.py`.)
* **Rubrik Evaluasi IIDS v3.4:**
  1. **Completeness (35%):** LangGraph terhubung ke server MCP Day-3; LLM memilih dan memanggil tool yang sesuai; kueri biasa dijawab dengan sitasi halaman.
  2. **Realism & Security (35%):** Gerbang HITL benar-benar menghentikan graph (`interrupt`), penolakan tidak menghubungi server, keputusan tercatat di audit log, dan peserta dapat menjelaskan mengapa persetujuan bukan otorisasi.
  3. **Usability (30%):** Kode modular, dapat diuji tanpa LLM penilai, dan siap dibungkus (mis. Open WebUI Pipe atau endpoint FastAPI) karena `run_question()` menerima *approver* sebagai fungsi, bukan `input()` yang tertanam.

---

### **6. KEAMANAN: BACA SEBELUM DIPAKAI**

1. **HITL bukan pengganti kontrol akses.** Akses ditegakkan server MCP (peran per proses). Gerbang ini menambah *review manusia*, bukan hak.
2. **Identitas pemberi persetujuan.** Di demo, `reviewer` hanya string dari pemanggil. Di produksi, ambil dari sistem autentikasi dan tolak persetujuan dari pengguna yang sama dengan penanya.
3. **Daftar istilah sensitif adalah heuristik.** Gerbang memeriksa pertanyaan dan argumen tool, tetapi parafrasa yang tidak memuat istilah bisa lolos (server tetap menegakkan akses). Untuk cakupan lebih baik, tambahkan istilah atau klasifikasi yang lebih kuat, lalu ukur dengan kasus uji.
3b. **LLM bisa salah memilih atau melewatkan tool.** Model 8B kadang menjawab tanpa memanggil tool atau memakai kata kunci yang buruk. Mitigasi: prompt sistem mewajibkan tool dan jawaban dari hasilnya, dan hasil tool memuat `usage_rule`. Tes memeriksa perilaku ini, tetapi ini kontrol berbasis prompt, bukan jaminan.
4. **Peran client hanya label audit.** Pada stdio, client yang meluncurkan server menentukan perannya (lihat `day_3_mcp.md` §5). HTTP tidak punya autentikasi; jangan dibuka ke jaringan.
5. **Checkpointer `InMemorySaver` hilang saat proses berhenti.** Cukup untuk praktik; produksi memerlukan penyimpanan persisten.

---

### **7. PEMECAHAN MASALAH**

| Gejala | Penyebab dan solusi |
|---|---|
| `ModuleNotFoundError: fastmcp` | Memakai Python anaconda, bukan `.venv`. Jalankan `source .venv/bin/activate`. |
| Timeout pada panggilan pertama | Engine server dimuat di latar belakang (sekitar 13 detik). Naikkan `timeout`. |
| `Connection refused` ke `/sse` | Server kita tidak punya endpoint SSE. Pakai stdio atau `http://host:8090/mcp`. |
| Graph tidak berhenti di HITL | Graph dikompilasi tanpa `checkpointer`, atau `thread_id` tidak diberikan di `config["configurable"]`. |
| Jawaban LLM kosong | Qwen3 menaruh keluaran di `reasoning` bila thinking dimatikan atau `max_tokens` terlalu kecil. Biarkan thinking aktif dan pakai `LLM_MAX_TOKENS` yang cukup (default 4096); kode memakai `reasoning` sebagai cadangan. |
| `FastMCPDeprecationWarning: inputSchema` | Gunakan `t.input_schema` (mcp 2.x). |
| LLM tidak menemukan pasal yang ada (mis. "cuti ayah") | Manual berbahasa Inggris dan embedding-nya Inggris. Kata kunci Indonesia lemah; prompt meminta kata kunci Inggris ("paternity leave"). Lihat failure log #3. |
| Log server bercampur di keluaran | Log server memang ke stderr; stdout adalah kanal protokol (aturan stdio, lihat Day-3). |

---

### **8. STATUS PENGUJIAN**

`python app/15_run_day4_test.py`: **11 dari 11 pemeriksaan lulus**, dan hasilnya sama pada tiga lari berturut-turut (10 Des 2026), dijalankan di `.venv` proyek terhadap server MCP Day-3 dan LLM Day-1. Yang diperiksa: kueri biasa memanggil tool kebijakan tanpa HITL dan jawabannya memuat 8 hari serta halaman PDF; pertanyaan waktu dipilihkan `get_current_datetime`; kueri sensitif berhenti sebelum tool berjalan dan pemeriksa melihat pertanyaan serta tool yang akan dipanggil; setuju → tool berjalan; keputusan tercatat di audit log (pemeriksa, setuju, tool); tolak → server tidak dipanggil dan tidak ada data; pay level sebagai `employee` tetap `access_denied` meski disetujui dan jawaban akhir tidak menyebut angkanya; sebagai `manager` dijawab (pay level 11, PDF p.37); pertanyaan di luar manual dijawab "tidak tahu"; pertanyaan campuran (cuti ayah vs hukum Indonesia) tidak menambahkan undang-undang. Skenario CLI juga dijalankan lewat transport stdio.

**Belum diuji:** checkpointer persisten, dan pembungkus Open WebUI Pipe.
