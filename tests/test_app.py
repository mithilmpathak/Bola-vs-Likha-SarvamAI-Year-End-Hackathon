import pytest
from streamlit.testing.v1 import AppTest

from core import docai, prism, stt
from core.config import ROOT
from core.docai import Block, Policy


def test_full_flow(monkeypatch):
    block = Block("b001", 3, "Lock-in of five years", (0.1, 0.2, 0.9, 0.3))
    claim = next(c for c in prism.load_claims() if c.id == "withdraw_anytime")
    evidence = prism.Evidence(block, 0.9, {"supports": 0.02, "contradicts": 0.95, "silent": 0.03})
    monkeypatch.setattr(docai, "parse_policy", lambda pdf, language: Policy([block], 4, []))
    monkeypatch.setattr(
        prism, "detect_promises", lambda told: {c.id: float(c == claim) for c in prism.load_claims()}
    )
    monkeypatch.setattr(
        prism, "check", lambda claims, policy: [prism.Finding(claims[0], prism.Verdict.CONTRADICTED, [evidence])]
    )

    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    assert not at.exception
    at.text_area[0].set_value("Paisa kabhi bhi nikaal sakte hain")
    at.checkbox[0].check().run()
    at.button[0].click().run()
    assert not at.exception and not at.error
    assert at.multiselect[0].value == [claim]
    at.button[1].click().run()
    assert not at.exception and not at.error
    assert any("Contradicted" in m.value for m in at.markdown)


@pytest.mark.parametrize("demo", ["0", "1"])
def test_sample_pitch(monkeypatch, demo):
    monkeypatch.setenv("DEMO_MODE", demo)
    heard = []
    policy = Policy([Block("b001", 1, "x", None)], 4, [])
    monkeypatch.setattr(docai, "parse_policy", lambda pdf, language: policy)
    monkeypatch.setattr(stt, "transcribe_recording", lambda name, audio: heard.append(audio) or "the pitch")
    monkeypatch.setattr(prism, "detect_promises", lambda told: {c.id: 1.0 for c in prism.load_claims()})

    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    if demo == "1":  # ready to go, and nothing that has no saved answer
        assert at.radio[0].options == ["Use the sample pitch"] and at.checkbox[0].disabled
    else:
        at.radio[0].set_value("Use the sample pitch").run()
        at.checkbox[0].check().run()
    assert not at.selectbox and not at.button[0].disabled
    at.button[0].click().run()
    assert not at.exception and not at.error
    assert heard == [(ROOT / "samples/pitch_full.wav").read_bytes()]
    assert at.multiselect[0].disabled == (demo == "1")


def test_demo_mode_with_the_committed_responses(monkeypatch):
    """Fails if a prompt, claim or sample changes without recording samples/replay again."""
    monkeypatch.setenv("DEMO_MODE", "1")
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    at.button[0].click().run()
    at.button[1].click().run()
    assert not at.exception and not at.error
    assert sum("Contradicted" in m.value for m in at.markdown) == 5


def test_committed_responses_hold_no_links():
    for f in (ROOT / "samples/replay").glob("*.json"):
        assert "http" not in f.read_text(encoding="utf-8")
