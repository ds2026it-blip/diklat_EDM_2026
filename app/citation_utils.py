from typing import Dict, Any, List


def format_pages(page_start, page_end) -> str:
    """Format a PDF page range: 'PDF p.78' or 'PDF pp.42-49'. Page numbers are PDF page indexes."""
    if page_start is None:
        return "page unknown"
    if page_end is None or page_end == page_start:
        return f"PDF p.{page_start}"
    return f"PDF pp.{page_start}-{page_end}"


def build_citation(payload: Dict[str, Any], score: float | None = None) -> Dict[str, Any]:
    citation = {
        "chunk_id": payload.get("chunk_id"),
        "citation_label": payload.get("citation_label"),
        "document_title": payload.get("document_title"),
        "document_version": payload.get("document_version"),
        "content_type": payload.get("content_type"),
        "source_object_type": payload.get("source_object_type"),
        "page_start": payload.get("page_start"),
        "page_end": payload.get("page_end"),
        "chapter_title": payload.get("chapter_title"),
        "section_title": payload.get("section_title"),
        "sensitivity": payload.get("sensitivity"),
        "access_level": payload.get("access_level"),
        "relevance_score": score
    }

    if payload.get("clause_number"):
        citation["clause_number"] = payload.get("clause_number")

    if payload.get("table_name"):
        citation["table_name"] = payload.get("table_name")

    if payload.get("row_key"):
        citation["row_key"] = payload.get("row_key")

    if payload.get("form_name"):
        citation["form_name"] = payload.get("form_name")

    if payload.get("visual_title"):
        citation["visual_title"] = payload.get("visual_title")

    return citation


def build_evidence_block(citations: List[Dict[str, Any]]) -> str:
    lines = []
    for idx, cite in enumerate(citations, start=1):
        lines.append(f"{idx}. [{cite.get('chunk_id')}]")
        lines.append(f"   Source: {cite.get('citation_label')}")
        lines.append(f"   Content Type: {cite.get('content_type')}")
        lines.append(f"   Object Type: {cite.get('source_object_type')}")
        lines.append(f"   Page: {format_pages(cite.get('page_start'), cite.get('page_end'))}")
        if cite.get("clause_number"):
            lines.append(f"   Clause: {cite.get('clause_number')}")
        if cite.get("table_name"):
            lines.append(f"   Table: {cite.get('table_name')}")
        if cite.get("row_key"):
            lines.append(f"   Row: {cite.get('row_key')}")
        if cite.get("form_name"):
            lines.append(f"   Form: {cite.get('form_name')}")
        if cite.get("visual_title"):
            lines.append(f"   Visual: {cite.get('visual_title')}")
        if cite.get("relevance_score") is not None:
            lines.append(f"   Relevance Score: {cite.get('relevance_score'):.4f}")
        lines.append("")
    return "\n".join(lines)
