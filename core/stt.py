"""Saaras speech to text."""
import json
import tempfile
from pathlib import Path

from .cache import cached
from .config import client

MODEL = "saaras:v4"
MODE = "transcribe"


def transcribe_note(name: str, audio: bytes) -> str:
    """Short spoken note. The REST endpoint accepts at most 30 seconds."""

    def call():
        r = client().speech_to_text.transcribe(
            file=(name, audio), model=MODEL, mode=MODE, language_code="unknown"
        )
        return {"transcript": r.transcript}

    return cached("stt-note", [MODEL, MODE, audio], call)["transcript"]


def transcribe_recording(name: str, audio: bytes) -> str:
    """Full pitch, through the batch API (up to 2 hours)."""

    def call():
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / f"pitch{Path(name).suffix.lower() or '.wav'}"
            src.write_bytes(audio)
            job = client().speech_to_text_job.create_job(
                model=MODEL, mode=MODE, language_code="unknown", with_diarization=True
            )
            job.upload_files([str(src)])
            job.start()
            job.wait_until_complete()
            results = job.get_file_results()
            if not results["successful"]:
                reason = results["failed"][0]["error_message"] if results["failed"] else "no output"
                raise RuntimeError(f"Transcription failed: {reason}")
            out = Path(tmp) / "out"
            job.download_outputs(str(out))
            # Speaker labels can be wrong, so they are dropped here and never affect a verdict.
            return {"transcript": json.loads(next(out.glob("*.json")).read_text(encoding="utf-8"))["transcript"]}

    return cached("stt-batch", [MODEL, MODE, audio], call)["transcript"]
