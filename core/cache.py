"""Record API responses while developing, and replay them in DEMO_MODE."""
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Callable

from .config import ROOT, flag


class ReplayMiss(RuntimeError):
    pass


def digest(*parts: Any) -> str:
    h = hashlib.sha256()
    for part in parts:
        data = part if isinstance(part, bytes) else json.dumps(part, sort_keys=True, ensure_ascii=False).encode()
        h.update(len(data).to_bytes(8, "big") + data)
    return h.hexdigest()[:24]


def cached(kind: str, key_parts: list, call: Callable[[], Any]) -> Any:
    """Return call()'s JSON-able result, using a saved copy when allowed."""
    demo, save = flag("DEMO_MODE"), flag("CACHE_RESPONSES")
    folder = ROOT / ("samples/replay" if demo else os.getenv("CACHE_DIR", ".cache"))
    path = Path(folder) / f"{kind}-{digest(*key_parts)}.json"
    if (demo or save) and path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    if demo:
        raise ReplayMiss("Demo mode only has saved answers for the sample files.")
    result = call()
    if save:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result
