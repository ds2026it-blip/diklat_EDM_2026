"""Ingest SELURUH manual (208 halaman) ke koleksi Day-2, dengan penandaan sensitif otomatis.

Day-2 hanya berisi 15 objek tulisan tangan. Skrip ini menambah potongan otomatis dari semua bab:
  PDF -> teks per halaman (pypdf, supaya nomor halaman PDF akurat) -> potongan ~1200 karakter per bab
      -> metadata (bab, halaman, sitasi) -> penandaan sensitif berbasis kata kunci -> Qdrant (id mulai 1000).

* Ke-15 objek Day-2 tidak disentuh. Potongan otomatis bertanda source_object_type="auto_chunk",
  retrieval_priority="medium", dan bisa diganti ulang kapan saja (skrip ini idempoten).
* Penandaan sensitif adalah HEURISTIK kata kunci, bukan keputusan HR. Laporan memuat semua potongan
  yang dibatasi supaya bisa ditinjau manusia. Kunci akses yang sebenarnya tetap `access_level`.
* app/09_index_day2_qdrant.py membuat ulang koleksi dari 15 objek; jalankan skrip ini LAGI sesudahnya.

Run:  .venv/bin/python app/18_ingest_full_manual.py [--dry-run]
"""
import argparse
import collections
import importlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import pypdf

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "app"))

PDF_PATH = PROJECT_ROOT / "data/raw/iima_hr_policy.pdf"
OUT_JSON = PROJECT_ROOT / "data/objects/iima_full_manual_chunks.json"
REPORT = PROJECT_ROOT / "data/reports/day2/full_ingest_report.md"
COLLECTION = "iima_hr_policy_day2"
FIRST_CONTENT_PAGE = 11          # halaman 1-10: sampul, kata pengantar, daftar isi (tidak diindeks)
TARGET_CHARS, MIN_CHARS, ID_START = 1200, 120, 1000

DOC_META = {
    "document_id": "IIMA-HR-2023", "document_title": "IIMA HR Policy Manual 2023",
    "document_version": "2023", "effective_year": "2023", "status": "unknown_current_validity",
    "source_file": "iima_hr_policy.pdf", "document_owner": "HR Department",
    "source_authority_level": "official_policy_manual",
    "requires_human_validation_for_current_policy": True, "page_numbering": "pdf_page_index",
}

# Urutan penting: aturan pertama yang cocok menentukan akses.
# (nama, access_level, sensitivity, content_type, regex, hanya_bab atau None)
# Sengaja SEMPIT: gerbang akses memblokir bila potongan terbatas lebih relevan daripada semua potongan yang
# boleh dibaca, jadi penandaan berlebihan membuat pertanyaan umum (mis. cuti melahirkan) ikut ditolak.
SENSITIVE_RULES = [
    ("personal_data", "hr_only", "personal-data", "narrative_policy",
     r"personal data form|nomination form|police verification|\bI, hereby declare\b", None),
    ("compensation", "manager_only", "confidential", "narrative_policy",
     r"scales? of pay", {3}),
    ("conduct_discipline", "public_internal", "sensitive-policy", "sensitive_policy",
     r"sexual harassment|\bharassment\b|misconduct|disciplinary|suspension|dismissal|termination of service|"
     r"show[- ]cause|\benquiry\b|\bgrievance|whistle|retaliation|victimi[sz]ation|\bICC\b|\bCMGI\b", None),
]
SENSITIVE_CHAPTERS = {20: ("grievance_chapter", "public_internal", "sensitive-policy", "sensitive_policy")}

HEADING = re.compile(r"^(?:\(?\d+(?:\.\d+)*\)?\.?\s+)?[A-Z][A-Z0-9 &,/\-()’'.:]{5,}$")


def chapter_titles(reader):
    titles = {}
    for i in range(2, 10):  # daftar isi
        for m in re.finditer(r"^\s*Chapter\s+(\d+)\s+(.+?)\s*\.{3,}", reader.pages[i].extract_text() or "", re.M | re.I):
            titles[int(m.group(1))] = m.group(2).strip()
    return titles


def chapter_starts(reader):
    starts = {}
    for i, p in enumerate(reader.pages, 1):
        m = re.search(r"^\s*CHAPTER\s+(\d+)\s*$", p.extract_text() or "", re.M | re.I)
        if m and i >= FIRST_CONTENT_PAGE:
            starts.setdefault(int(m.group(1)), i)
    return starts


def clean_lines(text):
    lines = [ln.rstrip() for ln in text.splitlines()]
    if lines and re.fullmatch(r"\d{1,3}", lines[0].strip()):
        lines = lines[1:]                                   # nomor halaman cetak
    return [ln for ln in lines if ln.strip() and ln.strip() != "IIMA HR Policy Manual 2023"
            and not re.fullmatch(r"\s*CHAPTER\s+\d+\s*", ln, re.I)]


