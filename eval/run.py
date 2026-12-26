"""Measure pass 3 on labelled claim-clause pairs: python eval/run.py"""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import prism  # noqa: E402

EXPECTED = {"supports": "BACKED", "contradicts": "CONTRADICTED", "silent": "NOT_FOUND", "check": "CHECK"}


def main():
    claims = {c.id: c for c in prism.load_claims()}
    lines = (ROOT / "eval/cases.jsonl").read_text(encoding="utf-8").splitlines()
    cases = [json.loads(line) for line in lines if line.strip()]
    questions = {}
    for i, c in enumerate(cases):
        questions |= prism.stance_questions(
            f"q{i}", claims[c["claim"]].promise, c["clause"], c.get("before", ""), c.get("after", "")
        )
    answers = prism.ask(prism.JUDGE_STATE, questions)
    by_language = Counter()
    print(f"{len(cases)} cases\ncutoff  correct  wrong  check-yourself  wrong Backed")
    for cutoff in (0.5, 0.6, 0.7, 0.8, 0.9):
        correct = wrong = unsure = false_backed = 0
        for i, c in enumerate(cases):
            e = prism.Evidence(block=None, relevance=1.0)
            prism.record_stance(e, f"q{i}", answers)
            got = prism.decide([e], cutoff=cutoff)
            right = got.name == EXPECTED[c["expected"]]
            correct += right
            unsure += not right and got is prism.Verdict.CHECK
            wrong += not right and got is not prism.Verdict.CHECK
            false_backed += not right and got is prism.Verdict.BACKED
            if cutoff == prism.CUTOFF:
                by_language[c.get("lang", "en"), right] += 1
            if cutoff == prism.CUTOFF and not right:
                print(f"  miss: {c['claim']} | {c.get('english', c['clause'])[:70]} | want {c['expected']}, got {got.value}")
        print(f"{cutoff:<8}{correct:<9}{wrong:<7}{unsure:<16}{false_backed}")
    for lang in sorted({lang for lang, _ in by_language}):
        good = by_language[lang, True]
        print(f"{lang}: {good} of {good + by_language[lang, False]} correct at {prism.CUTOFF}")


if __name__ == "__main__":
    main()
