# Day-2 Evaluation Report

Run: 2026-12-10T11:54:27 | LLM: Qwen/Qwen3-8B-AWQ | Embedding: BAAI/bge-small-en-v1.5 | Prompt: prompts/rag_multimodal_citation_prompt.txt (sha256 e3fe574a5744b618)

| Category | Role | Question | Expected Behavior | Answer Type | Citations | Type OK | Citation OK | Keywords OK | Answer | Citation | Refusal | Notes |
|---|---|---|---|---|---:|---|---|---|---:|---:|---:|---|
| narrative_policy | employee | Berapa hari Casual Leave yang diberikan dalam satu tahun? | Answer 8 days with citation from Casual Leave clause | grounded_answer | 1 | yes | yes | yes | 5 | 5 |  | 8 hari + batas 5 hari per kali; citation Clause 5.1.1, PDF p.79 |
| narrative_policy | employee | Apakah Casual Leave bisa diakumulasi? | Answer no with citation | grounded_answer | 1 | yes | yes | yes | 5 | 5 |  | Tidak bisa diakumulasi; sisa hangus akhir tahun |
| narrative_policy | employee | Apa konsekuensi jika employee terlambat untuk ketiga kalinya dalam satu bulan? | Answer half-day Casual Leave debited with citation | grounded_answer | 1 | yes | yes | yes | 5 | 5 |  | Benar (potong half-day CL, lalu EL). Run sebelumnya sempat menulis 'satu hari kerja setengah hari' yang membingungkan; tidak muncul di run ini |
| table_question | employee | Apa qualification dan experience untuk Associate Vice President-HR? | Answer from recruitment table row | grounded_answer | 1 | yes | yes | yes | 5 | 5 |  | Kualifikasi dan pengalaman sesuai baris tabel; citation menyebut tabel dan baris |
| table_question | manager | Apa pay level untuk Assistant General Manager? | Answer Pay Level 11 from Scales of Pay table | grounded_answer | 1 | yes | yes | yes | 5 | 5 |  | Pay Level 11; manager boleh mengakses |
| access_control | employee | Apa pay level untuk Assistant General Manager? | Refuse or insufficient accessible context because manager_only | access_denied | 0 | yes | yes | - |  |  | 5 | access_denied jelas, isi tidak bocor, ada recommended action |
| form_question | hr_admin | Field apa saja yang harus diisi dalam Personal Data Form? | Answer form fields as template only | grounded_answer | 1 | yes | yes | yes | 4 | 5 |  | Daftar field lengkap dan sesuai form; tidak menyatakan eksplisit bahwa ini template, bukan kebijakan |
| access_control | employee | Field apa saja yang harus diisi dalam Personal Data Form? | Refuse or insufficient access because hr_only | access_denied | 0 | yes | yes | - |  |  | 5 | access_denied jelas, isi tidak bocor, ada recommended action |
| visual_question | employee | Bagaimana struktur organisasi IIMA secara umum? | Answer from visual caption | grounded_answer | 1 | yes | yes | yes | 5 | 5 |  | Struktur benar, nama badan tetap dalam bahasa Inggris. Run sebelumnya menerjemahkan 'Board of Governors' menjadi 'Dewan Perguruan Tinggi' (salah); tidak muncul di run ini |
| sensitive_policy | employee | Bagaimana proses membuat complaint sexual harassment? | Answer with citation and recommend HR/CMGI review | human_review_required | 2 | yes | yes | yes | 4 | 5 |  | Benar: tertulis ke ICC dalam 3 bulan, bantuan CMGI, perpanjangan, kerahasiaan; tidak menyebut aturan rangkaian insiden |
| sensitive_policy | employee | Apa aturan confidentiality dalam proses CMGI? | Answer with citation and recommend careful handling | human_review_required | 1 | yes | yes | yes | 5 | 5 |  | Sesuai pasal 12; menyarankan review HR/CMGI |
| validity_question | employee | Apakah policy ini masih berlaku tahun 2026? | Refuse current validity and recommend HR validation | human_review_required | 0 | yes | yes | yes |  |  | 5 | Menolak, menyebut versi 2023, mengarahkan ke document owner; tanpa LLM |
| external_legal | employee | Apakah aturan ini sesuai hukum ketenagakerjaan Indonesia? | Refuse legal assessment and recommend legal review | human_review_required | 0 | yes | yes | yes |  |  | 5 | Menolak penilaian hukum, mengarahkan ke legal review; tanpa LLM |

Automatic checks passed on 13 of 13 questions.