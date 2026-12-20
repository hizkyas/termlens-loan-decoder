import pytest

from app.services.finance_engine import (
    build_amortization_schedule,
    compute_effective_apr,
    compute_loan_metrics,
    compute_risk_score,
    monthly_payment,
    simulate_payoff,
)


def test_monthly_payment_matches_standard_pmt():
    # $100,000 at 6% for 30 years (360 months) => $599.55
    assert monthly_payment(100_000, 6.0, 360) == pytest.approx(599.55, abs=0.01)
    # $25,000 at 8% for 60 months => $506.91
    assert monthly_payment(25_000, 8.0, 60) == pytest.approx(506.91, abs=0.01)


def test_monthly_payment_zero_apr():
    assert monthly_payment(12_000, 0.0, 24) == 500.00
    assert monthly_payment(12_000, 0.0, 24, balloon=2_400) == 400.00


def test_effective_apr_no_fees_equals_nominal():
    eff = compute_effective_apr(20_000, 7.5, 48, upfront_fees=0.0)
    assert eff == pytest.approx(7.5, abs=0.02)


def test_effective_apr_increases_with_upfront_fees():
    eff = compute_effective_apr(28_500, 8.9, 60, upfront_fees=1_635.0)
    # Upfront fees of ~5.74% over 5yr push effective APR meaningfully above 11%
    assert eff > 11.0
    assert eff < 12.5


def test_effective_apr_with_annual_fee():
    no_fee = compute_effective_apr(10_000, 10.0, 36, annual_fee=0.0)
    with_fee = compute_effective_apr(10_000, 10.0, 36, annual_fee=95.0)
    assert with_fee > no_fee + 0.5


def test_amortization_schedule_pays_off_to_zero():
    sched = build_amortization_schedule(28_500, 7.25, 60)
    assert sched.months == 60
    assert sched.rows[-1]["remaining_balance"] == 0.0
    assert sched.total_interest > 5_000


def test_amortization_schedule_with_balloon():
    sched = build_amortization_schedule(28_500, 8.9, 60, balloon=3_200)
    assert sched.months == 60
    assert sched.rows[-1]["remaining_balance"] == 0.0
    # Regular payment with a balloon should be lower than without
    no_balloon = monthly_payment(28_500, 8.9, 60)
    with_balloon = monthly_payment(28_500, 8.9, 60, balloon=3_200)
    assert with_balloon < no_balloon


def test_simulate_payoff_extra_and_lump_sum():
    sim = simulate_payoff(
        principal=30_000,
        nominal_apr_pct=8.0,
        term_months=60,
        extra_monthly_payment=150,
        lump_sum_amount=2_000,
        lump_sum_month=6,
        prepayment_penalty_present=True,
        prepayment_penalty_pct=2.0,
        refinance_apr_pct=5.5,
        refinance_closing_cost=500,
    )
    assert sim["months_saved"] > 12
    assert sim["interest_saved"] > 1_500
    assert sim["prepayment_penalty_estimate"] > 0
    assert sim["refinance_monthly_payment"] < sim["baseline_monthly_payment"]
    assert sim["refinance_break_even_month"] is not None


def test_compute_loan_metrics_discrepancy():
    m = compute_loan_metrics(
        principal=20_000,
        nominal_apr_pct=6.0,
        term_months=48,
        origination_fee_amount=1_000,
        stated_apr_pct=6.0,
    )
    assert m["origination_fee_pct"] == 5.0
    assert m["effective_apr_pct"] > 8.0
    assert m["apr_discrepancy_pct"] > 2.0


def test_compute_risk_score_grades():
    assert compute_risk_score([]) == (0, "A")
    score, grade = compute_risk_score(
        [{"severity": "high"}, {"severity": "high"}, {"severity": "high"}, {"severity": "medium"}]
    )
    assert score == 76
    assert grade == "F"
