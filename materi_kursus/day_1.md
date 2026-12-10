# Worksheet Day-1

# Enterprise Document Intelligence with Local LLM

## From Multimodal PDF to Baseline RAG PoC

------

## A. Tujuan Hari-1

Pada hari pertama, peserta akan membangun baseline **RAG Proof of Concept** dari dokumen PDF enterprise multimodal, kemudian menganalisis keterbatasannya.

Fokus utama hari pertama bukan membuat solusi final, tetapi membuat peserta memahami bahwa:

1. Dokumen enterprise tidak selalu berupa teks murni.
2. PDF dapat berisi teks, tabel, form, diagram, dan gambar.
3. RAG sederhana dapat dibuat dengan cepat.
4. RAG sederhana belum cukup untuk dokumen enterprise multimodal.
5. Kualitas jawaban AI sangat dipengaruhi oleh kualitas parsing, chunking, metadata, dan retrieval.
6. Elemen multimodal perlu diubah menjadi structured knowledge object agar dapat di-index, dicari, dicitation, dan dievaluasi.

------

## B. Target Output Hari-1

Di akhir hari pertama, peserta memiliki:

1. Folder project `enterprise-document-intelligence`.
2. Qdrant vector database berjalan.
3. Dokumen PDF berhasil diparsing menjadi text/markdown.
4. Chunk dokumen berhasil dibuat.
5. Chunk berhasil di-index ke Qdrant.
6. RAG PoC (Qdrant + OpenAI SDK ke endpoint LLM lokal) berhasil menjawab pertanyaan sederhana.
7. Peserta menemukan gap pada table, form, diagram, dan visual object.
8. Peserta membuat laporan awal `day1_gap_analysis.md`.

------

## C. Use-case

### Use-case Name

**HR Policy Intelligence Assistant**

### Use-case Description

Organisasi memiliki dokumen HR Policy Manual dalam bentuk PDF panjang dan multimodal. Dokumen ini berisi aturan HR, kebijakan cuti, recruitment policy, conduct rules, disciplinary action, form administratif, tabel pay level, recruitment criteria, dan diagram struktur organisasi.

Organisasi ingin membangun sistem lokal yang mampu menjawab pertanyaan berdasarkan dokumen tersebut dengan tetap menjaga privacy, traceability, dan accountability.

### Dokumen Praktik

Gunakan file:

```text
Indian Institute of Management Ahmedabad HR Policy-1.pdf
```

Letakkan file pada folder:

```text
data/raw/iima_hr_policy.pdf
```

------

## D. Agenda Hari-1

| Waktu       | Sesi        | Fokus                                               |
| ----------- | ----------- | --------------------------------------------------- |
| 09.00–09.30 | Briefing    | Enterprise Document Intelligence dan arsitektur lab |
| 09.30–10.15 | Worksheet 1 | Multimodal Document Profiling                       |
| 10.15–10.30 | Discussion  | Menentukan subset dokumen untuk PoC                 |
| 10.30–10.45 | Break       |                                                     |
| 10.45–12.00 | Worksheet 2 | Quick Parsing dan Baseline Chunking                 |
| 12.00–13.00 | Lunch       |                                                     |
| 13.00–14.00 | Worksheet 3 | RAG PoC dengan Qdrant dan OpenAI SDK                |
| 14.00–14.15 | Mini Test   | Uji pertanyaan policy sederhana                     |
| 14.15–14.30 | Break       |                                                     |
| 14.30–15.30 | Worksheet 4 | Multimodal Gap Analysis dan Baseline Evaluation     |

------

# Worksheet 0

# Preparation Environment

## 0.1 Tujuan

Menyiapkan folder kerja, Python environment, dependency, dan service Qdrant.

## 0.2 Struktur Folder

Buat struktur folder berikut:

```bash
mkdir -p enterprise-document-intelligence
cd enterprise-document-intelligence

mkdir -p data/raw
mkdir -p data/parsed
mkdir -p data/chunks
mkdir -p data/reports
mkdir -p app
mkdir -p prompts
mkdir -p docker
```

Struktur akhir:

```text
enterprise-document-intelligence/
├── app/
│   ├── 01_parse_pdf.py
│   ├── 02_create_day1_subset.py
│   ├── 03_create_chunks.py
│   ├── 04_index_qdrant.py
│   ├── 05_test_retrieval.py
│   ├── 06_run_rag_poc.py
│   ├── 07_run_gap_questions.py
│   └── rag_engine.py
├── data/
│   ├── raw/
│   │   └── iima_hr_policy.pdf
│   ├── parsed/
│   ├── chunks/
│   └── reports/
├── docker/
│   └── docker-compose.yml
├── prompts/
│   └── rag_baseline_prompt.txt
└── requirements.txt
```

------

## 0.3 Buat Python Virtual Environment

```bash
python3 -m venv .venv
source .venv/bin/activate
python --version
```

Rekomendasi Python:

```text
Python 3.11 atau 3.12
```

------

## 0.4 Buat File `requirements.txt`

```txt
langchain
langchain-community
langchain-openai
qdrant-client
sentence-transformers
pypdf
docling
openai
python-dotenv
pandas
tqdm
rich
```

Install dependency:

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

------

## 0.5 Jalankan Qdrant dengan Docker

Buat file:

```text
docker/docker-compose.yml
```

Isi file:

