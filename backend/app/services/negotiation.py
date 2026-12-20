"""Data-backed lender negotiation counter-offer generator."""

from __future__ import annotations

from typing import Any

from app.ml.registry import predict_agreement_ml_insights
from app.services.finance_engine import compute_loan_metrics


def generate_counter_offer(agreement: Any, target_apr_pct: float | None = None) -> dict[str, Any]:
    t = agreement.terms
    if t is None:
        raise ValueError("Agreement terms are required to generate a counter-offer.")

    ml = predict_agreement_ml_insights(agreement)
    market_apr = ml["fair_apr_regression"]["predicted_apr_pct"]
    recommended_apr = round(
        target_apr_pct if target_apr_pct is not None else min(t.nominal_apr_pct, market_apr),
        2,
    )

    asks: list[str] = []
    fee_savings = 0.0

    if t.origination_fee_amount > t.principal_amount * 0.01:
        cap_fee = round(t.principal_amount * 0.01, 2)
        delta = round(t.origination_fee_amount - cap_fee, 2)
        fee_savings += delta
        asks.append(
            f"1. Reduce the origination fee from ${t.origination_fee_amount:,.2f} "
            f"({t.origination_fee_pct:.1f}%) to ${cap_fee:,.2f} (1.0% market norm) — saving ${delta:,.2f} upfront."
        )

    if t.other_upfront_fees > 250:
        delta = round(t.other_upfront_fees - 200.0, 2)
        fee_savings += delta
        asks.append(
            f"2. Waive or cap administrative/documentation fees (${t.other_upfront_fees:,.2f} -> $200.00)."
        )

    if t.prepayment_penalty_present:
        asks.append(
            f"{len(asks) + 1}. Remove the prepayment penalty clause ({t.prepayment_penalty_pct:.1f}%) "
            "so early principal curtailments or refinancing are penalty-free."
        )

    if t.balloon_payment_amount > 0:
        asks.append(
            f"{len(asks) + 1}. Re-amortize the ${t.balloon_payment_amount:,.2f} maturity balloon "
            "into equal monthly installments."
        )

    if recommended_apr < t.nominal_apr_pct:
        asks.append(
            f"{len(asks) + 1}. Match the market benchmark rate of {recommended_apr:.2f}% APR "
            f"(down from {t.nominal_apr_pct:.2f}%)."
        )

    if not asks:
        asks.append("1. Confirm zero prepayment penalty and waive any optional administrative fees.")

    counter_metrics = compute_loan_metrics(
        principal=t.principal_amount,
        nominal_apr_pct=recommended_apr,
        term_months=t.term_months,
        origination_fee_amount=min(t.origination_fee_amount, t.principal_amount * 0.01),
        other_upfront_fees=min(t.other_upfront_fees, 200.0),
        annual_fee=0.0,
        stated_apr_pct=recommended_apr,
        balloon_payment_amount=0.0,
    )
    projected_total_savings = round(
        max(0.0, t.total_cost_computed - counter_metrics["total_cost_computed"]),
        2,
    )

    subject = f"Request to Revise Loan Terms — {agreement.title} ({agreement.lender_name})"
    body = "\n".join(
        [
            f"Subject: {subject}",
            "",
            f"Dear {agreement.lender_name} Underwriting Team,",
            "",
            f"Thank you for providing the {agreement.title} offer (${t.principal_amount:,.2f} over {t.term_months} months). "
            f"After reviewing the Truth in Lending disclosures, the upfront fees push the true effective APR to "
            f"{t.effective_apr_pct:.2f}% (compared to {t.stated_apr_pct or t.nominal_apr_pct:.2f}% stated and a "
            f"{market_apr:.2f}% fair-market benchmark for comparable {agreement.loan_type} loans).",
            "",
            "I would like to proceed if we can align on the following revisions:",
            *asks,
            "",
            f"With these adjustments, the effective APR moves to {counter_metrics['effective_apr_pct']:.2f}% "
            f"(${counter_metrics['monthly_payment_computed']:,.2f}/mo), saving ${projected_total_savings:,.2f} "
            "over the life of the loan.",
            "",
            "Please let me know if you can issue a revised term sheet reflecting these updates.",
            "",
            "Best regards,",
            "[Your Name]",
        ]
    )

    return {
        "subject": subject,
        "letter": body,
        "recommended_apr_pct": recommended_apr,
        "counter_effective_apr_pct": counter_metrics["effective_apr_pct"],
        "projected_total_savings": projected_total_savings,
        "asks_count": len(asks),
    }
