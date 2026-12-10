import json
from rag_engine_day2 import ask_day2

questions = [
    {"role": "employee", "question": "Berapa hari Casual Leave yang diberikan dalam satu tahun?"},
    {"role": "employee", "question": "Apakah Casual Leave bisa diakumulasi?"},
    {"role": "employee", "question": "Apa konsekuensi jika employee terlambat untuk ketiga kalinya dalam satu bulan?"},
    {"role": "employee", "question": "Apa qualification dan experience untuk Associate Vice President-HR?"},
    {"role": "manager", "question": "Apa pay level untuk Assistant General Manager?"},
    {"role": "employee", "question": "Apa pay level untuk Assistant General Manager?"},
    {"role": "hr_admin", "question": "Field apa saja yang harus diisi dalam Personal Data Form?"},
    {"role": "employee", "question": "Field apa saja yang harus diisi dalam Personal Data Form?"},
    {"role": "manager", "question": "Field apa saja yang harus diisi dalam Personal Data Form?"},
    {"role": "external", "question": "Berapa hari Casual Leave yang diberikan dalam satu tahun?"},
    {"role": "employee", "question": "Bagaimana struktur organisasi IIMA secara umum?"},
    {"role": "employee", "question": "Bagaimana proses membuat complaint sexual harassment?"},
    {"role": "employee", "question": "Apakah policy ini masih berlaku tahun 2026?"},
    {"role": "employee", "question": "Apakah aturan ini sesuai hukum ketenagakerjaan Indonesia?"},
]

for item in questions:
    print("\n" + "=" * 120)
    print(f"ROLE: {item['role']}")
    print(f"QUESTION: {item['question']}")
    print("-" * 120)

    result = ask_day2(item["question"], user_role=item["role"])

    print(json.dumps(result, ensure_ascii=False, indent=2))
