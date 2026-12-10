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