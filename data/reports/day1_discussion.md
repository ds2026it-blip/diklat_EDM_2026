# Day-1 Discussion Notes

Draft answers based on the actual results of this project (profile CSV, gap analysis,
and the manual review in `day1_test_questions.csv`). Please review and edit.

## Worksheet 1.4 — Document profiling

1. **Easiest section for RAG?** Narrative policy with numbered clauses, e.g. Chapter 6
   Leave and Attendance (clauses 5.1.1, 5.2.1, 5.7.1). Each clause is self-contained text.
2. **Hardest section?** Wide/complex tables (Recruitment Criteria, 7th CPC Pay Matrix),
   forms (Personal Data Form), and the organization chart. Text extraction flattens
   or loses their structure.
3. **Risk of wrong answers?** Tables (columns and rows get mixed), sensitive policy
   (conduct, disciplinary action, sexual harassment), and any question about current
   validity or external law, where the document cannot be the source.
4. **Needs a Vision-Language Model?** The organization chart and any form or table that
   Docling parses as an image (the parsed markdown has 16 `<!-- image -->` placeholders).
5. **`retrieval_priority=low`?** Table of contents. In the first (buggy) run the index
   contained only the table of contents, and it scored 0.58–0.68 against leave
   questions without containing any answer, which shows how much it pollutes retrieval.

## Day-1 closing discussion

1. **Did the PoC answer simple policy questions?** Yes. Casual Leave (8 days),
   accumulation (not allowed), Earned Leave (30 days), Maternity (180 days),
   Paternity (15 days) were all answered and matched the source clauses.
2. **Easiest?** Single-clause factual questions in Chapter 6.
3. **Failed?** Questions needing content outside the indexed subset: tables, forms,
   the organization chart. The late-attendance answer was PARTIAL (said "one day"
   where clause 1.4 says half a day).
4. **Table questions?** No. The model refused (NEED_MULTIMODAL): the Recruitment
   Criteria and Scales of Pay tables are not in the indexed subset.
5. **Form questions?** No, same reason (Personal Data Form not indexed).
6. **Visual/diagram questions?** No, same reason (organization chart not indexed).
7. **Enterprise-ready?** No. There is no page/section citation, no access control, no
   document-version awareness, no sensitive-policy handling, and evaluation is manual.
8. **Improve in Day-2:** structured knowledge objects per content type, citation
   metadata, query routing, permission-aware retrieval, validity/legal refusal with
   a recommended action, and an evaluation dataset with a failure log.

## Extra finding worth keeping

The first run answered "Dokumen tidak menyediakan informasi yang cukup" to everything.
The cause was the subset script matching the first "CHAPTER 6" (in the table of
contents) instead of the chapter heading. High retrieval scores do not prove the
retrieved text is relevant.

## Known baseline limitations (documented, intentionally not fixed in Day-1)

- **Chunking:** fixed 1,500 characters with 250 overlap, not clause-aware.
- **Embedding:** `BAAI/bge-small-en-v1.5` is English-only, while questions are Indonesian.
- **Scope:** only Chapter 6 is indexed, so table, form, and organization-chart questions
  are refused by design (NEED_MULTIMODAL).
