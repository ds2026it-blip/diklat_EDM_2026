from rag_engine import ask

questions = [
    "Berapa hari Casual Leave yang diberikan dalam satu tahun?",
    "Apakah Casual Leave bisa diakumulasi?",
    "Berapa hari Earned Leave untuk administrative staff?",
    "Berapa hari maternity leave?",
    "Berapa hari paternity leave?",
    "Apa konsekuensi jika extension of leave dilakukan tanpa proper sanction?"
]

for question in questions:
    print("\n" + "=" * 100)
    print("QUESTION:")
    print(question)

    answer, sources = ask(question)

    print("\nANSWER:")
    print(answer)

    print("\nSOURCES:")
    for source in sources:
        print(source)