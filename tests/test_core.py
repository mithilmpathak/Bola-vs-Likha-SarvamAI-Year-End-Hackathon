import io
import json
from datetime import date

import pytest
from PIL import Image

from core import cache, docai, letter, prism
from core.config import ROOT
from core.docai import Block, Policy
from core.highlight import highlight
from core.prism import Evidence, Verdict, decide

SAMPLE = (ROOT / "samples/policy.pdf").read_bytes()


def ev(supports=0.0, contradicts=0.0, silent=0.0):
    return Evidence(Block("b001", 1, "x", None), 1.0, dict(supports=supports, contradicts=contradicts, silent=silent))


@pytest.mark.parametrize("evidence, complete, expected", [
    ([ev(supports=0.9)], True, Verdict.BACKED),
    ([ev(contradicts=0.9)], True, Verdict.CONTRADICTED),
    ([ev(silent=0.9)], True, Verdict.NOT_FOUND),
    ([], True, Verdict.NOT_FOUND),
    ([ev(supports=0.6, silent=0.4)], True, Verdict.CHECK),
    ([ev(supports=0.9), ev(contradicts=0.9)], True, Verdict.CHECK),
    ([ev(supports=0.9), ev(contradicts=0.3, silent=0.7)], True, Verdict.CHECK),
    ([ev(supports=0.9)], False, Verdict.CHECK),
    ([], False, Verdict.CHECK),
    ([ev(contradicts=0.9)], False, Verdict.CONTRADICTED),
])
def test_decide(evidence, complete, expected):
    assert decide(evidence, complete) is expected


@pytest.mark.parametrize("alone, context, expected", [
    (dict(supports=0.9), dict(supports=0.9), Verdict.BACKED),
    (dict(supports=0.9), dict(contradicts=0.9), Verdict.CHECK),  # the next clause adds an exception
    (dict(supports=0.9), dict(supports=0.75, contradicts=0.25), Verdict.CHECK),
    (dict(supports=0.9), dict(silent=0.9), Verdict.CHECK),
    (dict(silent=0.9), dict(supports=0.9), Verdict.NOT_FOUND),  # only the neighbour supports it
    (dict(silent=0.9), dict(contradicts=0.9), Verdict.NOT_FOUND),
    (dict(contradicts=0.9), dict(supports=0.9), Verdict.CONTRADICTED),
])
def test_context_can_only_downgrade_backed(alone, context, expected):
    e = ev(**alone)
    e.in_context = ev(**context).stance
    assert decide([e]) is expected


def test_batches_keep_every_block_within_limits():
    blocks = [Block(f"b{i}", 1, "x" * 1000, None) for i in range(300)]
    out = prism.batches(blocks)
    assert [b for batch in out for b in batch] == blocks
    assert all(len(b) <= prism.MAX_OPTIONS and sum(len(x.text) for x in b) <= prism.MAX_CHARS for b in out)


def test_check_end_to_end_with_fake_prism(monkeypatch):
    blocks = [Block("b001", 1, "Intro", None), Block("b002", 2, "Lock-in of five years", None)]
    claims = [c for c in prism.load_claims() if c.id in {"withdraw_anytime", "tax_free"}]

    def fake(state, questions):
        if state == prism.JUDGE_STATE:
            alone, context = "withdraw_anytime__b002", "withdraw_anytime__b002__context"
            assert list(questions) == [alone, context]
            assert "before" not in questions[alone]["instructions"]
            assert questions[context]["instructions"]["before"] == "Intro"
            return {
                alone: {"probabilities": {"supports": 0.02, "contradicts": 0.95, "silent": 0.03}},
                context: {"probabilities": {"supports": 0.03, "contradicts": 0.94, "silent": 0.03}},
            }
        return {
            "withdraw_anytime": {"probabilities": {"b001": 0.01, "b002": 0.97, "none": 0.02}},
            "tax_free": {"probabilities": {"b001": 0.01, "b002": 0.01, "none": 0.98}},
        }

    monkeypatch.setattr(prism, "ask", fake)
    got = {f.claim.id: f for f in prism.check(claims, Policy(blocks, 2, []))}
    assert got["withdraw_anytime"].verdict is Verdict.CONTRADICTED
    assert got["withdraw_anytime"].evidence[0].block.page == 2
    assert got["withdraw_anytime"].evidence[0].in_context["contradicts"] == 0.94
    assert got["tax_free"].verdict is Verdict.NOT_FOUND


def test_headings_and_footers_are_never_proof(monkeypatch):
    blocks = [
        Block("b001", 1, "Intro", None, "paragraph"),
        Block("b002", 1, "Page 1", None, "footer"),
        Block("b003", 2, "Part B: Withdrawal", None, "section-title"),
        Block("b004", 2, "Lock-in of five years", None, "paragraph"),
        Block("b005", 2, "Page 2", None, "footer"),
        Block("b006", 3, "Charges apply", None, "some-new-tag"),
    ]
    claims = [c for c in prism.load_claims() if c.id == "withdraw_anytime"]

    def fake(state, questions):
        if state == prism.JUDGE_STATE:
            q = questions["withdraw_anytime__b004__context"]["instructions"]
            assert (q["before"], q["after"]) == ("Part B: Withdrawal", "Charges apply")
            return {k: {"probabilities": {"supports": 0.0, "contradicts": 0.95, "silent": 0.05}} for k in questions}
        assert "b003" in state  # headings still give context
        options = questions["withdraw_anytime"]["criteria"]
        assert set(options) == {"b001", "b004", "b006", "none"}
        return {"withdraw_anytime": {"probabilities": {"b001": 0.0, "b004": 0.9, "b006": 0.1, "none": 0.0}}}

    monkeypatch.setattr(prism, "ask", fake)
    [finding] = prism.check(claims, Policy(blocks, 3, []))
    assert [e.block.id for e in finding.evidence] == ["b004", "b006"]


