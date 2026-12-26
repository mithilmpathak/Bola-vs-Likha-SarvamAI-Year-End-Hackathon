"""Generate the staged, AI-voiced sales pitches with Bulbul. Uses API credits.

python scripts/make_pitch.py            (skips clips that already exist)
python scripts/make_pitch.py --force    (makes them again; re-record samples/replay after)
"""
import argparse
import base64
import io
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.config import client  # noqa: E402

MODEL = "bulbul:v4-flash"
NOTE_LIMIT = 30  # seconds; the limit of stt.transcribe_note

# Hindi is in Devanagari because Bulbul reads native script best.
# FULL says the same as samples/pitch.txt; NOTE is a shorter version.
NOTE = (
    "सर, यह plan बिल्कुल FD जैसा है। Returns fully guaranteed हैं, market का कोई risk नहीं है। "
    "और पैसा जब चाहिए तब निकाल सकते हैं, कोई lock-in नहीं है।"
)
FULL = (
    "सर, यह plan बिल्कुल FD जैसा है, लेकिन return उससे ज़्यादा मिलेगा। "
    "Returns fully guaranteed हैं, market का कोई risk नहीं है। "
    "और पैसा जब चाहिए तब निकाल सकते हैं, कोई lock-in नहीं है। "
    "कभी भी बंद करो, पूरा पैसा वापस मिल जाएगा। "
    "आपको बस आज form sign करना है, बाकी सब हम देख लेंगे।"
)
# file name -> (text, longest allowed length in seconds)
CLIPS = {"pitch.wav": (NOTE, NOTE_LIMIT), "pitch_full.wav": (FULL, None)}


def seconds(wav: bytes) -> float:
    with wave.open(io.BytesIO(wav)) as w:
        # Count the real audio; a streamed WAV header can state the wrong length.
        data = w.readframes(w.getnframes())
        return len(data) / (w.getframerate() * w.getsampwidth() * w.getnchannels())


def speak(text: str, speaker: str, pace: float) -> bytes:
    r = client().text_to_speech.convert(
        text=text, language_code="hi-IN", model=MODEL, speaker=speaker, pace=pace, output_audio_codec="wav"
    )
    return base64.b64decode(r.audios[0])


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--speaker", default="tarun_hi_sales", help=f"any {MODEL} voice")
    p.add_argument("--pace", type=float, default=1.0, help="0.5 to 2.0")
    p.add_argument("--force", action="store_true", help="replace clips that already exist")
    a = p.parse_args()

    ok = True
    for name, (text, limit) in CLIPS.items():
        path = ROOT / "samples" / name
        if path.exists() and not a.force:
            print(f"SKIPPED {name}: already exists (use --force to replace it)")
            continue
        audio = speak(text, a.speaker, a.pace)
        length = seconds(audio)
        if limit and length >= limit:
            print(f"FAILED {name}: {length:.1f}s, but the limit is {limit}s. Try --pace 1.2. Not saved.")
            ok = False
            continue
        path.write_bytes(audio)
        print(f"OK {name}: {length:.1f}s")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
