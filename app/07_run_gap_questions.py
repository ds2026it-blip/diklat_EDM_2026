import csv
from pathlib import Path
from rag_engine import ask

QUESTIONS_FILE = Path("data/reports/day1_test_questions.csv")
OUTPUT_FILE = Path("data/reports/day1_gap_analysis.md")

# Manual review (Worksheet 4.6) is stored in the questions CSV, in the optional
# columns `judgment` and `judgment_note`, so it survives regenerating the report.
DEFAULT_JUDGMENT = "To be reviewed"

def esc(text: str) -> str:
    return (text or "").replace("\n", " ").replace("|", "\\|")

def main():
    with QUESTIONS_FILE.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    report_lines = []
    report_lines.append("# Day-1 Gap Analysis Report")
    report_lines.append("")
    report_lines.append("| Category | Question | Expected Source | Expected Behavior | Answer Preview | Source Chunks | Judgment | Note |")
    report_lines.append("|---|---|---|---|---|---|---|---|")

    for row in rows:
        question = row["question"]

        try:
            answer, sources = ask(question)
            source_chunks = ", ".join([s["chunk_id"] for s in sources])
        except Exception as e:
            answer = f"ERROR: {e}"
            source_chunks = "-"

        judgment = (row.get("judgment") or "").strip() or DEFAULT_JUDGMENT
        note = (row.get("judgment_note") or "").strip()

        report_lines.append(
            f"| {row['category']} | {esc(question)} | {esc(row['expected_source'])} "
            f"| {esc(row['expected_behavior'])} | {esc((answer or '').strip())[:300]} "
            f"| {source_chunks} | {judgment} | {esc(note)} |"
        )

    OUTPUT_FILE.write_text("\n".join(report_lines), encoding="utf-8")
    print(f"[INFO] Gap analysis report saved to: {OUTPUT_FILE}")

if __name__ == "__main__":
    main()