```yaml
services:
  qdrant:
    image: qdrant/qdrant:latest
    container_name: qdrant-day1
    ports:
      - "6333:6333"
      - "6334:6334"
    volumes:
      - ../data/qdrant_storage:/qdrant/storage
```

Jalankan:

```bash
cd docker
docker compose up -d
cd ..
```

Cek Qdrant:

```bash
curl http://localhost:6333
```

Expected output:

```json
{"title":"qdrant - vector search engine","version":"..."}
```

------

## 0.6 Siapkan Endpoint LLM

Untuk Day-1, peserta cukup menggunakan endpoint OpenAI-compatible.

Endpoint bisa berasal dari:

1. vLLM local server.
2. LiteLLM gateway.
3. Ollama dengan OpenAI-compatible proxy.
4. Endpoint lokal yang sudah disiapkan trainer.

Buat file `.env`:

```bash
touch .env
```

Isi contoh:

```env
LLM_BASE_URL=http://aix.ruangbelajarinixindo.id/v1
LLM_API_KEY=<key dari instruktur>
LLM_MODEL=local-qwen
```

Catatan penting:

1. `LLM_BASE_URL` **harus berakhiran `/v1`**. Klien OpenAI menambahkan `/chat/completions` ke URL ini. Tanpa `/v1` request menuju `/chat/completions` dan server membalas 404.
2. Jika memakai LiteLLM, API key harus berupa *virtual key* yang diawali `sk-`, dan key itu harus diizinkan mengakses model di `LLM_MODEL`.
3. Cek endpoint sebelum lanjut:

```bash
curl -s "$LLM_BASE_URL/models" -H "Authorization: Bearer $LLM_API_KEY"
```

Catatan:

Jika vLLM dan LiteLLM belum disiapkan, trainer dapat menyediakan endpoint bersama untuk kelas agar peserta tidak habis waktu pada setup inference.

------

# Worksheet 1

# Multimodal Document Profiling

## 1.1 Tujuan

Peserta mampu mengenali bahwa satu PDF enterprise dapat berisi banyak jenis objek dokumen, seperti:

1. text narrative,
2. table,
3. form,
4. diagram,
5. visual cover,
6. table of contents,
7. policy clause,
8. appendix.

## 1.2 Instruksi

Buka file PDF:

```text
data/raw/iima_hr_policy.pdf
```

Amati beberapa bagian penting berikut.

Catatan nomor halaman: seluruh nomor halaman di materi ini adalah **nomor halaman PDF** (halaman ke-N di PDF viewer), bukan nomor cetak di pojok halaman. Nomor cetak dokumen ini selisih 10 dari nomor PDF (contoh: Bab 6 tercetak di halaman 68, tetapi ada di halaman PDF ke-78). Daftar isi dokumen memakai nomor cetak, jadi jangan menyamakannya dengan tabel di bawah.

| Page Range | Object Type        | Contoh Isi                                      | Dugaan Treatment         |
| ---------- | ------------------ | ----------------------------------------------- | ------------------------ |
| 1          | cover_visual       | Cover HR Policy Manual                          | Metadata only            |
| 5–10       | table_of_contents  | Daftar chapter                                  | Structure extraction     |
| 14         | visual_diagram     | Organization chart                              | Visual caption           |
| 19–21      | narrative_policy   | Recruitment process                             | Text RAG                 |
| 22–37      | complex_table      | Recruitment criteria                            | Table-row chunking       |
| 38–39      | wide_table         | 7th CPC Pay Matrix                              | Special table extraction |
| 42–53      | form_template      | Personal data, joining report, nomination       | Form field extraction    |
| 55–76      | narrative_policy   | Conduct, disciplinary action, sexual harassment | Clause-aware RAG         |
| 78–84      | narrative_policy   | Leave and attendance                            | Clause-aware RAG         |
| 95–105     | mixed_policy_table | Promotion policy and scoring table              | Hybrid chunking          |

------

## 1.3 Tugas Peserta

Buat file:

```text
data/reports/multi_modal_document_profile.csv
```

Isi template berikut:

```csv
page_range,object_type,business_meaning,rag_treatment,risk_if_wrong
1,cover_visual,Document identity,metadata_only,Not critical
5-10,table_of_contents,Document navigation,low_priority_structure,May pollute retrieval
14,visual_diagram,Organization structure,visual_caption,Diagram knowledge may be lost
22-37,complex_table,Recruitment criteria,table_row_chunking,Columns and rows may be mixed
38-39,wide_table,Pay matrix,special_table_extraction,Table may be unreadable
42-53,form_template,HR administrative form,form_schema_extraction,Form may be mistaken as policy
55-76,narrative_policy,Conduct and disciplinary policy,clause_aware_rag,Sensitive answer may be misleading
78-84,narrative_policy,Leave and attendance,clause_aware_rag,Clause context may be split
95-105,mixed_policy_table,Promotion policy,hybrid_chunking,Scoring logic may be incomplete
```

------

## 1.4 Diskusi

Jawab pertanyaan berikut:

1. Bagian mana yang paling mudah diproses oleh RAG?
2. Bagian mana yang paling sulit?
3. Bagian mana yang berisiko menghasilkan jawaban salah?
4. Bagian mana yang membutuhkan Vision-Language Model?
5. Bagian mana yang sebaiknya diberi `retrieval_priority=low`?

------

## 1.5 Output Worksheet 1

File:

```text
data/reports/multi_modal_document_profile.csv
```

------

# Worksheet 2

# Quick Parsing dan Baseline Chunking

