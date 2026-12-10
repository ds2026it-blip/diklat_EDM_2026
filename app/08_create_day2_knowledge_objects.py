import json
from pathlib import Path
from datetime import datetime

OUTPUT_FILE = Path("data/objects/iima_day2_knowledge_objects.json")
OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

# Page numbers in this project are PDF page indexes (page N in a PDF viewer),
# NOT the printed page numbers (printed + 10 = PDF page).
DOCUMENT_METADATA = {
    "document_id": "IIMA-HR-2023",
    "document_title": "IIMA HR Policy Manual 2023",
    "document_version": "2023",
    "effective_year": "2023",
    "status": "unknown_current_validity",
    "source_file": "iima_hr_policy.pdf",
    "document_owner": "HR Department",
    "source_authority_level": "official_policy_manual",
    "requires_human_validation_for_current_policy": True,
    "page_numbering": "pdf_page_index",
}

REQUIRED_FIELDS = [
    "chunk_id", "document_id", "document_title", "content_type", "source_object_type",
    "page_start", "page_end", "citation_label", "access_level", "sensitivity",
    "retrieval_priority", "text",
]

LEAVE_BASE = {
    "content_type": "narrative_policy",
    "source_object_type": "policy_clause",
    "policy_domain": "Leave and Attendance",
    "sensitivity": "general",
    "access_level": "public_internal",
    "retrieval_priority": "high",
    "chapter_number": "Chapter 6",
    "chapter_title": "Leave and Attendance",
}

