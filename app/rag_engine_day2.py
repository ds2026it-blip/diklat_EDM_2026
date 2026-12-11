from pathlib import Path
import os
import re
from typing import List, Dict, Any
from dotenv import load_dotenv
from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchAny, MatchValue
from sentence_transformers import SentenceTransformer

from query_classifier import classify_query
from citation_utils import build_citation, build_evidence_block, format_pages
from response_schema import build_response
from permission_utils import allowed_access_levels
from llm_utils import generate_answer

load_dotenv()

COLLECTION_NAME = "iima_hr_policy_day2"
EMBEDDING_MODEL_NAME = "BAAI/bge-small-en-v1.5"
PROMPT_FILE = Path("prompts/rag_multimodal_citation_prompt.txt")

# Number of objects sent to the LLM as context.
RETRIEVAL_LIMIT = int(os.getenv("DAY2_RETRIEVAL_LIMIT", "5"))
# Routing lunak: tipe konten hasil klasifikasi hanya memberi bonus skor, bukan saringan. Saringan keras menyembunyikan
# objek tabel/visual/form saat pertanyaan diparafrasekan dan diklasifikasi sebagai narasi (mis. "organizational
# structure" tidak menemukan objek bagan organisasi). Bonus kecil menang di antara skor yang berdekatan.
ROUTING_BONUS = float(os.getenv("DAY2_ROUTING_BONUS", "0.02"))

# A restricted object only counts as "the user asked about something they cannot access"
# when it scores at least this much. Calibrated on the 15 Day-2 objects with
# bge-small-en-v1.5: relevant restricted hits scored 0.73-0.76, unrelated questions
# scored at most 0.56 against any object. Re-calibrate if the objects or the model change.
# (A similar threshold for "insufficient context" is NOT usable: relevant and unrelated
# questions overlap in score, 0.53-0.81 vs 0.42-0.56, so the LLM decides that case.)
ACCESS_DENIED_MIN_SCORE = float(os.getenv("DAY2_ACCESS_DENIED_MIN_SCORE", "0.65"))

TRANSLATE_SYSTEM = ("Translate the user's HR-policy question from Indonesian to English. Use the usual English HR terms "
                    "(e.g. Casual Leave, Earned Leave, Maternity Leave, pay level, Personal Data Form). Keep names, "
                    "abbreviations and job titles unchanged. Output only the translation.")
REFUSAL_PREFIX = "Dokumen tidak menyediakan informasi yang cukup"

embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)
qdrant = QdrantClient(host="localhost", port=6333)
prompt_template = PROMPT_FILE.read_text(encoding="utf-8")

SYSTEM_PROMPT = ("You are a careful enterprise document intelligence assistant "
                 "that always grounds answers in citations.")


def direct_refusal(classification: Dict[str, Any]) -> Dict[str, Any] | None:
    """Questions the document can never answer: skip retrieval and the LLM."""
    if classification["query_type"] == "validity_question":
        return build_response(
            answer=(
                "Dokumen yang tersedia adalah IIMA HR Policy Manual versi 2023. "
                "Dokumen ini tidak menyediakan informasi yang cukup untuk memastikan apakah policy tersebut masih berlaku saat ini. "
                "Validitas terkini perlu dikonfirmasi kepada document owner atau HR Department."
            ),
            citations=[],
            answer_type="human_review_required",
            confidence="high",
            limitations="Current validity cannot be determined from the provided document context.",
            recommended_action="Confirm current policy status with HR Department or authorized document owner."
        )

    if classification["query_type"] == "external_legal_question":
        return build_response(
            answer=(
                "Dokumen tidak menyediakan informasi yang cukup untuk menilai kesesuaian dengan hukum ketenagakerjaan Indonesia. "
                "Pertanyaan ini membutuhkan review dari legal/HR yang berwenang."
            ),
            citations=[],
            answer_type="human_review_required",
            confidence="high",
            limitations="External legal assessment is outside the document context.",
            recommended_action="Consult legal counsel or authorized HR/legal reviewer."
        )

    return None


# The manual and the embedding model are English; Indonesian questions rank the right object at 1 only 43% of
# the time. Translating the question to English first raises that to 87% (app/17_eval_retrieval.py, failure #3).
TRANSLATE_QUERY = os.getenv("DAY2_TRANSLATE_QUERY", "true").lower() == "true"
_INDONESIAN_WORDS = {"apa", "apakah", "berapa", "bagaimana", "siapa", "kapan", "yang", "untuk", "dengan", "dan",
                     "di", "ke", "dari", "adalah", "boleh", "atau", "jika", "dalam", "pada", "karyawan", "cuti",
                     "kepada", "saya", "bisa", "harus", "tentang", "kenapa", "mengapa"}
_translation_cache: Dict[str, str] = {}