def test_to_policy_keeps_layout_tags_and_needs_a_clause():
    def result(tag):
        return {"documents": [{"pages": [{"page_num": 1, "blocks": [{"text": "x", "layout_tag": tag}]}]}]}

    assert docai.to_policy(result("paragraph"), 1).blocks[0].kind == "paragraph"
    assert docai.to_policy(result(None), 1).blocks[0].is_clause
    with pytest.raises(RuntimeError, match="No clauses"):
        docai.to_policy(result("section-title"), 1)


def test_questions_match_the_sdk_types():
    from pydantic import TypeAdapter
    from sarvamai.types import SystemOneQuestion

    seen = []
    q = prism.stance_question("p", "c")
    seen.append(q)
    seen.append(prism.stance_question("p", "c", "before", "after"))
    seen.append({"type": "noul", "instructions": "x", "criteria": {"true": "a", "false": "b"}})
    for item in seen:
        TypeAdapter(SystemOneQuestion).validate_python(item)


def test_to_policy_orders_blocks_and_reports_unread_pages():
    result = {"documents": [{"pages": [
        {"page_num": 1, "blocks": [
            {"text": "second", "reading_order": 2, "bbox_norm": [0, 0.5, 1, 0.6]},
            {"text": "first", "reading_order": 1, "bbox_norm": [0, 0.1, 1, 0.2]},
        ]},
        {"page_num": 2, "blocks": []},
    ]}]}
    policy = docai.to_policy(result, 3)
    assert [b.text for b in policy.blocks] == ["first", "second"]
    assert policy.missing_pages == [2, 3]


def photo(colour="white"):
    buf = io.BytesIO()
    Image.new("RGB", (200, 300), colour).save(buf, "JPEG")
    return buf.getvalue()


def test_to_pdf():
    assert docai.to_pdf([("p.pdf", SAMPLE)]) == SAMPLE
    assert docai.page_count(docai.to_pdf([("a.jpg", photo()), ("b.jpg", photo())])) == 2
    with pytest.raises(ValueError, match="photos only"):
        docai.to_pdf([("p.pdf", SAMPLE), ("a.jpg", photo())])
    with pytest.raises(ValueError, match="11 pages"):
        docai.to_pdf([("a.jpg", photo())] * 11)


def test_highlight_marks_only_the_box():
    pdf = docai.to_pdf([("a.jpg", photo())])
    img = highlight(pdf, Block("b001", 1, "x", (0.2, 0.2, 0.8, 0.4)))
    w, h = img.size
    assert img.getpixel((w // 2, int(h * 0.3))) != img.getpixel((w // 2, int(h * 0.8)))
    assert min(img.getpixel((w // 2, int(h * 0.8)))) > 245


def test_cache_records_then_replays(monkeypatch, tmp_path):
    monkeypatch.setattr(cache, "ROOT", tmp_path)
    monkeypatch.setenv("CACHE_RESPONSES", "1")
    monkeypatch.setenv("CACHE_DIR", "samples/replay")
    assert cache.cached("k", ["a", b"b"], lambda: {"v": "हाँ"}) == {"v": "हाँ"}
    monkeypatch.setenv("CACHE_RESPONSES", "0")
    monkeypatch.setenv("DEMO_MODE", "1")
    assert cache.cached("k", ["a", b"b"], lambda: pytest.fail("called")) == {"v": "हाँ"}
    with pytest.raises(cache.ReplayMiss):
        cache.cached("k", ["other"], lambda: pytest.fail("called"))


def test_nothing_is_saved_by_default(monkeypatch, tmp_path):
    monkeypatch.setattr(cache, "ROOT", tmp_path)
    cache.cached("k", ["a"], lambda: 1)
    assert not list(tmp_path.iterdir())


def test_letter_and_countdown():
    got = date(2026, 12, 1)
    assert letter.days_left(got, date(2026, 12, 25)) == 6
    d = letter.Details("A Buyer", "Namuna Life", "S-1", got)
    text = letter.cancellation_letter(d, [("The returns are guaranteed.", 2)], date(2026, 12, 25))
    assert "31 December 2026" in text and "page 2" in text
    assert "differs" not in letter.cancellation_letter(d, [], date(2026, 12, 25))
    with pytest.raises(ValueError):
        letter.cancellation_letter(d, [], date(2027, 1, 1))


def test_eval_cases_are_valid():
    ids = {c.id for c in prism.load_claims()}
    for line in (ROOT / "eval/cases.jsonl").read_text(encoding="utf-8").splitlines():
        case = json.loads(line)
        assert case["claim"] in ids and case["expected"] in {"supports", "contradicts", "silent", "check"}
        assert case["clause"].isascii() or case["english"]  # the English meaning, for reviewers
