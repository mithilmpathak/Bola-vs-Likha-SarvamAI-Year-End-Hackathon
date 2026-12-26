"""Day 1: one real call to each Sarvam product, timed, all at once.

python scripts/spike.py --audio samples/pitch.wav     (note of up to 30 seconds)
"""
import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import docai, prism, stt  # noqa: E402


def timed(fn):
    start = time.perf_counter()
    try:
        return True, fn(), time.perf_counter() - start
    except Exception as e:
        return False, f"{type(e).__name__}: {e}", time.perf_counter() - start


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--audio", type=Path)
    a = p.parse_args()

    def read_policy():
        policy = docai.parse_policy((ROOT / "samples/policy.pdf").read_bytes())
        return f"{len(policy.blocks)} blocks, unread pages {policy.missing_pages}, first: {policy.blocks[0]}"

    jobs = {
        "Prism": lambda: prism.detect_promises((ROOT / "samples/pitch.txt").read_text(encoding="utf-8")),
        "Document AI": read_policy,
    }
    if a.audio:
        jobs["Saaras"] = lambda: stt.transcribe_note(a.audio.name, a.audio.read_bytes())
    else:
        print("SKIPPED Saaras: pass --audio")
    ok = True
    with ThreadPoolExecutor() as pool:
        running = {name: pool.submit(timed, fn) for name, fn in jobs.items()}
        for name, job in running.items():
            good, result, secs = job.result()
            ok &= good
            print(f"{'OK' if good else 'FAILED'} {name} in {secs:.1f}s (near 0 means cached)\n  {result}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