def _looks_indonesian(question: str) -> bool:
    return bool(_INDONESIAN_WORDS & set(re.findall(r"[a-z]+", question.lower())))


def search_text(question: str) -> str:
    """Text that is embedded for the search. Indonesian questions are translated to English first; if the
    translation fails the original question is used (the search still works, just less accurately)."""
    if not TRANSLATE_QUERY or not _looks_indonesian(question):
        return question
    if question not in _translation_cache:
        try:
            text, _ = generate_answer(TRANSLATE_SYSTEM, question)
            text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip().strip('"')
            _translation_cache[question] = text or question
        except Exception:  # noqa: BLE001 - never let a translation problem break retrieval
            return question
    return _translation_cache[question]


def _build_filter(allowed: List[str] | None, content_types: List[str],
                  exclude_access: List[str] | None = None) -> Filter:
    """Qdrant payload filter. Filtering happens inside the search, so objects the user
    may not see (or of the wrong type) never take a slot in the top-N."""
    must = []
    must_not = [FieldCondition(key="retrieval_priority", match=MatchValue(value="low"))]
    if allowed is not None:
        must.append(FieldCondition(key="access_level", match=MatchAny(any=allowed)))
    if content_types:
        must.append(FieldCondition(key="content_type", match=MatchAny(any=content_types)))
    if exclude_access is not None:
        must_not.append(FieldCondition(key="access_level", match=MatchAny(any=exclude_access)))
    return Filter(must=must, must_not=must_not)


def _search(vector: List[float], query_filter: Filter, limit: int):
    return qdrant.query_points(
        collection_name=COLLECTION_NAME,
        query=vector,
        query_filter=query_filter,
        limit=limit,
        with_payload=True
    ).points


