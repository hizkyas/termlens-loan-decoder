"""Deterministic risk flagging engine combining financial math + clause citations."""

from __future__ import annotations

from typing import Any


def _quote_info(source_quotes: dict[str, Any], *keys: str) -> tuple[str, int | None, bool]:
    for key in keys:
        item = source_quotes.get(key)
        if isinstance(item, dict) and item.get("quote"):
            return (
                str(item["quote"]),
                item.get("page_number"),
                bool(item.get("verified", False)),
            )
    return ("", None, False)


def evaluate_risk_flags(
    terms: dict[str, Any],
    metrics: dict[str, Any],
    source_quotes: dict[str, Any],
) -> list[dict[str, Any]]:
    """Produce explainable, cited risk flags derived strictly from extracted terms + math."""
    flags: list[dict[str, Any]] = []
    principal = float(terms.get("principal_amount") or 0.0)
    upfront = float(terms.get("origination_fee_amount") or 0.0) + float(
        terms.get("other_upfront_fees") or 0.0
    )
    eff_apr = float(metrics.get("effective_apr_pct") or 0.0)
    stated_apr = terms.get("stated_apr_pct")
    discrepancy = float(metrics.get("apr_discrepancy_pct") or 0.0)
    orig_pct = float(metrics.get("origination_fee_pct") or 0.0)

    # 1. Fee-adjusted APR gap
    if discrepancy >= 0.75:
        q, pg, ver = _quote_info(source_quotes, "stated_apr_pct", "origination_fee_amount", "nominal_apr_pct")
        flags.append(
            {
                "rule_code": "APR_DISCREPANCY_HIGH",
                "category": "rate_transparency",
                "severity": "high" if discrepancy >= 1.25 else "medium",
                "title": f"True effective APR is {eff_apr:.2f}% ({discrepancy:+.2f}% above stated)",
                "explanation": (
                    f"After factoring in ${upfront:,.2f} of upfront fees into the IRR cash-flow schedule, "
                    f"the true borrowing cost is {eff_apr:.2f}% APR — materially higher than the "
                    f"{(stated_apr if stated_apr is not None else terms.get('nominal_apr_pct', 0)):.2f}% headline rate."
                ),
                "estimated_cost_impact": round(upfront, 2),
                "page_number": pg,
                "exact_quote": q,
                "quote_verified": ver,
            }
        )

    # 2. High origination / upfront fees
    if orig_pct >= 2.5:
        q, pg, ver = _quote_info(source_quotes, "origination_fee_amount")
        flags.append(
            {
                "rule_code": "HIGH_ORIGINATION_FEE",
                "category": "fees",
                "severity": "high" if orig_pct >= 4.0 else "medium",
                "title": f"Steep origination fee ({orig_pct:.1f}% of principal)",
                "explanation": (
                    f"The lender deducts ${float(terms.get('origination_fee_amount') or 0):,.2f} upfront "
                    f"({orig_pct:.1f}%). Many competitive credit union and prime loans charge 0%–1%. "
                    f"Because it is non-refundable, refinancing early will not recover this fee."
                ),
                "estimated_cost_impact": round(float(terms.get("origination_fee_amount") or 0), 2),
                "page_number": pg,
                "exact_quote": q,
                "quote_verified": ver,
            }
        )
    if float(terms.get("other_upfront_fees") or 0.0) >= 400:
        q, pg, ver = _quote_info(source_quotes, "other_upfront_fees", "origination_fee_amount")
        other_amt = float(terms.get("other_upfront_fees") or 0.0)
        flags.append(
            {
                "rule_code": "ADDITIONAL_UPFRONT_FEES",
                "category": "fees",
                "severity": "low" if other_amt < 1000 else "medium",
                "title": f"Additional closing/processing fees (${other_amt:,.2f})",
                "explanation": (
                    "Extra documentation, underwriting, or appraisal charges increase your effective APR "
                    "and are typically non-refundable once the loan closes."
                ),
                "estimated_cost_impact": round(other_amt, 2),
                "page_number": pg,
                "exact_quote": q,
                "quote_verified": ver,
            }
        )

    # 3. Prepayment penalty
    if terms.get("prepayment_penalty_present"):
        pp_pct = float(terms.get("prepayment_penalty_pct") or 0.0)
        impact = round(principal * (pp_pct / 100.0) * 0.65, 2) if principal > 0 and pp_pct > 0 else None
        q, pg, ver = _quote_info(source_quotes, "prepayment_penalty")
        flags.append(
            {
                "rule_code": "PREPAYMENT_PENALTY",
                "category": "flexibility",
                "severity": "high",
                "title": f"Prepayment penalty restricts early payoff{f' ({pp_pct:.1f}%)' if pp_pct else ''}",
                "explanation": (
                    "Paying off this loan early or refinancing to a lower rate triggers an exit fee, "
                    "reducing your incentive to shop around if rates drop."
                ),
                "estimated_cost_impact": impact,
                "page_number": pg,
                "exact_quote": q,
                "quote_verified": ver,
            }
        )

    # 4. Balloon payment
    balloon = float(terms.get("balloon_payment_amount") or 0.0)
    if balloon > 0:
        q, pg, ver = _quote_info(source_quotes, "balloon_payment_amount")
        flags.append(
            {
                "rule_code": "BALLOON_PAYMENT",
                "category": "repayment_structure",
                "severity": "high",
                "title": f"Large balloon payment due at maturity (${balloon:,.2f})",
                "explanation": (
                    f"Even after making every scheduled monthly payment, you will still owe a lump sum "
                    f"of ${balloon:,.2f} in month {terms.get('term_months', '?')}. If you cannot pay cash, "
                    "you will be forced to refinance at unknown future interest rates."
                ),
                "estimated_cost_impact": round(balloon, 2),
                "page_number": pg,
                "exact_quote": q,
                "quote_verified": ver,
            }
        )

    # 5. Variable / ARM rate reset risk
    if terms.get("has_rate_reset_clause") or terms.get("rate_type") in ("variable", "intro_variable"):
        cap = terms.get("max_rate_cap_pct")
        q, pg, ver = _quote_info(source_quotes, "rate_reset", "intro_rate_pct")
        detail = (
            f"The interest rate can climb as high as {cap:.2f}% under the lifetime cap."
            if cap
            else "No explicit lifetime rate ceiling was detected in the agreement."
        )
        flags.append(
            {
                "rule_code": "VARIABLE_RATE_RESET",
                "category": "interest_risk",
                "severity": "high" if (cap is None or cap >= 9.0) else "medium",
                "title": "Adjustable/variable rate exposure after intro period",
                "explanation": (
                    f"Your monthly payment is not locked for the full loan term. {detail} "
                    "Stress-test your budget against a 2%–3% rate jump before signing."
                ),
                "estimated_cost_impact": None,
                "page_number": pg,
                "exact_quote": q,
                "quote_verified": ver,
            }
        )

    # 6. Late fee & short grace period
    grace = terms.get("grace_period_days")
    late_amt = float(terms.get("late_fee_amount") or 0.0)
    late_pct = float(terms.get("late_fee_pct") or 0.0)
    if (grace is not None and grace <= 5) or late_amt >= 40 or late_pct >= 5.0:
        q, pg, ver = _quote_info(source_quotes, "late_fee", "grace_period_days")
        flags.append(
            {
                "rule_code": "STRICT_LATE_FEE",
                "category": "fees",
                "severity": "medium",
                "title": "Strict late-fee policy or short grace period",
                "explanation": (
                    f"Grace period: {grace if grace is not None else 'not specified'} days. "
                    f"Late charge: ${late_amt:,.2f} / {late_pct:.1f}% of overdue payment."
                ),
                "estimated_cost_impact": round(late_amt, 2) if late_amt > 0 else None,
                "page_number": pg,
                "exact_quote": q,
                "quote_verified": ver,
            }
        )

    # 7. Mandatory arbitration
    if terms.get("has_arbitration_clause"):
        q, pg, ver = _quote_info(source_quotes, "arbitration")
        flags.append(
            {
                "rule_code": "MANDATORY_ARBITRATION",
                "category": "legal_rights",
                "severity": "medium",
                "title": "Mandatory binding arbitration / class-action waiver",
                "explanation": (
                    "Disputes must go through private arbitration instead of court, limiting your ability "
                    "to join class-action lawsuits or request a jury trial."
                ),
                "estimated_cost_impact": None,
                "page_number": pg,
                "exact_quote": q,
                "quote_verified": ver,
            }
        )

    # 8. Cross-collateralization
    if terms.get("has_cross_collateralization"):
        q, pg, ver = _quote_info(source_quotes, "cross_collateralization")
        flags.append(
            {
                "rule_code": "CROSS_COLLATERALIZATION",
                "category": "collateral",
                "severity": "high",
                "title": "Cross-collateralization clause ties multiple debts together",
                "explanation": (
                    "The collateral securing this loan also backs other present or future debts with the lender. "
                    "Defaulting on an unrelated credit card or loan could jeopardize this asset."
                ),
                "estimated_cost_impact": None,
                "page_number": pg,
                "exact_quote": q,
                "quote_verified": ver,
            }
        )

    return flags


