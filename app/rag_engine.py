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
# Qwen3 menulis proses berpikir dulu (field `reasoning`), baru jawaban (`content`).
# - Biarkan thinking aktif (default): `content` terisi, asalkan LLM_MAX_TOKENS cukup besar.
# - LLM_ENABLE_THINKING=false lebih cepat, tetapi di vLLM dengan reasoning parser seluruh
#   keluaran masuk ke `reasoning` dan `content` kosong; kode di bawah memakainya sebagai cadangan.
LLM_ENABLE_THINKING = os.getenv("LLM_ENABLE_THINKING", "true").lower() == "true"
LLM_MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "4096"))

embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)
qdrant = QdrantClient(host="localhost", port=6333)

llm = OpenAI(
    api_key=LLM_API_KEY,
    base_url=LLM_BASE_URL
)

prompt_template = PROMPT_FILE.read_text(encoding="utf-8")

def retrieve(query: str, limit: int = 5):
    query_vector = embedding_model.encode(query).tolist()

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
        temperature=0.1,
        max_tokens=LLM_MAX_TOKENS,
        **({} if LLM_ENABLE_THINKING else
           {"extra_body": {"chat_template_kwargs": {"enable_thinking": False}}})
    )

    choice = response.choices[0]
    answer = choice.message.content
    if not answer and choice.finish_reason == "stop":
        # Jawaban lengkap tetapi masuk ke field reasoning (lihat catatan di atas).
        answer = getattr(choice.message, "reasoning", None) or getattr(choice.message, "reasoning_content", None)
    if not answer:
        answer = (
            f"[WARNING] LLM mengembalikan jawaban kosong (finish_reason={choice.finish_reason}). "
            "Naikkan LLM_MAX_TOKENS atau cek pengaturan thinking."
        )

    return answer, sources