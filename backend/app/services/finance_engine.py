"""Deterministic financial math engine for TermLens.

All monetary calculations live here — never in the LLM.
Uses Decimal where appropriate and a hybrid Newton-Raphson + bisection IRR solver
for fee-adjusted Effective APR (Reg-Z style internal rate of return).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Sequence


TWO_PLACES = Decimal("0.01")


def _money(val: float | Decimal) -> float:
    return float(Decimal(str(val)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP))


def monthly_payment(principal: float, annual_rate_pct: float, term_months: int, balloon: float = 0.0) -> float:
    """Exact amortizing monthly payment with optional balloon payment at maturity."""
    if principal <= 0 or term_months <= 0:
        return 0.0
    if annual_rate_pct <= 0:
        return _money(max(principal - balloon, 0.0) / term_months)

    r = (annual_rate_pct / 100.0) / 12.0
    growth = (1.0 + r) ** term_months
    pv_balloon = balloon / growth if balloon > 0 else 0.0
    effective_principal = max(principal - pv_balloon, 0.0)
    pmt = effective_principal * (r * growth) / (growth - 1.0)
    return _money(pmt)


def compute_effective_apr(
    principal: float,
    nominal_apr_pct: float,
    term_months: int,
    upfront_fees: float = 0.0,
    annual_fee: float = 0.0,
    balloon: float = 0.0,
) -> float:
    """Compute true effective APR (nominal annual compounding monthly) via IRR.

    Borrower receives (principal - upfront_fees) at t=0 and pays the scheduled
    monthly payment each month (plus annual_fee/12 equivalent on month 12, 24, ...
    and balloon at t=term_months). Solves NPV(r) = 0 for monthly rate r, returning
    12 * r * 100 (standard US Regulation Z APR convention).
    """
    if principal <= 0 or term_months <= 0:
        return 0.0
    net_proceeds = principal - max(upfront_fees, 0.0)
    if net_proceeds <= 0:
        return 999.99

    pmt = monthly_payment(principal, nominal_apr_pct, term_months, balloon=balloon)
    cashflows: list[float] = [net_proceeds]
    for m in range(1, term_months + 1):
        cf = -pmt
        if annual_fee > 0 and m % 12 == 0:
            cf -= annual_fee
        if balloon > 0 and m == term_months:
            cf -= balloon
        cashflows.append(cf)

    total_paid = -sum(cashflows[1:])
    if total_paid <= net_proceeds:
        return 0.0

    def npv(monthly_rate: float) -> float:
        total = 0.0
        discount = 1.0
        factor = 1.0 + monthly_rate
        for t, cf in enumerate(cashflows):
            if t == 0:
                total += cf
            else:
                discount *= factor
                total += cf / discount
        return total

    # Cashflow sign: +net_proceeds at t=0, -payments for t>=1.
    # As monthly_rate increases, discounted outflows shrink so NPV increases from <0 to >0.
    lo = 0.0
    hi = 0.05  # 60% APR starting ceiling
    while npv(hi) < 0 and hi < 2.0:
        hi *= 2.0

    for _ in range(100):
        mid = (lo + hi) / 2.0
        val = npv(mid)
        if abs(val) < 1e-8 or (hi - lo) < 1e-11:
            return round(mid * 12.0 * 100.0, 2)
        if val < 0:
            lo = mid
        else:
            hi = mid

    return round(((lo + hi) / 2.0) * 12.0 * 100.0, 2)


@dataclass
class ScheduleResult:
    rows: list[dict]
    months: int
    total_interest: float
    total_paid: float


def build_amortization_schedule(
    principal: float,
    nominal_apr_pct: float,
    term_months: int,
    extra_monthly: float = 0.0,
    lump_sum_amount: float = 0.0,
    lump_sum_month: int = 1,
    balloon: float = 0.0,
) -> ScheduleResult:
    """Generate month-by-month amortization schedule supporting extra payments & lump sum."""
    if principal <= 0 or term_months <= 0:
        return ScheduleResult(rows=[], months=0, total_interest=0.0, total_paid=0.0)

    r = (nominal_apr_pct / 100.0) / 12.0 if nominal_apr_pct > 0 else 0.0
    base_pmt = monthly_payment(principal, nominal_apr_pct, term_months, balloon=balloon)
    balance = float(principal)
    cumulative_interest = 0.0
    total_paid = 0.0
    rows: list[dict] = []

    for month in range(1, term_months + 1):
        if balance <= 0.005:
            break
        interest = balance * r
        scheduled_principal = max(base_pmt - interest, 0.0)

        extra = max(extra_monthly, 0.0)
        if lump_sum_amount > 0 and month == lump_sum_month:
            extra += lump_sum_amount

        # On final scheduled month, settle exact remaining balance (handles penny rounding & balloons)
        if month == term_months:
            principal_paid = balance
            extra_applied = 0.0 if balloon > 0 else max(balance - scheduled_principal, 0.0)
        else:
            total_principal_reduction = scheduled_principal + extra
            if total_principal_reduction >= balance:
                principal_paid = balance
                extra_applied = max(balance - scheduled_principal, 0.0)
            else:
                principal_paid = scheduled_principal + extra
                extra_applied = extra

        payment = interest + principal_paid
        balance = max(balance - principal_paid, 0.0)
        cumulative_interest += interest
        total_paid += payment

        rows.append(
            {
                "month": month,
                "payment": _money(payment),
                "principal_paid": _money(principal_paid),
                "interest_paid": _money(interest),
                "extra_paid": _money(extra_applied),
                "remaining_balance": _money(balance),
                "cumulative_interest": _money(cumulative_interest),
            }
        )

    return ScheduleResult(
        rows=rows,
        months=len(rows),
        total_interest=_money(cumulative_interest),
        total_paid=_money(total_paid),
    )


def compute_loan_metrics(
    principal: float,
    nominal_apr_pct: float,
    term_months: int,
    origination_fee_amount: float = 0.0,
    other_upfront_fees: float = 0.0,
    annual_fee: float = 0.0,
    stated_apr_pct: float | None = None,
    balloon_payment_amount: float = 0.0,
) -> dict:
    """Compute canonical deterministic loan summary metrics."""
    upfront_fees = max(origination_fee_amount, 0.0) + max(other_upfront_fees, 0.0)
    years = term_months / 12.0 if term_months > 0 else 0.0
    total_annual_fees = max(annual_fee, 0.0) * years
    total_fees = _money(upfront_fees + total_annual_fees)

    pmt = monthly_payment(principal, nominal_apr_pct, term_months, balloon=balloon_payment_amount)
    schedule = build_amortization_schedule(
        principal, nominal_apr_pct, term_months, balloon=balloon_payment_amount
    )
    effective_apr = compute_effective_apr(
        principal=principal,
        nominal_apr_pct=nominal_apr_pct,
        term_months=term_months,
        upfront_fees=upfront_fees,
        annual_fee=annual_fee,
        balloon=balloon_payment_amount,
    )
    reference_apr = stated_apr_pct if stated_apr_pct is not None else nominal_apr_pct
    apr_discrepancy = round(effective_apr - reference_apr, 2)
    total_cost = _money(schedule.total_paid + total_fees)
    origination_pct = round((origination_fee_amount / principal) * 100.0, 2) if principal > 0 else 0.0

    return {
        "monthly_payment_computed": pmt,
        "total_interest_computed": schedule.total_interest,
        "total_fees_computed": total_fees,
        "total_cost_computed": total_cost,
        "effective_apr_pct": effective_apr,
        "apr_discrepancy_pct": apr_discrepancy,
        "origination_fee_pct": origination_pct,
    }


def simulate_payoff(
    principal: float,
    nominal_apr_pct: float,
    term_months: int,
    extra_monthly_payment: float = 0.0,
    lump_sum_amount: float = 0.0,
    lump_sum_month: int = 1,
    prepayment_penalty_present: bool = False,
    prepayment_penalty_pct: float = 0.0,
    refinance_apr_pct: float | None = None,
    refinance_closing_cost: float = 0.0,
    balloon_payment_amount: float = 0.0,
    upfront_fees: float = 0.0,
) -> dict:
    """Compare baseline vs accelerated payoff (and optional refinance)."""
    baseline = build_amortization_schedule(
        principal, nominal_apr_pct, term_months, balloon=balloon_payment_amount
    )
    accelerated = build_amortization_schedule(
        principal,
        nominal_apr_pct,
        term_months,
        extra_monthly=extra_monthly_payment,
        lump_sum_amount=lump_sum_amount,
        lump_sum_month=lump_sum_month,
        balloon=balloon_payment_amount,
    )

    months_saved = max(baseline.months - accelerated.months, 0)
    interest_saved = _money(max(baseline.total_interest - accelerated.total_interest, 0.0))

    penalty_estimate = 0.0
    if prepayment_penalty_present and months_saved > 0:
        pct = prepayment_penalty_pct if prepayment_penalty_pct > 0 else 2.0
        # Estimate penalty against principal paid early or average remaining balance
        approx_early_balance = max(principal * 0.6, lump_sum_amount)
        penalty_estimate = _money(approx_early_balance * (pct / 100.0))

    net_savings = _money(interest_saved - penalty_estimate)

    refi_monthly = None
    refi_interest_saved = None
    refi_break_even = None
    base_pmt = monthly_payment(principal, nominal_apr_pct, term_months, balloon=balloon_payment_amount)

    if refinance_apr_pct is not None and term_months > 0:
        refi_sched = build_amortization_schedule(principal, refinance_apr_pct, term_months)
        refi_monthly = monthly_payment(principal, refinance_apr_pct, term_months)
        refi_interest_saved = _money(baseline.total_interest - refi_sched.total_interest - refinance_closing_cost)
        monthly_diff = base_pmt - refi_monthly
        if monthly_diff > 0 and refinance_closing_cost > 0:
            refi_break_even = int((refinance_closing_cost + monthly_diff - 1e-9) // monthly_diff)
        elif monthly_diff > 0:
            refi_break_even = 1

    return {
        "baseline_months": baseline.months,
        "baseline_monthly_payment": base_pmt,
        "baseline_total_interest": baseline.total_interest,
        "baseline_total_cost": _money(baseline.total_paid + upfront_fees),
        "accelerated_months": accelerated.months,
        "accelerated_total_interest": accelerated.total_interest,
        "accelerated_total_cost": _money(accelerated.total_paid + upfront_fees),
        "months_saved": months_saved,
        "interest_saved": interest_saved,
        "prepayment_penalty_estimate": penalty_estimate,
        "net_savings_after_penalty": net_savings,
        "refinance_monthly_payment": refi_monthly,
        "refinance_interest_saved": refi_interest_saved,
        "refinance_break_even_month": refi_break_even,
        "baseline_schedule": baseline.rows,
        "accelerated_schedule": accelerated.rows,
    }


def compute_risk_score(flags: Sequence[dict]) -> tuple[int, str]:
    """Deterministic 0–100 risk score (0 safest, 100 riskiest) and letter grade."""
    weights = {"high": 22, "medium": 10, "low": 4}
    raw = sum(weights.get(str(f.get("severity", "low")).lower(), 4) for f in flags)
    score = min(100, max(0, raw))
    if score <= 12:
        grade = "A"
    elif score <= 28:
        grade = "B"
    elif score <= 48:
        grade = "C"
    elif score <= 70:
        grade = "D"
    else:
        grade = "F"
    return score, grade
