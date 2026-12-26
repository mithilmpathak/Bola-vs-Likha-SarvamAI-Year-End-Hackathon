"""Build samples/policy.pdf, a fictional policy. Run: python scripts/make_policy.py"""
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

PAGES = [
    ("Policy Schedule", [
        "Insurer: Namuna Life Insurance (fictional). Plan: Namuna Wealth Plus, a unit-linked life insurance plan.",
        "Policy number: SPECIMEN-0001. Policy term: 15 years. Premium payment term: 10 years.",
        "Annual premium: Rs 1,00,000, payable every year for the full premium payment term. Sum assured: Rs 10,00,000.",
        "This is a contract of life insurance. It is not a bank deposit and is not guaranteed by any bank.",
    ]),
    ("Part A: Investment and Returns", [
        "A1. Premiums, after charges, are invested in the unit-linked funds chosen by the policyholder.",
        "A2. The value of units may rise or fall with the capital markets. The investment risk is borne by the policyholder.",
        "A3. Returns under this policy are not guaranteed. Illustrated rates of 4% and 8% are examples only and are not the upper or lower limits of what may be paid.",
        "A4. A premium allocation charge of 5% applies in the first year and 3% in years two to five. A fund management charge of 1.35% a year is deducted from the fund value.",
    ]),
    ("Part B: Withdrawal and Surrender", [
        "B1. There is a lock-in period of five years from the policy start date. No withdrawal or surrender amount is payable during the lock-in period.",
        "B2. If the policy is surrendered in the lock-in period, the fund value less a discontinuance charge moves to the Discontinued Policy Fund and is paid only after the lock-in period ends.",
        "B3. After the lock-in period, partial withdrawals of at least Rs 10,000 are allowed twice in a policy year.",
        "B4. If premiums stop before the end of the premium payment term, the sum assured is reduced in proportion to the premiums paid.",
    ]),
    ("Part C: Death Benefit and Your Rights", [
        "C1. On death of the life assured during the policy term, the higher of the sum assured and the fund value is paid to the nominee.",
        "C2. If death is by suicide within 12 months of the policy start date, only the fund value is paid.",
        "C3. Free-look period: the policyholder may return this policy within 30 days of receiving it if they disagree with its terms. The premium is refunded after deduction of risk premium, medical examination costs and stamp duty.",
    ]),
]


def footer(canvas, doc):
    canvas.setFont("Helvetica", 8)
    canvas.drawCentredString(A4[0] / 2, 28, f"FICTIONAL SPECIMEN - NOT A REAL POLICY - Page {doc.page}")


def main():
    out = Path(__file__).resolve().parent.parent / "samples/policy.pdf"
    styles = getSampleStyleSheet()
    styles["BodyText"].fontSize, styles["BodyText"].leading = 11, 16
    story = []
    for i, (title, paragraphs) in enumerate(PAGES):
        if i:
            story.append(PageBreak())
        story.append(Paragraph(title, styles["Heading1"]))
        for p in paragraphs:
            story += [Spacer(1, 12), Paragraph(p, styles["BodyText"])]
    SimpleDocTemplate(str(out), pagesize=A4, title="Fictional specimen policy", invariant=1).build(
        story, onFirstPage=footer, onLaterPages=footer
    )
    print(out)


if __name__ == "__main__":
    main()
