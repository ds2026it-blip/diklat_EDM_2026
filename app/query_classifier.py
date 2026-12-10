import re

# Terms are matched on word boundaries, so "form" does not match "information",
# "age" does not match "management", and so on. Multi-word terms match as phrases.
SENSITIVE_TERMS = [
    "sexual harassment", "pelecehan", "complaint", "cmgi", "disciplinary",
    "disiplin", "punishment", "penalty", "confidentiality", "victimization",
]

FORM_TERMS = [
    "form", "field", "diisi", "personal data", "joining report", "nomination",
    "medical insurance", "formulir", "kolom", "isian", "mengisi",
]

TABLE_TERMS = [
    "qualification", "experience", "age", "pay level", "position", "jabatan",
    "kualifikasi", "pengalaman", "recruitment", "assistant general manager",
    "associate vice president",
]

VISUAL_TERMS = [
    "struktur organisasi", "organization chart", "governing structure",
    "diagram", "chart",
]

VALIDITY_TERMS = [
    "masih berlaku", "valid", "validity", "tahun 2026", "current", "terbaru", "latest",
]

LEGAL_TERMS = [
    "hukum indonesia", "legal", "compliance indonesia", "sesuai hukum",
    "ketenagakerjaan indonesia",
]


def _matches(question: str, terms: list[str]) -> bool:
    q = question.lower()
    return any(re.search(rf"\b{re.escape(term)}\b", q) for term in terms)


def classify_query(question: str) -> dict:
    """Return a routing decision. Every result has the same keys."""
    base = {
        "query_type": "policy_question",
        "target_content_types": ["narrative_policy", "sensitive_policy"],
        "requires_human_review": False,
        "direct_refusal": False,
    }

    if _matches(question, VALIDITY_TERMS):
        return {**base, "query_type": "validity_question",
                "target_content_types": [], "direct_refusal": True}

    if _matches(question, LEGAL_TERMS):
        return {**base, "query_type": "external_legal_question",
                "target_content_types": [], "direct_refusal": True}

    if _matches(question, SENSITIVE_TERMS):
        return {**base, "query_type": "sensitive_policy_question",
                "target_content_types": ["sensitive_policy", "narrative_policy"],
                "requires_human_review": True}

    if _matches(question, FORM_TERMS):
        return {**base, "query_type": "form_question",
                "target_content_types": ["form_template"]}

    if _matches(question, TABLE_TERMS):
        return {**base, "query_type": "table_question",
                "target_content_types": ["table_row"]}

    if _matches(question, VISUAL_TERMS):
        return {**base, "query_type": "visual_question",
                "target_content_types": ["visual_caption"]}

    return base