def build_plain_english_summary(
    title: str,
    terms: dict[str, Any],
    metrics: dict[str, Any],
    flags: list[dict[str, Any]],
) -> str:
    high = sum(1 for f in flags if f["severity"] == "high")
    med = sum(1 for f in flags if f["severity"] == "medium")
    principal = float(terms.get("principal_amount") or 0)
    term = int(terms.get("term_months") or 0)
    eff_apr = float(metrics.get("effective_apr_pct") or 0)
    pmt = float(metrics.get("monthly_payment_computed") or 0)
    total_int = float(metrics.get("total_interest_computed") or 0)
    total_fees = float(metrics.get("total_fees_computed") or 0)

    tone = (
        "contains multiple costly or restrictive clauses that deserve careful negotiation before signing"
        if high >= 2
        else "has moderate fine-print trade-offs worth reviewing closely"
        if (high == 1 or med >= 2)
        else "appears relatively straightforward and borrower-friendly"
    )
    return (
        f"{title} ({principal:,.2f} over {term} months) computes to ${pmt:,.2f}/mo, "
        f"${total_int:,.2f} in total interest, and ${total_fees:,.2f} in fees for a true "
        f"effective APR of {eff_apr:.2f}%. With {high} high-severity and {med} medium-severity "
        f"flags, this agreement {tone}."
    )
