from typing import List, Dict, Any

ANSWER_TYPES = {
    "grounded_answer",
    "insufficient_context",
    "human_review_required",
    "access_denied",
    "error",
}

CONFIDENCE_LEVELS = {"high", "medium", "low"}


def build_response(
    answer: str,
    citations: List[Dict[str, Any]],
    answer_type: str = "grounded_answer",
    confidence: str = "medium",
    limitations: str = "",
    recommended_action: str = ""
) -> Dict[str, Any]:
    if answer_type not in ANSWER_TYPES:
        raise ValueError(f"Unknown answer_type: {answer_type!r}. Expected one of {sorted(ANSWER_TYPES)}")
    if confidence not in CONFIDENCE_LEVELS:
        raise ValueError(f"Unknown confidence: {confidence!r}. Expected one of {sorted(CONFIDENCE_LEVELS)}")

    return {
        "answer": answer,
        "answer_type": answer_type,
        "citations": citations,
        "confidence": confidence,
        "limitations": limitations,
        "recommended_action": recommended_action
    }