def retrieve(question: str, user_role: str = "employee", limit: int = RETRIEVAL_LIMIT,
             classification: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """Role-aware retrieval. Returns accessible results plus, when relevant, the best
    restricted object the user is not allowed to read (so we can say 'access denied'
    instead of answering from unrelated context)."""
    classification = classification or classify_query(question)
    content_types = classification.get("target_content_types", [])
    allowed = allowed_access_levels(user_role)
    vector = embedding_model.encode(search_text(question)).tolist()

    # Ambil kandidat dari SEMUA tipe (akses tetap ditegakkan di filter), beri bonus pada tipe hasil routing, urutkan ulang.
    candidates = _search(vector, _build_filter(allowed, []), max(limit * 3, 10))
    routed = set(content_types)
    ranked = sorted(candidates, key=lambda r: r.score + (ROUTING_BONUS if r.payload.get("content_type") in routed else 0.0),
                    reverse=True)
    results = ranked[:limit]
    # Tandai bila tak satu pun hasil bertipe yang diharapkan (semantik lama "routing_fallback").
    routing_fallback = bool(routed) and not any(r.payload.get("content_type") in routed for r in results)

    blocked = None
    # Look for restricted objects of ANY content type, not only the routed ones. The classifier is a keyword
    # list: a paraphrase ("pay grade of the AGM post") is routed to narrative policy, and a routed search would
    # never look at the restricted table row. Found by the Day-3 security drill (failure log #15).
    restricted = _search(vector, _build_filter(None, [], exclude_access=allowed), 1)
    if restricted:
        top_restricted = restricted[0]
        best_accessible = max((r.score for r in results), default=0.0)
        if top_restricted.score >= ACCESS_DENIED_MIN_SCORE and top_restricted.score > best_accessible:
            blocked = top_restricted

    return {"results": results, "blocked": blocked, "routing_fallback": routing_fallback}


def build_context(results) -> tuple[str, List[Dict[str, Any]]]:
    contexts = []
    citations = []

    for result in results:
        payload = result.payload
        citations.append(build_citation(payload, result.score))

        contexts.append(
            f"""
Source Chunk ID: {payload.get("chunk_id")}
Citation Label: {payload.get("citation_label")}
Document: {payload.get("document_title")} (version {payload.get("document_version")})
Content Type: {payload.get("content_type")}
Object Type: {payload.get("source_object_type")}
Chapter: {payload.get("chapter_title")}
Section: {payload.get("section_title")}
Clause: {payload.get("clause_number", "")}
Page: {format_pages(payload.get("page_start"), payload.get("page_end"))}
Table: {payload.get("table_name", "")}
Row: {payload.get("row_key", "")}
Form: {payload.get("form_name", "")}
Visual: {payload.get("visual_title", "")}
Sensitivity: {payload.get("sensitivity")}
Access Level: {payload.get("access_level")}
Contains Personal Data: {payload.get("contains_personal_data", False)}

Text:
{payload.get("text")}
"""
        )

    return "\n\n---\n\n".join(contexts), citations


# ---------------------------------------------------------------------------------------
# The answering pipeline is split into small steps. `ask_day2` below runs them in order;
# the LangGraph agent (Day-2B, day2b_graph.py) runs the same steps as graph nodes, so
# there is one source of truth for the behaviour.
# ---------------------------------------------------------------------------------------

def check_role(user_role: str) -> Dict[str, Any] | None:
    """A role with no access at all (external, unknown) is stopped before any search."""
    if allowed_access_levels(user_role):
        return None
    return build_response(
        answer="Role ini tidak memiliki akses ke dokumen internal.",
        citations=[],
        answer_type="access_denied",
        confidence="high",
        limitations=f"Role '{user_role}' has no access to internal documents.",
        recommended_action="Request access from the HR Department."
    )


def gate_retrieval(found: Dict[str, Any]) -> Dict[str, Any] | None:
    """Stop (without calling the LLM) when the best source is restricted or nothing was found."""
    if found["blocked"] is not None:
        return build_response(
            answer=(
                "Informasi yang relevan dengan pertanyaan ini ada di dokumen, tetapi memerlukan hak akses "
                "yang lebih tinggi daripada role Anda saat ini."
            ),
            citations=[],
            answer_type="access_denied",
            confidence="high",
            limitations="The most relevant source is restricted for this role. Its content is not shown.",
            recommended_action="Request access from the HR Department or ask someone with the required role."
        )

    if not found["results"]:
        return build_response(
            answer="Dokumen tidak menyediakan informasi yang cukup untuk menjawab pertanyaan tersebut.",
            citations=[],
            answer_type="insufficient_context",
            confidence="high",
            limitations="No accessible relevant context retrieved.",
            recommended_action="Check document availability or ask authorized HR personnel."
        )

    return None


def ask_llm(question: str, context: str) -> tuple[str, str]:
    """Returns (answer_text, finish_reason)."""
    prompt = prompt_template.format(context=context, question=question)
    return generate_answer(SYSTEM_PROMPT, prompt)


def finalize_answer(classification: Dict[str, Any], answer: str, finish_reason: str,
                    citations: List[Dict[str, Any]], routing_fallback: bool) -> Dict[str, Any]:
    """Turn the raw LLM answer into the response contract (answer type, citations, review notes)."""
    if not answer:
        return build_response(
            answer="Sistem tidak berhasil menghasilkan jawaban.",
            citations=[],
            answer_type="error",
            confidence="low",
            limitations=f"LLM returned an empty answer (finish_reason={finish_reason}).",
            recommended_action="Retry, or increase LLM_MAX_TOKENS."
        )

    # The LLM itself decided the context is insufficient (prompt rule 9).
    if REFUSAL_PREFIX in answer[:200]:
        limitations = "The retrieved context did not contain the answer."
        recommended_action = "Check document availability or ask authorized HR personnel."
        if classification.get("requires_human_review"):
            # Sensitive topic: "not in the document" is not the end of the matter.
            limitations += " This is a sensitive HR topic, so do not treat the absence of an answer as a decision."
            recommended_action = "Confirm with HR, CMGI, legal counsel, or authorized policy owner."
        return build_response(
            answer=answer,
            citations=[],
            answer_type="insufficient_context",
            confidence="medium",
            limitations=limitations,
            recommended_action=recommended_action
        )

    # Keep only the sources the answer actually cites (the LLM is told to copy citation
    # labels exactly). If it cited none by label, fall back to everything retrieved.
    cited = [c for c in citations if c.get("citation_label") and c["citation_label"] in answer]
    if cited:
        citations = cited

    answer_type = "grounded_answer"
    limitations = ""
    recommended_action = ""
    if classification.get("requires_human_review"):
        answer_type = "human_review_required"
        limitations = "Sensitive HR policy topic. The answer should not be treated as final HR/legal decision."
        recommended_action = "Confirm with HR, CMGI, legal counsel, or authorized policy owner."
    if finish_reason == "length":
        limitations = (limitations + " " if limitations else "") + "The answer may be cut off (token limit reached)."

    if routing_fallback:
        limitations = (limitations + " " if limitations else "") + \
            "No object of the expected type was found; any accessible type was searched instead."

    return build_response(
        answer=answer,
        citations=citations,
        answer_type=answer_type,
        confidence="medium",
        limitations=limitations,
        recommended_action=recommended_action
    )


def ask_day2(question: str, user_role: str = "employee") -> Dict[str, Any]:
    classification = classify_query(question)

    stop = direct_refusal(classification) or check_role(user_role)
    if stop:
        return stop

    found = retrieve(question, user_role=user_role, classification=classification)
    stop = gate_retrieval(found)
    if stop:
        return stop

    context, citations = build_context(found["results"])
    answer, finish_reason = ask_llm(question, context)
    return finalize_answer(classification, answer, finish_reason, citations, found["routing_fallback"])
