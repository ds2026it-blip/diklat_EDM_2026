"""One command for every automatic check of Day-2 .. Day-4.

    python app/16_run_all_tests.py             # everything (needs Qdrant and the LLM endpoint), about 6-8 min
    python app/16_run_all_tests.py --no-llm    # only the checks that need no LLM (Day-3 MCP retrieval, no-LLM mode)
    python app/16_run_all_tests.py --only 14 15

Each test runs as its own process with the same interpreter (use .venv). Full output goes to
data/reports/test_runs/<timestamp>/NN_name.log; the exit code is 0 only if every selected test passed.
Note: 10b and 11 rewrite their reports under data/reports/day2/ (as when run by hand).
"""
import argparse
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"

# (id, name, script, extra args, needs LLM, no-LLM variant args or None)
TESTS = [
    ("10b", "day2_guardrails", "10b_test_guardrails.py", [], True, None),
    ("11", "day2_evaluation", "11_run_day2_evaluation.py", [], True, None),
    ("13", "day2b_api_smoke", "13_run_api_smoke_test.py", [], True, None),
    ("14", "day3_mcp", "14_run_mcp_test.py", [], True, ["--no-llm"]),
    ("15", "day4_agent_hitl", "15_run_day4_test.py", [], True, None),
]
NOISE = ("Warning", "HF_TOKEN", "HTTP Request", "Loading weights")


def summary_line(text: str) -> str:
    """The most informative closing line of a test's output."""
    keys = ("ALL CHECKS PASSED", "CHECK(S) FAILED", "FAILED:", "passed")  # not "Traceback": fastmcp logs expected errors
    lines = [l.strip() for l in text.splitlines() if l.strip() and not any(n in l for n in NOISE)]
    for l in reversed(lines):
        if any(k in l for k in keys):
            return l[:90]
    return lines[-1][:90] if lines else "(no output)"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-llm", action="store_true", help="skip tests that need the LLM; run 14 with --no-llm")
    ap.add_argument("--only", nargs="+", metavar="ID", help="run only these ids, e.g. 14 15")
    args = ap.parse_args()

    selected = [t for t in TESTS if not args.only or t[0] in args.only]
    if not selected:
        print(f"No test matches {args.only}. Ids: {[t[0] for t in TESTS]}")
        return 2

    run_dir = ROOT / "data" / "reports" / "test_runs" / datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    rows, any_fail = [], False
    print(f"Interpreter: {sys.executable}\nLogs: {run_dir}\n")

    for tid, name, script, extra, needs_llm, no_llm_args in selected:
        cmd_args = list(extra)
        if args.no_llm:
            if needs_llm and no_llm_args is None:
                rows.append((tid, name, "SKIP", 0.0, "needs the LLM"))
                print(f"[SKIP] {tid} {name} (needs the LLM)")
                continue
            cmd_args += no_llm_args or []
        started = time.time()
        proc = subprocess.run([sys.executable, str(APP / script), *cmd_args], cwd=ROOT,
                              capture_output=True, text=True)
        elapsed = time.time() - started
        out = (proc.stdout or "") + (proc.stderr or "")
        (run_dir / f"{tid}_{name}.log").write_text(out, encoding="utf-8")
        ok = proc.returncode == 0
        any_fail |= not ok
        rows.append((tid, name, "PASS" if ok else "FAIL", elapsed, summary_line(out)))
        print(f"[{'PASS' if ok else 'FAIL'}] {tid} {name} ({elapsed:.0f}s): {rows[-1][4]}")

    print("\n| id | test | result | time | summary |\n|---|---|---|---:|---|")
    for tid, name, res, el, summ in rows:
        print(f"| {tid} | {name} | {res} | {el:.0f}s | {summ} |")
    ran = [r for r in rows if r[2] != "SKIP"]
    print(f"\n{sum(r[2] == 'PASS' for r in ran)} of {len(ran)} test scripts passed"
          + (f", {len(rows) - len(ran)} skipped" if len(rows) != len(ran) else "") + ".")
    return 1 if any_fail else 0


if __name__ == "__main__":
    sys.exit(main())
