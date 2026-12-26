import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Tests never call the API or read a developer's cache."""
    from core import docai, prism, stt

    def blocked():
        raise AssertionError("a test tried to call the Sarvam API")

    for module in (docai, prism, stt):
        monkeypatch.setattr(module, "client", blocked)
    monkeypatch.setenv("DEMO_MODE", "0")
    monkeypatch.setenv("CACHE_RESPONSES", "0")