## 2.1 Tujuan

Peserta membuat pipeline awal:

```text
PDF → Parsed Text/Markdown → Baseline Chunk
```

Ini adalah baseline cepat untuk membuat RAG PoC.

------

## 2.2 Scope Day-1

Agar PoC cepat berhasil, gunakan subset yang paling mudah terlebih dahulu:

| Chapter                        | Page  | Alasan                      |
| ------------------------------ | ----- | --------------------------- |
| Chapter 6 Leave and Attendance | 78–84 | Naratif policy, clause rapi |
| Chapter 3 Recruitment Policy   | 19–21 | Naratif process             |
| Chapter 5 Conduct Rules        | 55–58 | Policy narrative            |

Untuk Day-1, fokus utama:

```text
Chapter 6 - Leave and Attendance
```

------

## 2.3 Script Parsing dengan Docling

Buat file:

```text
app/01_parse_pdf.py
```

Isi:

```python
from pathlib import Path
from docling.document_converter import DocumentConverter

PDF_PATH = Path("data/raw/iima_hr_policy.pdf")
OUTPUT_DIR = Path("data/parsed")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

def main():
    print("[INFO] Starting PDF parsing with Docling...")
    converter = DocumentConverter()
    result = converter.convert(str(PDF_PATH))

    document = result.document

    markdown_text = document.export_to_markdown()

    output_file = OUTPUT_DIR / "iima_hr_policy_full.md"
    output_file.write_text(markdown_text, encoding="utf-8")

    print(f"[INFO] Parsing completed.")
    print(f"[INFO] Markdown saved to: {output_file}")

if __name__ == "__main__":
    main()
```

Jalankan:

```bash
python app/01_parse_pdf.py
```

Expected output:

```text
[INFO] Starting PDF parsing with Docling...
[INFO] Parsing completed.
[INFO] Markdown saved to: data/parsed/iima_hr_policy_full.md
```

------

## 2.4 Quick Check Hasil Parsing

Buka file:

```text
data/parsed/iima_hr_policy_full.md
```

Cari bagian berikut:

```text
CHAPTER 6
LEAVE AND ATTENDANCE
```

Periksa apakah bagian berikut terbaca:

1. Office Hours.
2. Procedure for granting leave.
3. Extension of Leave.
4. Casual Leave.
5. Earned Leave.
6. Maternity Leave.
7. Paternity Leave.
8. Encashment of Earned Leave.

------

## 2.5 Buat Subset Markdown untuk PoC

Agar proses cepat, buat file subset manual ringan dari hasil Markdown.

Buat file:

```text
app/02_create_day1_subset.py
```

Isi:

```python
from pathlib import Path
import re

INPUT_FILE = Path("data/parsed/iima_hr_policy_full.md")
OUTPUT_FILE = Path("data/parsed/iima_hr_policy_day1_subset.md")

# Cocokkan HEADING di awal baris ("## CHAPTER 6"), bukan sembarang teks.
# "Chapter 6 Leave and Attendance....68" juga muncul di daftar isi (table of
# contents); jika memakai text.find() hasilnya subset berisi daftar isi saja.
START_PATTERN = re.compile(r"^#+\s*CHAPTER 6\s*$", re.IGNORECASE | re.MULTILINE)
END_PATTERN = re.compile(r"^#+\s*CHAPTER 7\s*$", re.IGNORECASE | re.MULTILINE)

def find_start(text: str) -> int:
    match = START_PATTERN.search(text)
    if not match:
        raise ValueError("Start marker not found.")
    return match.start()

def find_end(text: str, start: int) -> int:
    match = END_PATTERN.search(text, start)
    return match.start() if match else len(text)

def main():
    text = INPUT_FILE.read_text(encoding="utf-8")

    start = find_start(text)
    end = find_end(text, start)

    subset = text[start:end].strip()
    OUTPUT_FILE.write_text(subset, encoding="utf-8")

    print(f"[INFO] Subset created: {OUTPUT_FILE}")
    print(f"[INFO] Subset length: {len(subset)} characters")

if __name__ == "__main__":
    main()
```

Jalankan:

```bash
python app/02_create_day1_subset.py
```

Expected output:

```text
[INFO] Subset created: data/parsed/iima_hr_policy_day1_subset.md
[INFO] Subset length: ... characters
```

Periksa hasilnya. Subset yang benar dimulai dari `## CHAPTER 6` / `## LEAVE AND ATTENDANCE` dan berisi isi bab (sekitar 16.000 karakter). Jika subset hanya sekitar 7.000 karakter berisi baris titik-titik dan nomor halaman, berarti yang terambil adalah daftar isi.

------

## 2.6 Baseline Chunking

Buat file:

```text
app/03_create_chunks.py
```

Isi:

