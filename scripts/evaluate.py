"""Measure the assistant on my own question sets and print the REAL numbers (nothing is estimated or typed in).

    python scripts/evaluate.py --me your.email@example.com           # uses data/handbook.md, model off
    python scripts/evaluate.py --me you@example.com --llm            # also use the model from LLM_* variables
    python scripts/evaluate.py --me you@example.com --show-all       # print every answer, not only the misses

--me is only used to recompute the expected numbers with data/generate.py; it is not stored anywhere.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--me", required=True, help="the email data/handbook.md was generated for")
    ap.add_argument("--llm", action="store_true", help="use the LLM_* model as well (default: deterministic, no model)")
    ap.add_argument("--show-all", action="store_true")
    ap.add_argument("--markdown", action="store_true", help="print a Markdown table of every question and the result")
    args = ap.parse_args()
    if not args.llm:
        os.environ["HR_ASSISTANT_NO_LLM"] = "1"

    from assistant import answer
    from heldout_cases import HELDOUT
    from qa_cases import CASES, judge, load_generator, question_for

    v = load_generator().values(args.me)
    if args.markdown:
        print("| # | Question | Expected section | Must contain | Assistant's section | Result |\n|---|---|---|---|---|---|")
        for n, c in enumerate(CASES + HELDOUT, 1):
            got = answer(question_for(c, v))
            r = judge(c, v, got)
            ok = "right" if r["section_ok"] and r["fact_ok"] else "WRONG"
            wanted = c["section"] or "none (ask HR)"
            facts = ", ".join(c["facts"](v)) if c["section"] else "ask HR"
            print(f"| {n} | {question_for(c, v)} | {wanted} | {facts} | {got['section'] or 'none (ask HR)'} | {ok} |")
        return 0
    for name, cases in (("my questions (qa_cases.py)", CASES), ("held-out questions (heldout_cases.py)", HELDOUT)):
        covered = [c for c in cases if c["section"] is not None]
        uncovered = [c for c in cases if c["section"] is None]
        fact = section = refused_ok = false_refusal = 0
        misses = []
        for c in cases:
            got = answer(question_for(c, v))
            r = judge(c, v, got)
            if c["section"] is None:
                refused_ok += r["section_ok"] and r["fact_ok"]
            else:
                fact += r["fact_ok"]
                section += r["section_ok"]
                false_refusal += r["refused"]
            ok = r["section_ok"] and r["fact_ok"]
            if args.show_all or not ok:
                misses.append(f"  {'ok  ' if ok else 'MISS'} {c['question']}\n       -> {got['section']!r}: {got['answer'][:160]!r}"
                              f"{'' if ok else '  (wanted ' + str(c['section']) + ')'}")
        print(f"\n=== {name}: {len(cases)} questions ({len(covered)} covered, {len(uncovered)} not covered)")
        print(f"Right fact (covered)            : {fact} / {len(covered)}")
        print(f"Right section (covered)         : {section} / {len(covered)}")
        print(f"Not covered, said 'ask HR'      : {refused_ok} / {len(uncovered)}")
        print(f"Covered, said 'ask HR' by mistake: {false_refusal} / {len(covered)}")
        print("\n".join(misses))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
