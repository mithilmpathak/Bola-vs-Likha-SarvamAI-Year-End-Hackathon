"""Command line: python -m core.pipeline --policy samples/policy.pdf --told samples/pitch.txt"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import docai, prism, stt


def likely(probabilities: dict[str, float]) -> list[prism.Claim]:
    return [c for c in prism.load_claims() if probabilities[c.id] >= prism.PROMISE_CUTOFF]


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--policy", required=True, nargs="+", type=Path, help="one PDF, or photos in page order")
    p.add_argument("--language", default="en-IN", help="language of the policy")
    told = p.add_mutually_exclusive_group(required=True)
    told.add_argument("--told", type=Path, help="text file with what the buyer was told")
    told.add_argument("--note", type=Path, help="spoken note, up to 30 seconds")
    told.add_argument("--recording", type=Path, help="full pitch recording")
    a = p.parse_args()

    def words() -> str:
        if a.told:
            return a.told.read_text(encoding="utf-8")
        if a.note:
            return stt.transcribe_note(a.note.name, a.note.read_bytes())
        return stt.transcribe_recording(a.recording.name, a.recording.read_bytes())

    pdf = docai.to_pdf([(f.name, f.read_bytes()) for f in a.policy])
    with ThreadPoolExecutor() as pool:  # the two slow jobs do not depend on each other
        policy_job = pool.submit(docai.parse_policy, pdf, a.language)
        text = pool.submit(words).result()
        policy = policy_job.result()

    if policy.missing_pages:
        print(f"WARNING: could not read pages {policy.missing_pages}")
    findings = prism.check(likely(prism.detect_promises(text)), policy)
    if not findings:
        print("No known promise was found in what the buyer was told.")
    for f in findings:
        print(f"\n[{f.verdict.value}] {f.claim.label}")
        for e in f.evidence:
            scores = ", ".join(f"{k} {v:.2f}" for k, v in e.stance.items())
            print(f"  p{e.block.page} {e.block.id} ({scores}): {e.block.text[:160]}")
            if e.in_context:
                print("     in context: " + ", ".join(f"{k} {v:.2f}" for k, v in e.in_context.items()))


if __name__ == "__main__":
    main()