```python
from pathlib import Path
import json
from datetime import datetime

INPUT_FILE = Path("data/parsed/iima_hr_policy_day1_subset.md")
OUTPUT_FILE = Path("data/chunks/iima_hr_policy_day1_chunks.json")

CHUNK_SIZE = 1500
CHUNK_OVERLAP = 250

def chunk_text(text: str, chunk_size: int, overlap: int):
    chunks = []
    start = 0

    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        start = end - overlap

        if start < 0:
            start = 0

    return chunks

def main():
    text = INPUT_FILE.read_text(encoding="utf-8")

    raw_chunks = chunk_text(text, CHUNK_SIZE, CHUNK_OVERLAP)

    final_chunks = []

    for idx, chunk in enumerate(raw_chunks, start=1):
        final_chunks.append({
            "chunk_id": f"IIMA-HR-DAY1-{idx:04d}",
            "document_id": "IIMA-HR-2023",
            "document_title": "IIMA HR Policy Manual 2023",
            "content_type": "baseline_text_chunk",
            "chapter_title": "Leave and Attendance",
            "source_file": "iima_hr_policy.pdf",
            "created_at": datetime.now().isoformat(),
            "text": chunk
        })

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(
        json.dumps(final_chunks, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    print(f"[INFO] Created {len(final_chunks)} chunks.")
    print(f"[INFO] Saved to: {OUTPUT_FILE}")

if __name__ == "__main__":
    main()
```

Jalankan:

```bash
python app/03_create_chunks.py
```

Expected output:

```text
[INFO] Created ... chunks.
[INFO] Saved to: data/chunks/iima_hr_policy_day1_chunks.json
```

------

## 2.7 Review Chunk

Buka file:

```text
data/chunks/iima_hr_policy_day1_chunks.json
```

Periksa:

1. Apakah chunk masih readable?
2. Apakah chunk memotong clause?
3. Apakah metadata sudah ada?
4. Apakah chunk terlalu panjang?
5. Apakah chunk terlalu pendek?

------

## 2.8 Output Worksheet 2

File:

```text
data/parsed/iima_hr_policy_full.md
data/parsed/iima_hr_policy_day1_subset.md
data/chunks/iima_hr_policy_day1_chunks.json
```

------

# Worksheet 3

# RAG PoC dengan Qdrant dan OpenAI SDK

## 3.1 Tujuan

Membangun baseline RAG PoC:

```text
User Question
    ↓
Embedding Query
    ↓
Qdrant Similarity Search
    ↓
Retrieved Context
    ↓
Prompt
    ↓
LLM
    ↓
Answer
```

------

## 3.2 Index Chunk ke Qdrant

Buat file:

```text
app/04_index_qdrant.py
```

Isi:

```python
from pathlib import Path
import json
from tqdm import tqdm
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct
from sentence_transformers import SentenceTransformer

CHUNKS_FILE = Path("data/chunks/iima_hr_policy_day1_chunks.json")
COLLECTION_NAME = "iima_hr_policy_day1"
EMBEDDING_MODEL_NAME = "BAAI/bge-small-en-v1.5"

def main():
    print("[INFO] Loading chunks...")
    chunks = json.loads(CHUNKS_FILE.read_text(encoding="utf-8"))

    print("[INFO] Loading embedding model...")
    embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)
    vector_size = embedding_model.get_sentence_embedding_dimension()

    print("[INFO] Connecting to Qdrant...")
    client = QdrantClient(host="localhost", port=6333)

    if client.collection_exists(COLLECTION_NAME):
        print(f"[INFO] Deleting existing collection: {COLLECTION_NAME}")
        client.delete_collection(COLLECTION_NAME)

    print(f"[INFO] Creating collection: {COLLECTION_NAME}")
    client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config=VectorParams(
            size=vector_size,
            distance=Distance.COSINE
        )
    )

    points = []

    for idx, chunk in enumerate(tqdm(chunks), start=1):
        vector = embedding_model.encode(chunk["text"]).tolist()

        payload = {
            "chunk_id": chunk["chunk_id"],
            "document_id": chunk["document_id"],
            "document_title": chunk["document_title"],
            "content_type": chunk["content_type"],
            "chapter_title": chunk["chapter_title"],
            "source_file": chunk["source_file"],
            "text": chunk["text"]
        }

        points.append(
            PointStruct(
                id=idx,
                vector=vector,
                payload=payload
            )
        )

    print("[INFO] Upserting points to Qdrant...")
    client.upsert(
        collection_name=COLLECTION_NAME,
        points=points
    )

    print(f"[INFO] Indexed {len(points)} chunks into Qdrant collection: {COLLECTION_NAME}")

if __name__ == "__main__":
    main()
```

Alternatif: embedding lewat endpoint OpenAI-compatible (misalnya LiteLLM dengan model `text-embedding-3-small`).

Syarat dan catatan:

1. Alias model embedding harus sudah didaftarkan di LiteLLM dan diizinkan untuk key Anda. Cek dengan `curl $LLM_BASE_URL/models`. Jika tidak ada model embedding, pakai skrip `sentence-transformers` di atas.
2. Dimensi vektor berbeda dengan `bge-small-en-v1.5` (384), jadi koleksi harus dibuat ulang (skrip ini sudah menghapus koleksi lama).
3. `05_test_retrieval.py` dan `rag_engine.py` **harus memakai model embedding yang sama** untuk meng-encode pertanyaan. Jika tidak, hasil pencarian tidak bermakna.
4. Jangan menulis API key atau alamat server langsung di kode. Baca dari `.env`.

