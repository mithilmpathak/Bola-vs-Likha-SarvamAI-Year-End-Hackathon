"""The three Prism passes, and the rule that turns them into a verdict."""
from dataclasses import dataclass, field
from enum import Enum
from functools import lru_cache

import yaml

from .cache import cached
from .config import ROOT, client
from .docai import PAGE_FURNITURE, Block, Policy

MODEL = "sarvam-prism"
CUTOFF = 0.70  # minimum probability for a firm verdict; tune with eval/run.py
CONFLICT = 0.20  # this much doubt from any clause blocks a "Backed"
PROMISE_CUTOFF = 0.50  # pre-ticks a promise; the buyer confirms the list
MIN_EVIDENCE = 0.05
MAX_OPTIONS = 254  # the API allows 255, and one is "none"
MAX_CHARS = 40_000  # keeps a question well below 32,768 tokens, including Indic text


class Verdict(str, Enum):
    BACKED = "Backed"
    CONTRADICTED = "Contradicted"
    NOT_FOUND = "Not found"
    CHECK = "Check this yourself"


@dataclass(frozen=True)
class Claim:
    id: str
    label: str
    promise: str


@dataclass
class Evidence:
    block: Block
    relevance: float
    stance: dict[str, float] = field(default_factory=dict)  # supports / contradicts / silent, clause on its own
    in_context: dict[str, float] = field(default_factory=dict)  # the same, read with its neighbours


@dataclass
class Finding:
    claim: Claim
    verdict: Verdict
    evidence: list[Evidence]


@lru_cache(maxsize=1)
def load_claims() -> tuple[Claim, ...]:
    raw = yaml.safe_load((ROOT / "data/claims.yaml").read_text(encoding="utf-8"))
    return tuple(Claim(**c) for c in raw)


def ask(state, questions: dict) -> dict:
    def call():
        r = client().decisions.create(model=MODEL, state=state, questions=questions)
        return r.model_dump(mode="json")["answers"]

    return cached("prism", [MODEL, state, questions], call)


# Pass 1
def detect_promises(told: str, claims=None) -> dict[str, float]:
    """Probability that each known promise was made."""
    questions = {
        c.id: {
            "type": "noul",
            "instructions": f"Was the buyer told this about the life insurance policy: {c.promise}",
            "criteria": {
                "true": "The text says this or clearly implies it, in any language.",
                "false": "The text does not say this, says the opposite, or only asks about it.",
            },
        }
        for c in claims or load_claims()
    }
    return {k: a["noul"] for k, a in ask(told, questions).items()}


# Pass 2
def batches(blocks: list[Block]) -> list[list[Block]]:
    out, size = [[]], 0
    for b in blocks:
        if out[-1] and (size + len(b.text) > MAX_CHARS or len(out[-1]) >= MAX_OPTIONS):
            out.append([])
            size = 0
        out[-1].append(b)
        size += len(b.text)
    return out


def find_evidence(claims: list[Claim], blocks: list[Block]) -> dict[str, list[Evidence]]:
    """The top two clauses per claim from each batch. Headings are context, never proof."""
    found: dict[str, list[Evidence]] = {c.id: [] for c in claims}
    for batch in batches(blocks):
        by_id = {b.id: b for b in batch if b.is_clause}
        if not by_id:
            continue
        options = {k: b.text[:80] for k, b in by_id.items()}
        options["none"] = "No block deals with this subject"
        questions = {
            c.id: {
                "type": "choice",
                "instructions": "Which policy block most directly confirms or denies this statement? "
                f"A block that denies it counts. Statement: {c.promise}",
                "criteria": options,
            }
            for c in claims
        }
        answers = ask({b.id: b.text for b in batch}, questions)
        for c in claims:
            probs = answers[c.id]["probabilities"]
            top = sorted((k for k in probs if k != "none"), key=probs.get, reverse=True)[:2]
            found[c.id] += [Evidence(by_id[k], probs[k]) for k in top if probs[k] >= MIN_EVIDENCE]
    return found


