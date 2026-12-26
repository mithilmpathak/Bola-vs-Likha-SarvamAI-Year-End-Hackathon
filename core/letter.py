"""Free-look countdown and cancellation letter. Fixed template, no model."""
from dataclasses import dataclass
from datetime import date, timedelta

FREE_LOOK_DAYS = 30


@dataclass(frozen=True)
class Details:
    name: str
    insurer: str
    policy_number: str
    received: date


def deadline(received: date) -> date:
    return received + timedelta(days=FREE_LOOK_DAYS)


def days_left(received: date, today: date) -> int:
    """Negative once the window has closed."""
    return (deadline(received) - today).days


def cancellation_letter(d: Details, contradicted: list[tuple[str, int]], today: date) -> str:
    """contradicted: (promise, page of the clause) for each Contradicted finding."""
    if days_left(d.received, today) < 0:
        raise ValueError("The free-look window has closed.")
    reasons = ""
    if contradicted:
        lines = "\n".join(f"- I understood that: {p} See page {n} of the policy." for p, n in contradicted)
        reasons = f"\nThe policy document differs from what I understood when I bought it:\n{lines}\n"
    return f"""Date: {today:%d %B %Y}

To: {d.insurer}

Subject: Free-look cancellation of policy {d.policy_number}

I received the document for policy {d.policy_number} on {d.received:%d %B %Y}. I do not agree with its terms and ask you to cancel it within the free-look period, which ends on {deadline(d.received):%d %B %Y}.
{reasons}
Please refund the premium after only the deductions the rules allow, send me a breakdown of those deductions, and confirm in writing that you have received this request.

{d.name}
"""
