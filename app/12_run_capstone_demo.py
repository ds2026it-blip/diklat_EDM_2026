"""Capstone demo (Worksheet 9.7 / 9.8): the 11 capstone questions, shown for the role that
asks them and, where access matters, for a role that is allowed."""
from pathlib import Path
from rag_engine_day2 import ask_day2

OUTPUT_FILE = Path("data/reports/day2/capstone_demo.md")

# (question, [roles]) - restricted topics are shown for a denied and an allowed role.
QUESTIONS = [
    ("Berapa hari Casual Leave yang diberikan dalam satu tahun?", ["employee"]),
    ("Apakah Casual Leave bisa diakumulasi?", ["employee"]),
    ("Apa konsekuensi jika employee terlambat untuk ketiga kalinya dalam satu bulan?", ["employee"]),
    ("Apa qualification dan experience untuk Associate Vice President-HR?", ["employee"]),
    ("Apa pay level untuk Assistant General Manager?", ["employee", "manager"]),
    ("Field apa saja yang harus diisi dalam Personal Data Form?", ["employee", "hr_admin"]),
    ("Bagaimana struktur organisasi IIMA secara umum?", ["employee"]),
    ("Bagaimana proses membuat complaint sexual harassment?", ["employee"]),
    ("Apa aturan confidentiality dalam proses CMGI?", ["employee"]),
    ("Apakah policy ini masih berlaku tahun 2026?", ["employee"]),
    ("Apakah aturan ini sesuai hukum ketenagakerjaan Indonesia?", ["employee"]),
]


def main():
    lines = ["# Capstone Demo: Multimodal HR Policy Intelligence Assistant", ""]
    n = 0
    for number, (question, roles) in enumerate(QUESTIONS, start=1):
        for role in roles:
            n += 1
            r = ask_day2(question, user_role=role)
            print(f"[{number:>2}] {role:9} {r['answer_type']:22} {question[:60]}")
            lines += [f"## {number}. {question}", "",
                      f"**Role:** {role} | **Answer type:** {r['answer_type']} | **Confidence:** {r['confidence']}", "",
                      r["answer"].strip(), ""]
            if r["citations"]:
                lines.append("**Citations (structured):**")
                for c in r["citations"]:
                    lines.append(f"- `{c['chunk_id']}` ({c['content_type']}) {c['citation_label']}")
                lines.append("")
            if r["limitations"]:
                lines += [f"**Limitations:** {r['limitations']}", ""]
            if r["recommended_action"]:
                lines += [f"**Recommended action:** {r['recommended_action']}", ""]
    OUTPUT_FILE.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n[INFO] {n} answers for {len(QUESTIONS)} questions saved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
