"""Generate realistic multi-page sample loan PDFs for instant demos."""

from __future__ import annotations

import io
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer


SAMPLES: dict[str, dict] = {
    "auto_loan_trap": {
        "filename": "apex_auto_finance_offer.pdf",
        "title": "Apex Auto Finance — 60-Month Used Vehicle Loan",
        "lender_name": "Apex Auto Finance LLC",
        "loan_type": "auto",
        "pages": [
            [
                ("APEX AUTO FINANCE LLC — MOTOR VEHICLE RETAIL INSTALLMENT CONTRACT", "title"),
                ("SECTION 1. TRUTH IN LENDING DISCLOSURES", "h2"),
                (
                    "Lender: Apex Auto Finance LLC. Loan Type: Auto Loan (Used Vehicle Financing). "
                    "Borrower receives a Principal Loan Amount of $28,500.00 to be repaid over a "
                    "Term of 60 months. The Stated Interest Rate (Nominal Rate) is 8.90% per annum, "
                    "compounded monthly, with a Stated APR of 8.90%. Estimated Monthly Payment: $590.24.",
                    "body",
                ),
                ("SECTION 2. ITEMIZATION OF FEES AND UPFRONT CHARGES", "h2"),
                (
                    "An Origination Fee of $1,140.00 (4.0% of principal) will be deducted from the "
                    "disbursed loan proceeds at closing. In addition, a Documentation and Administrative "
                    "Processing Fee of $495.00 applies at signing. These upfront fees are non-refundable "
                    "even if the loan is paid off early or refinanced.",
                    "body",
                ),
                ("SECTION 3. LATE PAYMENTS AND DEFAULT", "h2"),
                (
                    "A Grace Period of 5 days applies after the due date. Any installment received after "
                    "the grace period will incur a Late Fee of $45.00 or 5.0% of the overdue payment, "
                    "whichever is greater. Returned payment fee: $35.00 per occurrence.",
                    "body",
                ),
            ],
            [
                ("SECTION 4. PREPAYMENT PENALTY AND EARLY PAYOFF", "h2"),
                (
                    "Prepayment Penalty: If Borrower pays off the loan in full or refinances within the "
                    "first 36 months, Borrower agrees to pay a Prepayment Penalty equal to 3.0% of the "
                    "remaining principal balance at the time of payoff. Partial extra payments exceeding "
                    "20% of the original balance in any 12-month period are also subject to this fee.",
                    "body",
                ),
                ("SECTION 5. BALLOON PAYMENT AT MATURITY", "h2"),
                (
                    "Notwithstanding the regular monthly schedule, this agreement includes a final "
                    "Balloon Payment of $3,200.00 due upon maturity in month 60 unless refinanced "
                    "under a separate agreement approved by Lender at prevailing market rates.",
                    "body",
                ),
                ("SECTION 6. CROSS-COLLATERALIZATION AND ARBITRATION", "h2"),
                (
                    "Cross-Collateralization: The financed vehicle secures not only this loan but also "
                    "all other present or future obligations owed by Borrower to Lender or its affiliates. "
                    "Mandatory Arbitration: Any dispute arising from this agreement shall be resolved "
                    "exclusively through binding arbitration, and Borrower waives the right to participate "
                    "in any class action lawsuit or jury trial.",
                    "body",
                ),
            ],
        ],
    },
    "arm_mortgage": {
        "filename": "harborview_5_1_arm_mortgage.pdf",
        "title": "Harborview Bank — 5/1 Adjustable-Rate Mortgage Offer",
        "lender_name": "Harborview Community Bank",
        "loan_type": "mortgage",
        "pages": [
            [
                ("HARBORVIEW COMMUNITY BANK — RESIDENTIAL MORTGAGE COMMITMENT", "title"),
                ("SECTION 1. LOAN SUMMARY & RATE STRUCTURE", "h2"),
                (
                    "Lender: Harborview Community Bank. Loan Type: Residential Mortgage (5/1 ARM). "
                    "Principal Amount: $360,000.00. Loan Term: 360 months (30 years). "
                    "Rate Type: Adjustable Rate (Introductory Variable). The Introductory Interest Rate "
                    "is 5.45% per annum for the first 60 months. Stated APR: 6.10%. "
                    "Initial Monthly Principal & Interest Payment: $2,032.78.",
                    "body",
                ),
                ("SECTION 2. RATE RESET AND ADJUSTMENT CAPS", "h2"),
                (
                    "After the initial 60-month introductory period, the interest rate may reset annually "
                    "based on the 1-Year SOFR index plus a margin of 2.75%. The rate may increase by up to "
                    "2.0% at the first reset and carries a lifetime maximum rate cap of 10.45%. "
                    "Borrowers should note that monthly payments can rise substantially upon rate reset.",
                    "body",
                ),
                ("SECTION 3. CLOSING AND ORIGINATION FEES", "h2"),
                (
                    "Borrower agrees to pay a Loan Origination Fee of $3,600.00 (1.0% of principal) "
                    "plus Underwriting and Appraisal Fees of $1,850.00 at closing. "
                    "Estimated escrow taxes and homeowners insurance are billed separately.",
                    "body",
                ),
            ],
            [
                ("SECTION 4. PREPAYMENT TERMS", "h2"),
                (
                    "There is no prepayment penalty for paying off this mortgage early or making "
                    "additional principal payments at any time during the loan term.",
                    "body",
                ),
                ("SECTION 5. LATE FEES AND GRACE PERIOD", "h2"),
                (
                    "Borrower receives a Grace Period of 15 days from each monthly due date. "
                    "Payments received after the grace period are subject to a Late Fee of 4.0% "
                    "of the overdue principal and interest installment.",
                    "body",
                ),
                ("SECTION 6. DISPUTE RESOLUTION", "h2"),
                (
                    "All disputes shall be governed by state and federal mortgage lending laws. "
                    "This agreement does not require mandatory binding arbitration, preserving "
                    "Borrower's right to court review.",
                    "body",
                ),
            ],
        ],
    },
    "fair_personal_loan": {
        "filename": "civic_credit_union_personal_loan.pdf",
        "title": "Civic Credit Union — Fixed Personal Consolidation Loan",
        "lender_name": "Civic Credit Union",
        "loan_type": "personal",
        "pages": [
            [
                ("CIVIC CREDIT UNION — FIXED RATE PERSONAL LOAN AGREEMENT", "title"),
                ("SECTION 1. KEY LOAN TERMS", "h2"),
                (
                    "Lender: Civic Credit Union. Loan Type: Personal Loan. "
                    "Principal Amount: $28,500.00. Loan Term: 60 months. "
                    "Interest Rate: 7.25% fixed per annum, compounded monthly. "
                    "Stated APR: 7.42%. Scheduled Monthly Payment: $567.71.",
                    "body",
                ),
                ("SECTION 2. FEE SCHEDULE", "h2"),
                (
                    "Origination Fee: $285.00 (1.0% of principal), deducted from disbursement. "
                    "There are no application fees, no documentation fees, and no annual fees "
                    "associated with this credit union loan.",
                    "body",
                ),
                ("SECTION 3. PREPAYMENT AND LATE FEES", "h2"),
                (
                    "Prepayment: Borrower may repay this loan in whole or in part at any time with "
                    "no prepayment penalty. Grace Period: 10 days after the scheduled due date. "
                    "Late Fee: $25.00 flat fee if payment is received after the grace period.",
                    "body",
                ),
            ],
        ],
    },
}


def build_sample_pdf(sample_id: str) -> tuple[bytes, dict]:
    if sample_id not in SAMPLES:
        raise ValueError(f"Unknown sample id: {sample_id}")

    meta = SAMPLES[sample_id]
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=LETTER,
        leftMargin=0.8 * inch,
        rightMargin=0.8 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
        title=meta["title"],
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "DocTitle", parent=styles["Heading1"], fontSize=14, spaceAfter=14, leading=18
    )
    h2_style = ParagraphStyle(
        "SectionH2", parent=styles["Heading2"], fontSize=11, spaceBefore=12, spaceAfter=6
    )
    body_style = ParagraphStyle(
        "Body", parent=styles["BodyText"], fontSize=10, leading=14.5, spaceAfter=8
    )

    story = []
    for p_idx, page_items in enumerate(meta["pages"]):
        if p_idx > 0:
            story.append(PageBreak())
        for text, kind in page_items:
            if kind == "title":
                story.append(Paragraph(text, title_style))
            elif kind == "h2":
                story.append(Paragraph(text, h2_style))
            else:
                story.append(Paragraph(text, body_style))
        story.append(Spacer(1, 0.1 * inch))

    doc.build(story)
    return buf.getvalue(), meta