# Pass 3
def stance_question(promise: str, clause: str, before: str = "", after: str = "") -> dict:
    """Without before and after, the clause is judged on its own."""
    instructions = {
        "task": "Does the policy clause settle whether the promise is true?",
        "promise": promise,
        "clause": clause,
    }
    if before or after:
        instructions["task"] += (
            " Read it together with the text before and after it, which may add a condition or exception."
        )
        instructions |= {"before": before, "after": after}
    return {
        "type": "choice",
        "instructions": instructions,
        "criteria": {
            "supports": "The clause states that the promise is true, with no condition that undoes it",
            "contradicts": "The clause denies the promise, or limits it so that the promise is misleading",
            "silent": "The clause does not settle whether the promise is true, "
            "for example because it is only a heading or deals with something else",
        },
    }


def stance_questions(key: str, promise: str, clause: str, before: str = "", after: str = "") -> dict[str, dict]:
    """The clause on its own, and again with its neighbours if it has any."""
    questions = {key: stance_question(promise, clause)}
    if before or after:
        questions[f"{key}__context"] = stance_question(promise, clause, before, after)
    return questions


def record_stance(e: Evidence, key: str, answers: dict) -> None:
    e.stance = answers[key]["probabilities"]
    if f"{key}__context" in answers:
        e.in_context = answers[f"{key}__context"]["probabilities"]


JUDGE_STATE = "A life insurance buyer is checking what a seller promised against the written policy."


def judge(claims: list[Claim], found: dict[str, list[Evidence]], blocks: list[Block]) -> None:
    """Fill in the stance of every candidate block."""
    blocks = [b for b in blocks if b.kind not in PAGE_FURNITURE]  # so a clause's neighbour can be across a page break
    index = {b.id: i for i, b in enumerate(blocks)}
    questions = {}
    for c in claims:
        for e in found[c.id]:
            i = index[e.block.id]
            before = blocks[i - 1].text if i else ""
            after = blocks[i + 1].text if i + 1 < len(blocks) else ""
            questions |= stance_questions(f"{c.id}__{e.block.id}", c.promise, e.block.text, before, after)
    if not questions:
        return
    answers = ask(JUDGE_STATE, questions)
    for c in claims:
        for e in found[c.id]:
            record_stance(e, f"{c.id}__{e.block.id}", answers)


def decide(evidence: list[Evidence], complete: bool = True, cutoff: float = CUTOFF) -> Verdict:
    """A wrong "Backed" is the worst outcome, so any doubt becomes CHECK.

    Each clause's own words decide. Prism can answer from a neighbouring clause
    instead, so the reading in context may only turn a Backed into CHECK.
    """
    supports = max((e.stance["supports"] for e in evidence), default=0.0)
    contradicts = max((e.stance["contradicts"] for e in evidence), default=0.0)
    if contradicts >= cutoff and supports < cutoff:
        return Verdict.CONTRADICTED
    if not complete:  # an unread page could hold the clause that matters
        return Verdict.CHECK
    if supports >= cutoff and contradicts < CONFLICT:
        in_context = [(e, e.in_context or e.stance) for e in evidence]
        holds = any(e.stance["supports"] >= cutoff and c["supports"] >= cutoff for e, c in in_context)
        undone = any(c["contradicts"] >= CONFLICT for _, c in in_context)
        return Verdict.BACKED if holds and not undone else Verdict.CHECK
    if all(e.stance["silent"] >= cutoff for e in evidence):  # also true with no evidence
        return Verdict.NOT_FOUND
    return Verdict.CHECK


def check(claims: list[Claim], policy: Policy) -> list[Finding]:
    if not claims:
        return []
    found = find_evidence(claims, policy.blocks)
    judge(claims, found, policy.blocks)
    findings = []
    for c in claims:
        evidence = sorted(found[c.id], key=lambda e: 1 - e.stance["silent"], reverse=True)[:2]
        # Decide on every candidate, but show only the two that say the most.
        findings.append(Finding(c, decide(found[c.id], complete=not policy.missing_pages), evidence))
    return findings