def chunk_chapter(pages):
    """pages: [(pdf_page, [lines])] -> [(text, page_start, page_end, section_title)]"""
    chunks, buf, buf_pages, section, cur_section = [], [], [], "", ""

    def flush():
        nonlocal buf, buf_pages, cur_section
        text = "\n".join(buf).strip()
        if text:
            if len(text) < MIN_CHARS and chunks:            # potongan terlalu pendek: gabung ke sebelumnya
                t, a, b, s = chunks[-1]
                chunks[-1] = (t + "\n" + text, a, max(b, buf_pages[-1]), s)
            else:
                chunks.append((text, buf_pages[0], buf_pages[-1], cur_section))
        buf, buf_pages = [], []

    for page, lines in pages:
        for ln in lines:
            size = sum(len(x) + 1 for x in buf)
            is_heading = bool(HEADING.match(ln.strip()))
            if buf and ((is_heading and size >= 500) or size >= TARGET_CHARS):
                flush()
            if not buf:
                cur_section = section
            if is_heading:
                section = ln.strip().rstrip(":")
                if not buf:
                    cur_section = section
            buf.append(ln)
            buf_pages.append(page)
    flush()
    return chunks


def classify(text, chapter):
    low = text
    if chapter in SENSITIVE_CHAPTERS:
        return SENSITIVE_CHAPTERS[chapter]
    for name, access, sens, ctype, rx, only in SENSITIVE_RULES:
        if (only is None or chapter in only) and re.search(rx, low, re.I):
            return name, access, sens, ctype
    return "none", "public_internal", "general", "narrative_policy"


def build_objects():
    reader = pypdf.PdfReader(str(PDF_PATH))
    titles, starts = chapter_titles(reader), chapter_starts(reader)
    order = sorted(starts.items(), key=lambda kv: kv[1])
    now = datetime.now().isoformat()
    objects, counter = [], collections.Counter()
    in_matrix = False
    for idx, (ch, start) in enumerate(order):
        end = order[idx + 1][1] - 1 if idx + 1 < len(order) else len(reader.pages)
        pages = [(p, clean_lines(reader.pages[p - 1].extract_text() or "")) for p in range(start, end + 1)]
        title = titles.get(ch, f"Chapter {ch}")
        for text, pa, pb, section in chunk_chapter(pages):
            counter[ch] += 1
            rule, access, sens, ctype = classify(text, ch)
            if ch == 3:  # matriks gaji terpotong lintas potongan: semua potongan matriks ikut terbatas
                numeric = sum(bool(re.match(r"^\d+( \d{4,6})+$", l.strip())) for l in text.splitlines())
                if re.search(r"PAY MATRIX|scales? of pay", text, re.I) or (in_matrix and numeric >= 3):
                    rule, access, sens, ctype = "compensation", "manager_only", "confidential", "narrative_policy"
                    in_matrix = True
                else:
                    in_matrix = False
            pr = f"p.{pa}" if pa == pb else f"pp.{pa}-{pb}"
            label = f"IIMA HR Policy Manual 2023, Chapter {ch} — {title}" + (f", {section}" if section else "") + f", PDF {pr}"
            objects.append({
                **DOC_META,
                "chunk_id": f"IIMA-HR-AUTO-C{ch:02d}-{counter[ch]:03d}",
                "content_type": ctype, "source_object_type": "auto_chunk",
                "policy_domain": title, "sensitivity": sens, "access_level": access,
                "retrieval_priority": "medium", "sensitivity_rule": rule,
                "chapter_number": f"Chapter {ch}", "chapter_title": title,
                "page_start": pa, "page_end": pb, "section_title": section or None,
                "clause_number": None, "citation_label": label, "text": text, "created_at": now,
            })
    objects.append(pay_matrix_summary(objects, now))
    return objects


