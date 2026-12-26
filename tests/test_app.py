from streamlit.testing.v1 import AppTest

from core import docai, prism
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