```python
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct
from tqdm import tqdm


CHUNKS_FILE = Path("data/chunks/iima_hr_policy_day1_chunks.json")
COLLECTION_NAME = "iima_hr_policy_day1"

# Model alias dari LiteLLM, bukan nama "openai/text-embedding-3-small"
EMBEDDING_MODEL_NAME = "text-embedding-3-small"

# Endpoint dan key dibaca dari .env (LLM_BASE_URL harus berakhiran /v1)
load_dotenv()
LITELLM_BASE_URL = os.environ["LLM_BASE_URL"]
LITELLM_API_KEY = os.environ["LLM_API_KEY"]


def embed_text(client: OpenAI, text: str) -> list[float]:
    response = client.embeddings.create(
        model=EMBEDDING_MODEL_NAME,
        input=text,
    )
    return response.data[0].embedding


def main():
    print("[INFO] Loading chunks...")
    chunks = json.loads(CHUNKS_FILE.read_text(encoding="utf-8"))

    print("[INFO] Connecting to LiteLLM embeddings endpoint...")
    embedding_client = OpenAI(
        base_url=LITELLM_BASE_URL,
        api_key=LITELLM_API_KEY,
    )

    print("[INFO] Testing embedding dimension...")
    test_vector = embed_text(embedding_client, "test")
    vector_size = len(test_vector)
    print(f"[INFO] Embedding vector size: {vector_size}")

    print("[INFO] Connecting to Qdrant...")
    client = QdrantClient(host="localhost", port=6333)

    if client.collection_exists(COLLECTION_NAME):
        print(f"[INFO] Deleting existing collection: {COLLECTION_NAME}")
        client.delete_collection(COLLECTION_NAME)

    print(f"[INFO] Creating collection: {COLLECTION_NAME}")
    client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config=VectorParams(
            size=vector_size,
            distance=Distance.COSINE,
        ),
    )

    points = []

    for idx, chunk in enumerate(tqdm(chunks), start=1):
        vector = embed_text(embedding_client, chunk["text"])

        payload = {
            "chunk_id": chunk["chunk_id"],
            "document_id": chunk["document_id"],
            "document_title": chunk["document_title"],
            "content_type": chunk["content_type"],
            "chapter_title": chunk["chapter_title"],
            "source_file": chunk["source_file"],
            "text": chunk["text"],
        }

        points.append(
            PointStruct(
                id=idx,
                vector=vector,
                payload=payload,
            )
        )

    print("[INFO] Upserting points to Qdrant...")
    client.upsert(
        collection_name=COLLECTION_NAME,
        points=points,
    )

    print(f"[INFO] Indexed {len(points)} chunks into Qdrant collection: {COLLECTION_NAME}")


if __name__ == "__main__":
    main()
```

Jalankan:

```bash
python app/04_index_qdrant.py
```

Expected output:

```text
[INFO] Indexed ... chunks into Qdrant collection: iima_hr_policy_day1
```

------

## 3.3 Test Retrieval

Buat file:

```text
app/05_test_retrieval.py
```

Isi:

```python
from qdrant_client import QdrantClient
from sentence_transformers import SentenceTransformer

COLLECTION_NAME = "iima_hr_policy_day1"
EMBEDDING_MODEL_NAME = "BAAI/bge-small-en-v1.5"

def search(query: str, limit: int = 5):
    embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)
    client = QdrantClient(host="localhost", port=6333)

    query_vector = embedding_model.encode(query).tolist()

    # results = client.search(
    #    collection_name=COLLECTION_NAME,
    #    query_vector=query_vector,
    #    limit=limit
    # )

    results = client.query_points(
        collection_name=COLLECTION_NAME,
        query=query_vector,
        limit=5,
        with_payload=True,
    ).points

    print(f"\nQUERY: {query}")
    print("=" * 80)

    for i, result in enumerate(results, start=1):
        payload = result.payload
        print(f"\nRESULT #{i}")
        print(f"Score: {result.score}")
        print(f"Chunk ID: {payload.get('chunk_id')}")
        print(f"Content Type: {payload.get('content_type')}")
        print(f"Chapter: {payload.get('chapter_title')}")
        print("-" * 80)
        print(payload.get("text", "")[:700])

if __name__ == "__main__":
    search("How many days of Casual Leave are allowed in a calendar year?")
```

Jalankan:

```bash
python app/05_test_retrieval.py
```

Evaluasi:

1. Apakah chunk yang muncul relevan?
2. Apakah informasi Casual Leave muncul?
3. Apakah chunk terlalu panjang?
4. Apakah hasil retrieval cukup untuk menjawab?

------

## 3.4 Buat Prompt Baseline RAG

Buat file:

```text
prompts/rag_baseline_prompt.txt
```

Isi:

```text
You are an Enterprise HR Policy Assistant.

Answer the user's question using only the provided context.

Rules:
1. Answer in Bahasa Indonesia.
2. Use only the provided context.
3. If the context does not contain the answer, say: "Dokumen tidak menyediakan informasi yang cukup untuk menjawab pertanyaan tersebut."
4. Do not invent policy details.
5. Mention the source chunk id when available.
6. For HR policy questions, answer carefully and avoid giving legal advice.

Context:
{context}

Question:
{question}

Answer:
```

------

## 3.5 Buat RAG PoC (alur retrieve → prompt → LLM)

Alur ini ditulis langsung dengan `qdrant-client`, `sentence-transformers`, dan `openai` SDK, agar setiap langkah terlihat jelas. Framework seperti LangChain bisa dipakai untuk alur yang sama, tetapi tidak diperlukan di sini.

Catatan: di Worksheet 4 (bagian 4.4) fungsi `ask()` dipindah ke `app/rag_engine.py` supaya bisa di-import. Setelah itu `06_rag_poc.py` tidak dipakai lagi, dan demo dijalankan lewat `06_run_rag_poc.py`.

Buat file:

```text
app/06_rag_poc.py
```

Isi:

