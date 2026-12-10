"""Retrieval quality for Indonesian questions against the English manual (backlog #18, failure log #3).

For every labelled question (data/evaluation/retrieval_questions_id.csv) the expected knowledge object must rank
high among the 15 objects. Offline: it embeds the objects itself and never touches the Qdrant collection.
Role/permission filters are ignored on purpose (this measures ranking, not access).

    python app/17_eval_retrieval.py                              # baseline vs English reference vs LLM translation
    python app/17_eval_retrieval.py --models intfloat/multilingual-e5-small BAAI/bge-m3
"""
import argparse
import csv
import importlib.util
import json
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))

spec = importlib.util.spec_from_file_location("index_day2", ROOT / "app" / "09_index_day2_qdrant.py")
index_day2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(index_day2)           # only for build_embedding_text (same text as the index)

QUESTIONS = ROOT / "data" / "evaluation" / "retrieval_questions_id.csv"
OBJECTS = ROOT / "data" / "objects" / "iima_day2_knowledge_objects.json"
BASELINE_MODEL = "BAAI/bge-small-en-v1.5"
PREFIX = {  # (query prefix, passage prefix) as each model expects
    "intfloat/multilingual-e5-small": ("query: ", "passage: "),
    "intfloat/multilingual-e5-base": ("query: ", "passage: "),
}
from rag_engine_day2 import TRANSLATE_SYSTEM  # noqa: E402  (same prompt as the engine)


def load():
    qs = list(csv.DictReader(QUESTIONS.open(encoding="utf-8")))
    objs = json.loads(OBJECTS.read_text(encoding="utf-8"))
    return qs, objs


def translate(question: str) -> str:
    from llm_utils import generate_answer
    text, _ = generate_answer(TRANSLATE_SYSTEM, question)
    return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip().strip('"')


def evaluate(model_name, queries, objs, expected):
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(model_name)
    qp, pp = PREFIX.get(model_name, ("", ""))
    docs = model.encode([pp + index_day2.build_embedding_text(o) for o in objs], normalize_embeddings=True)
    qv = model.encode([qp + q for q in queries], normalize_embeddings=True)
    sims = qv @ docs.T
    ids = [o["chunk_id"] for o in objs]
    ranks, top = [], []
    for i, exp in enumerate(expected):
        order = np.argsort(-sims[i])
        ranks.append(1 + [ids[j] for j in order].index(exp))
        top.append(float(sims[i][order[0]]))
    return ranks, top


def summarize(name, ranks, top, kinds):
    n = len(ranks)
    def hit(k, sel=None):
        r = [x for x, kd in zip(ranks, kinds) if sel is None or kd == sel]
        return sum(x <= k for x in r) / len(r)
    mrr = sum(1 / r for r in ranks) / n
    return (f"| {name} | {hit(1):.0%} | {hit(3):.0%} | {hit(1,'direct'):.0%} / {hit(1,'paraphrase'):.0%} "
            f"| {mrr:.3f} | {np.mean(top):.2f} |")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="*", default=[], help="extra embedding models to try on the Indonesian questions")
    ap.add_argument("--no-translate", action="store_true")
    ap.add_argument("--show-misses", action="store_true")
    a = ap.parse_args()

    qs, objs = load()
    expected = [q["expected_chunk_id"] for q in qs]
    kinds = [q["kind"] for q in qs]
    table, misses = [], {}

    r, t = evaluate(BASELINE_MODEL, [q["question_en"] for q in qs], objs, expected)
    table.append(summarize("English question (upper bound), bge-small-en", r, t, kinds))
    r, t = evaluate(BASELINE_MODEL, [q["question_id"] for q in qs], objs, expected)
    table.append(summarize("**Baseline:** Indonesian question, bge-small-en (current engine)", r, t, kinds))
    misses["baseline"] = r
    if not a.no_translate:
        translated = [translate(q["question_id"]) for q in qs]
        r, t = evaluate(BASELINE_MODEL, translated, objs, expected)
        table.append(summarize("LLM translates the question to English, bge-small-en", r, t, kinds))
        misses["translate"] = r
        if a.show_misses:
            for q, tr, rk in zip(qs, translated, r):
                if rk > 1:
                    print(f"  translate miss rank {rk}: {q['id']} {q['question_id']!r} -> {tr!r}")
    for m in a.models:
        r, t = evaluate(m, [q["question_id"] for q in qs], objs, expected)
        table.append(summarize(f"Indonesian question, {m} (objects re-embedded with it)", r, t, kinds))
        misses[m] = r

    print(f"\n{len(qs)} questions, 15 objects (chance for hit@1 = 7%)\n")
    print("| Method | hit@1 | hit@3 | hit@1 direct / paraphrase | MRR | mean top score |\n|---|---:|---:|---:|---:|---:|")
    print("\n".join(table))
    if a.show_misses:
        for name, ranks in misses.items():
            bad = [(q["id"], rk) for q, rk in zip(qs, ranks) if rk > 1]
            print(f"\nNot rank 1 [{name}]: {bad}")


if __name__ == "__main__":
    main()