objects = [
    {
        "chunk_id": "IIMA-HR-LEAVE-OFFICE-HOURS-1.1",
        **LEAVE_BASE,
        "page_start": 78, "page_end": 78,
        "section_title": "Office Hours",
        "clause_number": "1.1",
        "citation_label": "IIMA HR Policy Manual 2023, Chapter 6 — Leave and Attendance, Section 1 Office Hours, Clause 1.1, PDF p.78",
        "text": "The Institute timings are from 9:00 am to 5:45 pm, Monday to Friday. Fifteen minutes of grace period is given to each employee in case of delay due to unforeseen circumstances in the morning."
    },
    {
        "chunk_id": "IIMA-HR-LEAVE-LATE-ATTENDANCE-1.4",
        **LEAVE_BASE,
        "page_start": 78, "page_end": 78,
        "section_title": "Office Hours",
        "clause_number": "1.4",
        "citation_label": "IIMA HR Policy Manual 2023, Chapter 6 — Leave and Attendance, Section 1 Office Hours, Clause 1.4, PDF p.78",
        "text": "Late attendance up to an hour for not more than two occasions in a month may be condoned by the Supervisor. Half-a-day Casual Leave will be debited for reporting late on the third occurrence. If Casual Leave balance is nil, it will lead to deduction of Earned Leave."
    },
    {
        "chunk_id": "IIMA-HR-LEAVE-CASUAL-5.1.1",
        **LEAVE_BASE,
        "page_start": 79, "page_end": 79,
        "section_title": "Casual Leave",
        "clause_number": "5.1.1",
        "citation_label": "IIMA HR Policy Manual 2023, Chapter 6 — Leave and Attendance, Section 5.1 Casual Leave, Clause 5.1.1, PDF p.79",
        "text": "Casual Leave admissible to an employee is eight days for a calendar year, subject to the condition that not more than five days' Casual Leave may be allowed at a time."
    },
    {
        "chunk_id": "IIMA-HR-LEAVE-CASUAL-5.1.7",
        **LEAVE_BASE,
        "page_start": 80, "page_end": 80,
        "section_title": "Casual Leave",
        "clause_number": "5.1.7",
        "citation_label": "IIMA HR Policy Manual 2023, Chapter 6 — Leave and Attendance, Section 5.1 Casual Leave, Clause 5.1.7, PDF p.80",
        "text": "Casual Leave cannot be accumulated. Leave not availed in a particular calendar year will lapse at the end of that year."
    },
    {
        "chunk_id": "IIMA-HR-LEAVE-EARNED-5.2.1",
        **LEAVE_BASE,
        "page_start": 80, "page_end": 80,
        "section_title": "Earned Leave",
        "clause_number": "5.2.1",
        "citation_label": "IIMA HR Policy Manual 2023, Chapter 6 — Leave and Attendance, Section 5.2 Earned Leave, Clause 5.2.1, PDF p.80",
        "text": "Administrative staff is entitled to 30 days of Earned Leave. Fifteen days will be credited to the employee's account on 1st January and 15 days on 1st July."
    },
    {
        "chunk_id": "IIMA-HR-LEAVE-MATERNITY-5.6.1",
        **LEAVE_BASE,
        "page_start": 83, "page_end": 83,
        "section_title": "Maternity Leave",
        "clause_number": "5.6.1.1",
        "citation_label": "IIMA HR Policy Manual 2023, Chapter 6 — Leave and Attendance, Section 5.6 Maternity Leave, Clause 5.6.1.1, PDF p.83",
        "text": "Maternity Leave is admissible to married or unmarried female employees during pregnancy for 180 days, admissible only to employees with less than two surviving children."
    },
    {
        "chunk_id": "IIMA-HR-LEAVE-PATERNITY-5.7.1",
        **LEAVE_BASE,
        "page_start": 83, "page_end": 83,
        "section_title": "Paternity Leave",
        "clause_number": "5.7.1",
        "citation_label": "IIMA HR Policy Manual 2023, Chapter 6 — Leave and Attendance, Section 5.7 Paternity Leave, Clause 5.7.1, PDF p.83",
        "text": "A male government servant with less than two surviving children may be granted Paternity Leave for 15 days, up to 15 days before or up to six months from the date of delivery of the child."
    },
    {
        "chunk_id": "IIMA-HR-RECRUITMENT-AVP-HR",
        **DOCUMENT_METADATA,
        "content_type": "table_row",
        "source_object_type": "table",
        "policy_domain": "Recruitment",
        "sensitivity": "general",
        "access_level": "public_internal",
        "retrieval_priority": "high",
        "page_start": 23, "page_end": 23,
        "chapter_number": "Chapter 3",
        "chapter_title": "Recruitment Policy",
        "section_title": "Recruitment Criteria for Various Posts",
        "table_name": "Recruitment Criteria for Various Posts",
        "row_key": "Associate Vice President-HR",
        "citation_label": "IIMA HR Policy Manual 2023, Chapter 3 — Recruitment Policy, Recruitment Criteria table, row: Associate Vice President-HR, PDF p.23",
        "text": "Position: Associate Vice President-HR. Qualification: Post-graduate degree in HRM or related fields. Experience: Minimum 20 years of experience with at least five years at senior management level. Age: Max. 55 years. Nature of Duty: To provide strategic directions and administrative support on HR dimensions."
    },
    {
        "chunk_id": "IIMA-HR-RECRUITMENT-AGM-HR",
        **DOCUMENT_METADATA,
        "content_type": "table_row",
        "source_object_type": "table",
        "policy_domain": "Recruitment",
        "sensitivity": "general",
        "access_level": "public_internal",
        "retrieval_priority": "high",
        "page_start": 26, "page_end": 26,
        "chapter_number": "Chapter 3",
        "chapter_title": "Recruitment Policy",
        "section_title": "Recruitment Criteria for Various Posts",
        "table_name": "Recruitment Criteria for Various Posts",
        "row_key": "Assistant General Manager - HR",
        "citation_label": "IIMA HR Policy Manual 2023, Chapter 3 — Recruitment Policy, Recruitment Criteria table, row: Assistant General Manager - HR, PDF p.26",
        "text": "Position: Assistant General Manager - HR. Qualification: Graduate with First Class and full-time MBA HR degree from reputed institute. Experience: At least 10 years of post-qualification experience in HR including Personnel, Pay Roll, Vigilance, Administration, Legal, with about 8 years in supervisory position. Age: Max. 50 years. Nature of Duty: HR initiatives, recruitment, wage, training and development, and union related matters."
    },
    {
        "chunk_id": "IIMA-HR-PAYLEVEL-AGM",
        **DOCUMENT_METADATA,
        "content_type": "table_row",
        "source_object_type": "table",
        "policy_domain": "Compensation",
        "sensitivity": "confidential",
        "access_level": "manager_only",
        "retrieval_priority": "medium",
        "page_start": 37, "page_end": 37,
        "chapter_number": "Chapter 3",
        "chapter_title": "Recruitment Policy",
        "section_title": "Scales of Pay",
        "table_name": "Scales of Pay",
        "row_key": "Assistant General Manager",
        "citation_label": "IIMA HR Policy Manual 2023, Chapter 3 — Recruitment Policy, Scales of Pay table, row: Assistant General Manager, PDF p.37",
        "text": "Designation: Assistant General Manager. Pay Level: 11."
    },
    {
        "chunk_id": "IIMA-HR-FORM-PERSONAL-DATA",
        **DOCUMENT_METADATA,
        "content_type": "form_template",
        "source_object_type": "form",
        "policy_domain": "Recruitment",
        "sensitivity": "personal-data",
        "access_level": "hr_only",
        "contains_personal_data": True,
        "retrieval_priority": "medium",
        "page_start": 42, "page_end": 49,
        "chapter_number": "Chapter 4",
        "chapter_title": "Appointments",
        "section_title": "Candidate Statement and Declaration",
        "form_name": "Personal Data Form",
        "citation_label": "IIMA HR Policy Manual 2023, Chapter 4 — Appointments, Personal Data Form, PDF pp.42-49",
        "text": "The Personal Data Form collects fields including name in full, parent's name, spouse's name, present address, permanent address, landline, mobile, emergency contact, email, date of birth, age, height, weight, identification marks, place of birth, gender, religion, caste, blood group, minority status, physical challenge status, nationality, passport number, Aadhar card number, PAN card, mother tongue, languages, illness or disability information, education, technical qualifications, experience, professional membership, references, family details, home town, and dependent declarations."
    },
    {
        "chunk_id": "IIMA-HR-FORM-JOINING-REPORT",
        **DOCUMENT_METADATA,
        "content_type": "form_template",
        "source_object_type": "form",
        "policy_domain": "Recruitment",
        "sensitivity": "personal-data",
        "access_level": "hr_only",
        "contains_personal_data": True,
        "retrieval_priority": "medium",
        "page_start": 50, "page_end": 50,
        "chapter_number": "Chapter 4",
        "chapter_title": "Appointments",
        "section_title": "Joining Report",
        "form_name": "Joining Report",
        "citation_label": "IIMA HR Policy Manual 2023, Chapter 4 — Appointments, Joining Report form, PDF p.50",
        "text": "The Joining Report is addressed to the Associate Vice President-HR and is used by the appointee to accept the appointment terms and report joining duty. It includes post name, joining date, signature, name, and date."
    },
    {
        "chunk_id": "IIMA-HR-VISUAL-ORG-CHART",
        **DOCUMENT_METADATA,
        "content_type": "visual_caption",
        "source_object_type": "organization_chart",
        "policy_domain": "Governance",
        "sensitivity": "general",
        "access_level": "public_internal",
        "retrieval_priority": "medium",
        "page_start": 14, "page_end": 14,
        "chapter_number": "Chapter 1",
        "chapter_title": "General",
        "section_title": "Governing Structure",
        "visual_title": "IIMA Governing Structure",
        "citation_label": "IIMA HR Policy Manual 2023, Chapter 1 — General, governing structure diagram, PDF p.14",
        "text": "The organization chart presents the governing structure of IIMA. It places the Board of Governors and Director at the top, followed by Deans, Faculty, Chief Administrative Officer, Chief Financial Officer, and many academic and administrative units such as Admissions, Programmes, HR, Finance and Budgets, Stores and Purchase, Facilities, Library, Compliance, ICT, and research centers."
    },
    {
        "chunk_id": "IIMA-HR-SH-COMPLAINT-5",
        **DOCUMENT_METADATA,
        "content_type": "sensitive_policy",
        "source_object_type": "policy_clause",
        "policy_domain": "Sexual Harassment",
        "sensitivity": "sensitive-policy",
        "access_level": "public_internal",
        "retrieval_priority": "high",
        "page_start": 63, "page_end": 63,
        "chapter_number": "Chapter 5",
        "chapter_title": "General Conduct, Ethics & Disciplinary Action",
        "section_title": "The Process for Making a Complaint",
        "clause_number": "5",
        "citation_label": "IIMA HR Policy Manual 2023, Chapter 5 — General Conduct, Ethics & Disciplinary Action, Section 5 The Process for Making a Complaint, PDF p.63",
        "text": "An aggrieved person is required to submit a written complaint to the ICC within three months from the date of the incident and, in case of a series of incidents, within three months from the date of the last incident. Where the complaint cannot be made in writing, the Chairperson or any Member of CMGI shall render reasonable assistance. CMGI may extend the time limit not exceeding three months for reasons recorded in writing."
    },
    {
        "chunk_id": "IIMA-HR-SH-CONFIDENTIALITY-12",
        **DOCUMENT_METADATA,
        "content_type": "sensitive_policy",
        "source_object_type": "policy_clause",
        "policy_domain": "Sexual Harassment",
        "sensitivity": "sensitive-policy",
        "access_level": "public_internal",
        "retrieval_priority": "high",
        "page_start": 66, "page_end": 67,
        "chapter_number": "Chapter 5",
        "chapter_title": "General Conduct, Ethics & Disciplinary Action",
        "section_title": "Confidentiality",
        "clause_number": "12",
        "citation_label": "IIMA HR Policy Manual 2023, Chapter 5 — General Conduct, Ethics & Disciplinary Action, Section 12 Confidentiality, PDF pp.66-67",
        "text": "All concerns and reporting can be expressed without fear of retaliation. Complaints lodged with CMGI must remain confidential. The name and identity of the complainant, respondent, and witnesses shall not be revealed to the press, media, or other persons. Contents of complaint, identity, contact details, conciliation, inquiry proceedings, recommendations, and action taken shall not be published or communicated publicly and will be revealed strictly on a need-to-know basis."
    },
]

# Add document-level metadata to objects that do not already carry it (the leave
# clauses use LEAVE_BASE instead of **DOCUMENT_METADATA to keep the list readable).
for obj in objects:
    for key, value in DOCUMENT_METADATA.items():
        obj.setdefault(key, value)
    obj["created_at"] = datetime.now().isoformat()

for obj in objects:
    missing = [f for f in REQUIRED_FIELDS if obj.get(f) in (None, "")]
    if missing:
        raise ValueError(f"{obj['chunk_id']} is missing required fields: {missing}")

ids = [o["chunk_id"] for o in objects]
if len(ids) != len(set(ids)):
    raise ValueError("Duplicate chunk_id found.")

OUTPUT_FILE.write_text(json.dumps(objects, ensure_ascii=False, indent=2), encoding="utf-8")

print(f"[INFO] Created {len(objects)} knowledge objects.")
print(f"[INFO] Saved to: {OUTPUT_FILE}")