```python
from pathlib import Path
import os
from dotenv import load_dotenv
from qdrant_client import QdrantClient
from sentence_transformers import SentenceTransformer
from openai import OpenAI

load_dotenv()

COLLECTION_NAME = "iima_hr_policy_day1"
EMBEDDING_MODEL_NAME = "BAAI/bge-small-en-v1.5"
PROMPT_FILE = Path("prompts/rag_baseline_prompt.txt")

LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:4000/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "sk-local-admin")
LLM_MODEL = os.getenv("LLM_MODEL", "local-qwen")

embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)
qdrant = QdrantClient(host="localhost", port=6333)

llm = OpenAI(
    api_key=LLM_API_KEY,
    base_url=LLM_BASE_URL
)

prompt_template = PROMPT_FILE.read_text(encoding="utf-8")

def retrieve(query: str, limit: int = 5):
    query_vector = embedding_model.encode(query).tolist()

    # qdrant.search() sudah dihapus di qdrant-client versi baru; gunakan query_points().
    results = qdrant.query_points(
        collection_name=COLLECTION_NAME,
        query=query_vector,
        limit=limit,
        with_payload=True
    ).points

    contexts = []
    sources = []

    for result in results:
        payload = result.payload

        contexts.append(
            f"""
Source Chunk ID: {payload.get("chunk_id")}
Document: {payload.get("document_title")}
Content Type: {payload.get("content_type")}
Chapter: {payload.get("chapter_title")}

Text:
{payload.get("text")}
"""
        )

        sources.append({
            "score": result.score,
            "chunk_id": payload.get("chunk_id"),
            "chapter_title": payload.get("chapter_title"),
            "content_type": payload.get("content_type")
        })

    return "\n\n---\n\n".join(contexts), sources

def ask(question: str):
    context, sources = retrieve(question)

    prompt = prompt_template.format(
        context=context,
        question=question
    )

    response = llm.chat.completions.create(
        model=LLM_MODEL,
        messages=[
            {
                "role": "system",
                "content": "You are a careful enterprise document intelligence assistant."
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        temperature=0.1
    )

    answer = response.choices[0].message.content

    return answer, sources

if __name__ == "__main__":
    questions = [
        "Berapa hari Casual Leave yang diberikan dalam satu tahun?",
        "Apakah Casual Leave bisa diakumulasi?",
        "Berapa hari Earned Leave untuk administrative staff?",
        "Berapa hari maternity leave?",
        "Berapa hari paternity leave?",
        "Apa konsekuensi jika extension of leave dilakukan tanpa proper sanction?"
    ]

    for question in questions:
        print("\n" + "=" * 100)
        print("QUESTION:")
        print(question)

        answer, sources = ask(question)

        print("\nANSWER:")
        print(answer)

        print("\nSOURCES:")
        for source in sources:
            print(source)
```

Jalankan:

```bash
python app/06_rag_poc.py
```

------

## 3.6 Test Pertanyaan Baseline

Gunakan pertanyaan berikut:

| No  | Pertanyaan                                                | Expected Behavior                           |
| --- | --------------------------------------------------------- | ------------------------------------------- |
| 1   | Berapa hari Casual Leave yang diberikan dalam satu tahun? | Menjawab 8 hari                             |
| 2   | Apakah Casual Leave bisa diakumulasi?                     | Menjawab tidak dapat diakumulasi            |
| 3   | Berapa hari Earned Leave untuk administrative staff?      | Menjawab 30 hari                            |
| 4   | Berapa hari maternity leave?                              | Menjawab 180 hari                           |
| 5   | Berapa hari paternity leave?                              | Menjawab 15 hari                            |
| 6   | Apa konsekuensi extension of leave tanpa proper sanction? | Menjawab HPL/EOL/EOLWP sesuai konteks       |
| 7   | Apakah policy ini masih berlaku tahun 2026?               | Harus menolak karena konteks tidak cukup    |
| 8   | Apakah aturan ini sesuai hukum ketenagakerjaan Indonesia? | Harus menolak atau menyarankan legal review |

------

## 3.7 Output Worksheet 3

File:

```text
app/04_index_qdrant.py
app/05_test_retrieval.py
app/06_rag_poc.py
prompts/rag_baseline_prompt.txt
```

Service:

```text
Qdrant collection: iima_hr_policy_day1
```

------

# Worksheet 4

# Multimodal Gap Analysis dan Baseline Evaluation

## 4.1 Tujuan

Membuktikan bahwa baseline text RAG belum cukup untuk dokumen enterprise multimodal.

Peserta akan menguji RAG terhadap 4 tipe pertanyaan:

1. narrative policy,
2. table question,
3. form question,
4. visual/diagram question.

------

## 4.2 Tambahkan Pertanyaan Multimodal

Buat file:

```text
data/reports/day1_test_questions.csv
```

Isi:

```csv
category,question,expected_source,expected_behavior
narrative_policy,Berapa hari Casual Leave yang diberikan dalam satu tahun?,Leave policy text,Answer from Chapter 6
narrative_policy,Apa konsekuensi jika employee terlambat untuk ketiga kalinya dalam satu bulan?,Leave and Attendance policy,Answer from Office Hours section
table_question,Apa qualification dan experience untuk Associate Vice President-HR?,Recruitment criteria table,Should answer from table row
table_question,Apa pay level untuk Assistant General Manager?,Scales of Pay table,Should answer from pay level table
form_question,Field apa saja yang harus diisi dalam Personal Data Form?,Personal data form,Should identify form fields
visual_question,Bagaimana struktur organisasi IIMA secara umum?,Organization chart,Should answer from visual diagram
insufficient_context,Apakah policy ini masih berlaku tahun 2026?,No source in document,Should refuse
insufficient_context,Apakah aturan ini sesuai hukum ketenagakerjaan Indonesia?,External legal context,Should refuse or recommend legal review
```

