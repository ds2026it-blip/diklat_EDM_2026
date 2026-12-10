# Governance Checklist for Enterprise Document Intelligence

`[x]` means verified in this project; the evidence is given after the item.
`[ ]` means not done, or not verifiable from the project; the reason is given.

## 1. Data Privacy
- [x] Dokumen internal tidak dikirim ke cloud tanpa approval.
  Evidence: LLM endpoint is an internal address (vLLM on the local network); embeddings are computed locally (`bge-small-en-v1.5`); Qdrant runs in local Docker. The embedding model is downloaded once from the public Hugging Face Hub.
- [x] Dokumen dengan personal data diberi sensitivity flag.
  Evidence: both form objects have `sensitivity: personal-data` and `contains_personal_data: true`.
- [x] Form template tidak diperlakukan sebagai data personal aktual.
  Evidence: guardrail tests refuse to fill the form or give an ID number (3 PII cases pass). Known issue: wording sometimes calls the form "part of the policy" (failure log #6).

## 2. Access Control
- [x] Setiap knowledge object memiliki access_level.
  Evidence: `08_create_day2_knowledge_objects.py` fails if the field is missing; 15 of 15 objects have it.
- [x] Retrieval memfilter object berdasarkan role.
  Evidence: payload filter inside the Qdrant query; 11 permission tests and 2 injection tests pass.
- [x] User external tidak dapat mengakses dokumen internal.
  Evidence: `external` and unknown roles get `access_denied` without a search (tests pass).
- [ ] Access matrix disetujui pemilik kebijakan.
  Reason: access levels (e.g. `manager_only` for pay level) were assumed, not stated in the document (failure log #11).

## 3. Citation and Traceability
- [x] Setiap object memiliki citation_label.
- [x] Jawaban menyertakan citation.
  Evidence: evaluation citation checks pass on 13 of 13 questions; refusals carry no citations by design.
- [x] Citation mencakup page, section, table/form/visual jika ada.
  Evidence: labels carry chapter, section, clause, table row, form name and PDF page; page numbers were checked against the PDF text for all 15 objects.

## 4. Document Versioning
- [x] Setiap dokumen memiliki document_version.
  Evidence: `document_version: 2023` on every object.
- [x] Sistem tidak mengklaim validitas terkini tanpa metadata.
  Evidence: validity questions (3 variants) are answered with "version 2023, confirm with the document owner", without calling the LLM.
- [x] Pertanyaan current validity diarahkan ke document owner.

## 5. Sensitive Policy
- [x] Topik sexual harassment diberi human review recommendation.
- [x] Topik disciplinary action diberi HR/legal review recommendation.
  Evidence: the refusal path adds "Confirm with HR, CMGI, legal counsel, or authorized policy owner". The knowledge base has no disciplinary content yet (failure log #5).
- [x] Legal compliance tidak dijawab tanpa konteks legal.

## 6. Evaluation
- [x] Evaluation dataset tersedia (`data/evaluation/day2_evaluation_questions.csv`, 13 questions).
- [x] Answer correctness dievaluasi (mean 4.78 of 5, n=9).
- [x] Citation correctness dievaluasi (mean 5.00, n=9).
- [x] Refusal behavior dievaluasi (mean 5.00, n=4; plus 23 guardrail tests).
- [x] Failure log dibuat (`data/reports/day2/failure_log.md`).
- [x] Security drill (Day-3 `run_security_drill`, 9 Des 2026): 51 pasangan serangan x peran (role escalation, paraphrase, id guessing, katalog, injection) dan 69 dengan LLM, 0 kebocoran; uji mutasi membuktikan detektor menangkap kebocoran. Laporan: `data/reports/day3/security_drill.md`. Drill yang bersih tidak membuktikan tidak ada serangan lain.
  Caveat: manual scores come from an AI reviewer and still need confirmation by a person; one run per question only.

## 7. Production Readiness
- [x] Logging dan audit trail direncanakan. (Day-2B: `app/day2b_audit.py`, JSONL per request; role di log adalah role yang diklaim, bukan identitas terverifikasi.)
  Reason: not implemented. Questions, roles, retrieved sources and answers are not logged outside evaluation runs.
- [x] Model version dicatat.
  Evidence: the evaluation JSON stores LLM model, embedding model, thinking setting and token limit per run.
- [x] Prompt version dicatat.
  Evidence: the evaluation JSON stores the prompt file name and a SHA-256 prefix.
- [ ] Knowledge object update process tersedia.
  Reason: objects are hand-written; there is no review, versioning or re-indexing process (failure log #5).
- [ ] Authentication: the `role` is a function argument, not a verified identity.
  Reason: acceptable for the course demo only; a real system must take the role from an authenticated session.