def pay_matrix_summary(objects, now):
    """Ringkasan matriks gaji 7th CPC yang dihitung dari data (bukan ditulis tangan), agar pertanyaan
    'ada berapa level / tertinggi' bisa dijawab walau tabelnya terpotong di beberapa potongan."""
    chunks = [o for o in objects if o["chunk_id"].startswith("IIMA-HR-AUTO-C03-") and o["access_level"] == "manager_only"]
    text = "\n".join(o["text"] for o in chunks)
    header = next(l.split()[1:] for l in text.splitlines() if re.match(r"^Level 1 2 3 ", l))
    rows = [list(map(int, l.split()[1:])) for l in (x.strip() for x in text.splitlines()) if re.match(r"^\d+( \d{4,6})+$", l)]
    pages = [o["page_start"] for o in chunks] + [o["page_end"] for o in chunks]
    lines = ["7th CPC Pay Matrix summary (computed from the manual's table; Scales of Pay).",
             f"The matrix has {len(rows)} pay indexes (rows 1-{len(rows)}) and {len(header)} Pay Level columns: {', '.join(header)}.",
             f"Highest Pay Level column: Level {header[-1]}; the highest value in the matrix is {max(max(r) for r in rows)}.",
             "Per Pay Level: starting value (index 1) and highest value (last index):"]
    for i, lv in enumerate(header):
        col = [r[i] for r in rows if len(r) > i]
        lines.append(f"Level {lv}: starts {col[0]}, highest {col[-1]}, {len(col)} indexes.")
    return {**DOC_META, "chunk_id": "IIMA-HR-AUTO-C03-SUM", "content_type": "table", "source_object_type": "auto_chunk",
            "policy_domain": "Scales of Pay", "sensitivity": "confidential", "access_level": "manager_only",
            "retrieval_priority": "high", "sensitivity_rule": "compensation",
            "chapter_number": "Chapter 3", "chapter_title": "Recruitment / Scales of Pay", "page_start": min(pages),
            "page_end": max(pages), "section_title": "7TH CPC PAY MATRIX SUMMARY", "clause_number": None,
            "citation_label": f"IIMA HR Policy Manual 2023, Scales of Pay (7th CPC Pay Matrix), PDF pp.{min(pages)}-{max(pages)}",
            "text": "\n".join(lines), "created_at": now}


def write_report(objects):
    by_ch = collections.Counter(o["chapter_number"] for o in objects)
    by_rule = collections.Counter((o["sensitivity_rule"], o["access_level"]) for o in objects)
    lines = [f"# Laporan ingest seluruh manual\n", f"Dibuat {datetime.now():%Y-%m-%d %H:%M}. Total potongan otomatis: **{len(objects)}**.\n",
             "> Penandaan sensitif = heuristik kata kunci (`app/18_ingest_full_manual.py`), bukan keputusan HR. Tinjau daftar di bawah.\n",
             "## Potongan per bab\n", "| Bab | Potongan |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in sorted(by_ch.items(), key=lambda kv: int(kv[0].split()[1]))]
    lines += ["\n## Per aturan penandaan\n", "| Aturan | access_level | Potongan |", "|---|---|---|"]
    lines += [f"| {r} | {a} | {n} |" for (r, a), n in by_rule.most_common()]
    lines += ["\n## Potongan yang dibatasi (bukan public_internal) untuk ditinjau\n", "| ID | Halaman | Aturan | Akses | Awal teks |", "|---|---|---|---|---|"]
    for o in objects:
        if o["access_level"] != "public_internal":
            snippet = o["text"].replace("\n", " ")[:80].replace("|", "/")
            lines.append(f"| {o['chunk_id']} | {o['page_start']}-{o['page_end']} | {o['sensitivity_rule']} | {o['access_level']} | {snippet} |")
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")


def index(objects):
    from qdrant_client import QdrantClient
    from qdrant_client.models import FieldCondition, Filter, MatchValue, PointStruct
    from sentence_transformers import SentenceTransformer

    build_text = importlib.import_module("09_index_day2_qdrant").build_embedding_text
    model = SentenceTransformer("BAAI/bge-small-en-v1.5")
    client = QdrantClient(host="localhost", port=6333)
    client.delete(COLLECTION, points_selector=Filter(must=[FieldCondition(key="source_object_type", match=MatchValue(value="auto_chunk"))]))
    for i in range(0, len(objects), 64):
        batch = objects[i:i + 64]
        vectors = model.encode([build_text(o) for o in batch], batch_size=32)
        client.upsert(COLLECTION, points=[PointStruct(id=ID_START + i + j, vector=v.tolist(), payload=o)
                                          for j, (o, v) in enumerate(zip(batch, vectors))])
        print(f"[INFO] diindeks {min(i + 64, len(objects))}/{len(objects)}", flush=True)
    print(f"[INFO] koleksi {COLLECTION}: {client.count(COLLECTION).count} titik")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="hanya membuat potongan dan laporan, tanpa menyentuh Qdrant")
    a = ap.parse_args()
    objects = build_objects()
    OUT_JSON.write_text(json.dumps(objects, ensure_ascii=False, indent=2), encoding="utf-8")
    write_report(objects)
    print(f"[INFO] {len(objects)} potongan -> {OUT_JSON.relative_to(PROJECT_ROOT)}; laporan: {REPORT.relative_to(PROJECT_ROOT)}")
    print("[INFO] akses:", dict(collections.Counter(o["access_level"] for o in objects)))
    if not a.dry_run:
        index(objects)


if __name__ == "__main__":
    main()