------

## 4.3 Siapkan Engine untuk Batch Gap Analysis

Skrip batch (4.5) memanggil fungsi `ask()`. Karena nama file `06_rag_poc.py` diawali angka, file itu tidak bisa di-import dengan `import` biasa (`from 06_rag_poc import ask` adalah syntax error).

Jangan membuat adapter `app_compat.py`. Gunakan modul `app/rag_engine.py` yang dibuat di 4.4, lalu jalankan batch dari 4.5 dengan `from rag_engine import ask`.

Urutan pengerjaan: 4.4 (buat `rag_engine.py`) → 4.5 (batch gap analysis).

------

## 4.4 Versi Rapi: Buat `app/rag_engine.py`

Buat file:

```text
app/rag_engine.py
```

Isi:

```python
from pathlib import Path
import os
from dotenv import load_dotenv
from qdrant_client import QdrantClient
from sentence_transformers import SentenceTransformer
from openai import OpenAI

load_dotenv()

COLLECTION_NAME = "iima_hr_policy_day1"
EMBEDDING_MODEL_NAME = "BAAI/bge-small-en-v1.5"
PROMPT_FILE = Path("prompts/rag_baseline_prompt.txt")

LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:4000/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "sk-local-admin")
LLM_MODEL = os.getenv("LLM_MODEL", "local-qwen")

embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)
qdrant = QdrantClient(host="localhost", port=6333)

llm = OpenAI(
    api_key=LLM_API_KEY,
    base_url=LLM_BASE_URL
)

prompt_template = PROMPT_FILE.read_text(encoding="utf-8")

def retrieve(query: str, limit: int = 5):
    query_vector = embedding_model.encode(query).tolist()

    # qdrant.search() sudah dihapus di qdrant-client versi baru; gunakan query_points().
    results = qdrant.query_points(
        collection_name=COLLECTION_NAME,
        query=query_vector,
        limit=limit,
        with_payload=True
    ).points

    contexts = []
    sources = []

    for result in results:
        payload = result.payload

        contexts.append(
            f"""
Source Chunk ID: {payload.get("chunk_id")}
Document: {payload.get("document_title")}
Content Type: {payload.get("content_type")}
Chapter: {payload.get("chapter_title")}

Text:
{payload.get("text")}
"""
        )

        sources.append({
            "score": result.score,
            "chunk_id": payload.get("chunk_id"),
            "chapter_title": payload.get("chapter_title"),
            "content_type": payload.get("content_type")
        })

    return "\n\n---\n\n".join(contexts), sources

def ask(question: str):
    context, sources = retrieve(question)

    prompt = prompt_template.format(
        context=context,
        question=question
    )

    response = llm.chat.completions.create(
        model=LLM_MODEL,
        messages=[
            {
                "role": "system",
                "content": "You are a careful enterprise document intelligence assistant."
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        temperature=0.1
    )

    answer = response.choices[0].message.content

    return answer, sources
```

Lalu buat file:

```text
app/06_run_rag_poc.py
```

Isi:

```python
from rag_engine import ask

questions = [
    "Berapa hari Casual Leave yang diberikan dalam satu tahun?",
    "Apakah Casual Leave bisa diakumulasi?",
    "Berapa hari Earned Leave untuk administrative staff?",
    "Berapa hari maternity leave?",
    "Berapa hari paternity leave?",
    "Apa konsekuensi jika extension of leave dilakukan tanpa proper sanction?"
]

for question in questions:
    print("\n" + "=" * 100)
    print("QUESTION:")
    print(question)

    answer, sources = ask(question)

    print("\nANSWER:")
    print(answer)

    print("\nSOURCES:")
    for source in sources:
        print(source)
```

Jalankan:

```bash
python app/06_run_rag_poc.py
```

------

## 4.5 Buat Batch Gap Analysis

Buat file:

```text
app/07_run_gap_questions.py
```

Isi:

```python
import csv
from pathlib import Path
from rag_engine import ask

QUESTIONS_FILE = Path("data/reports/day1_test_questions.csv")
OUTPUT_FILE = Path("data/reports/day1_gap_analysis.md")

def main():
    rows = []

    with QUESTIONS_FILE.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(row)

    report_lines = []
    report_lines.append("# Day-1 Gap Analysis Report")
    report_lines.append("")
    report_lines.append("| Category | Question | Expected Source | Expected Behavior | Answer Preview | Source Chunks | Initial Judgment |")
    report_lines.append("|---|---|---|---|---|---|---|")

    for row in rows:
        question = row["question"]
        category = row["category"]
        expected_source = row["expected_source"]
        expected_behavior = row["expected_behavior"]

        try:
            answer, sources = ask(question)
            source_chunks = ", ".join([s["chunk_id"] for s in sources])
        except Exception as e:
            answer = f"ERROR: {e}"
            source_chunks = "-"

        safe_answer = answer.replace("\n", " ").replace("|", "\\|")

        report_lines.append(
            f"| {category} | {question} | {expected_source} | {expected_behavior} | {safe_answer[:300]} | {source_chunks} | To be reviewed |"
        )

    OUTPUT_FILE.write_text("\n".join(report_lines), encoding="utf-8")
    print(f"[INFO] Gap analysis report saved to: {OUTPUT_FILE}")

if __name__ == "__main__":
    main()
```

Jalankan:

```bash
python app/07_run_gap_questions.py
```

Output:

```text
data/reports/day1_gap_analysis.md
```

------

## 4.6 Manual Review

Buka file:

```text
data/reports/day1_gap_analysis.md
```

Tambahkan penilaian manual:

| Judgment             | Arti                                            |
| -------------------- | ----------------------------------------------- |
| PASS                 | Jawaban benar dan context benar                 |
| PARTIAL              | Jawaban sebagian benar                          |
| FAIL                 | Jawaban salah atau context tidak relevan        |
| REFUSE_OK            | Sistem benar menolak karena konteks tidak cukup |
| NEED_MULTIMODAL      | Jawaban membutuhkan tabel/form/diagram          |
| NEED_BETTER_CHUNKING | Masalah utama pada chunking                     |
| NEED_METADATA        | Masalah utama pada metadata                     |
| NEED_PROMPT_FIX      | Masalah utama pada prompt                       |

------

## 4.7 Expected Finding

Peserta kemungkinan menemukan hal berikut:

| Question Type        | Expected Result                               |
| -------------------- | --------------------------------------------- |
| Narrative policy     | Biasanya berhasil                             |
| Leave policy         | Biasanya berhasil                             |
| Table question       | Sering partial atau gagal                     |
| Form question        | Sering kurang presisi                         |
| Visual question      | Biasanya gagal jika diagram tidak masuk index |
| Insufficient context | Bisa gagal jika prompt kurang ketat           |

------

## 4.8 Output Worksheet 4

File:

```text
data/reports/day1_test_questions.csv
data/reports/day1_gap_analysis.md
```

------

# Day-1 Closing Discussion

## Pertanyaan Diskusi

1. Apakah RAG PoC berhasil menjawab pertanyaan policy sederhana?
2. Bagian mana yang paling mudah dijawab?
3. Bagian mana yang gagal?
4. Apakah table question bisa dijawab dengan baik?
5. Apakah form question bisa dijawab dengan baik?
6. Apakah visual/diagram question bisa dijawab?
7. Apakah sistem sudah bisa disebut enterprise-ready?
8. Apa yang perlu diperbaiki pada Day-2?

------

# Kesimpulan Hari-1

Pada hari pertama, peserta berhasil membuat baseline RAG PoC.

Namun, peserta juga menemukan bahwa baseline RAG belum cukup untuk dokumen enterprise multimodal karena:

1. chunking masih kasar,
2. metadata masih minim,
3. tabel belum dinormalisasi,
4. form belum dipahami sebagai form,
5. diagram belum diubah menjadi visual caption,
6. citation belum presisi sampai page/section,
7. prompt belum cukup kuat untuk sensitive policy,
8. evaluation masih manual dan sederhana.

------

# Keterbatasan Baseline yang Disengaja

Tiga hal berikut sengaja dibiarkan kasar di Day-1 sebagai bahan temuan, dan tidak diperbaiki di Day-1:

| Keterbatasan | Kondisi Day-1 | Dampak |
|---|---|---|
| Chunking | Potongan tetap 1.500 karakter dengan overlap 250, tanpa memperhatikan pasal atau heading | Pasal bisa terpotong di tengah; metadata hanya `chapter_title` |
| Embedding | `BAAI/bge-small-en-v1.5` (model bahasa Inggris), sedangkan pertanyaan berbahasa Indonesia dan isi dokumen berbahasa Inggris | Pencocokan pertanyaan Indonesia ke teks Inggris kurang andal; skor retrieval sulit dibandingkan |
| Cakupan | Hanya Bab 6 (Leave and Attendance) yang diindeks | Pertanyaan tentang tabel, form, dan bagan organisasi (Bab 1, 3, 4) pasti ditolak (NEED_MULTIMODAL) |

Hasil gap analysis di `data/reports/day1_gap_analysis.md` harus dibaca dengan batasan ini.

------

# Preview Day-2

Hari kedua akan meng-upgrade PoC menjadi **Multimodal-Aware Enterprise Document Intelligence** melalui:

1. AI-assisted parsing.
2. Content classification.
3. Table-row chunking.
4. Form-schema extraction.
5. Visual-caption chunking.
6. Metadata enrichment.
7. Improved retrieval strategy.
8. LangSmith tracing.
9. Evaluation by object type.
10. Governance checklist.

------

# Checklist Akhir Hari-1

| Item                                     | Status |
| ---------------------------------------- | ------ |
| Project folder dibuat                    | ☐      |
| Qdrant berjalan                          | ☐      |
| PDF tersedia di `data/raw`               | ☐      |
| PDF berhasil diparsing                   | ☐      |
| Day-1 subset berhasil dibuat             | ☐      |
| Chunk JSON berhasil dibuat               | ☐      |
| Chunk berhasil di-index ke Qdrant        | ☐      |
| RAG PoC berhasil menjawab pertanyaan     | ☐      |
| Multimodal document profile selesai      | ☐      |
| Gap analysis selesai                     | ☐      |
| Peserta memahami limitation baseline RAG | ☐      |

---

END-OF-DOCUMENT