"""Deterministic synthetic market loan benchmark generator for ML training.

Generates realistic multi-product loan offers (auto, mortgage, personal, business,
credit_card, student) with correlated APR, origination fees, upfront fees, grace
periods, late fees, and risk archetypes for:
- Isolation Forest anomaly detection
- K-Means peer clustering + PCA 2D projection
- Fair Market APR Regression (Gradient Boosting / Ridge)
- PSI data drift baseline distribution

Clearly documented as synthetic benchmark data inside the Model Card & README.
"""

from __future__ import annotations

import numpy as np

LOAN_TYPES = ["auto", "mortgage", "personal", "business", "credit_card", "student"]
LOAN_TYPE_TO_IDX = {lt: i for i, lt in enumerate(LOAN_TYPES)}

FEATURE_NAMES = [
    "principal_log",
    "term_months",
    "origination_fee_pct",
    "other_upfront_fee_pct",
    "late_fee_pct",
    "grace_period_days",
    "prepayment_penalty",
    "is_variable_rate",
    "has_balloon",
    "loan_type_auto",
    "loan_type_mortgage",
    "loan_type_personal",
    "loan_type_business",
    "loan_type_credit_card",
    "loan_type_student",
]

# Base market parameters per loan type: (mean_principal, std_log, typical_terms, base_apr, apr_std, base_orig_pct)
_TYPE_SPECS = {
    "auto": (26_000, 0.35, [36, 48, 60, 72], 6.9, 1.8, 0.9),
    "mortgage": (340_000, 0.38, [180, 240, 360], 6.1, 0.85, 0.9),
    "personal": (18_000, 0.50, [24, 36, 48, 60], 9.4, 2.5, 1.5),
    "business": (95_000, 0.55, [24, 36, 60, 84], 10.2, 2.4, 2.0),
    "credit_card": (8_000, 0.45, [12, 24, 36], 19.5, 3.2, 0.2),
    "student": (32_000, 0.45, [60, 120, 180], 6.3, 1.3, 0.8),
}


def build_feature_vector(
    principal_amount: float,
    term_months: int,
    origination_fee_pct: float,
    other_upfront_fees: float,
    late_fee_pct: float,
    late_fee_amount: float,
    grace_period_days: int | None,
    prepayment_penalty_present: bool,
    rate_type: str,
    balloon_payment_amount: float,
    loan_type: str,
) -> np.ndarray:
    principal = max(float(principal_amount), 100.0)
    other_fee_pct = (max(float(other_upfront_fees), 0.0) / principal) * 100.0
    eff_late_pct = float(late_fee_pct) if late_fee_pct > 0 else min(10.0, (max(late_fee_amount, 0.0) / max(principal / max(term_months, 1), 1.0)) * 100.0)
    grace = float(grace_period_days) if grace_period_days is not None else 10.0
    is_var = 1.0 if rate_type in ("variable", "intro_variable") else 0.0
    has_balloon = 1.0 if balloon_payment_amount > 0 else 0.0
    lt = loan_type if loan_type in LOAN_TYPE_TO_IDX else "personal"

    one_hot = [1.0 if name == lt else 0.0 for name in LOAN_TYPES]
    return np.array(
        [
            float(np.log10(principal)),
            float(term_months),
            float(origination_fee_pct),
            float(other_fee_pct),
            float(eff_late_pct),
            grace,
            1.0 if prepayment_penalty_present else 0.0,
            is_var,
            has_balloon,
            *one_hot,
        ],
        dtype=float,
    )


def generate_market_dataset(n_samples: int = 1200, seed: int = 42) -> dict:
    """Return X (features), y_apr (effective APR), is_outlier (injected predatory loans), and metadata."""
    rng = np.random.default_rng(seed)
    rows: list[np.ndarray] = []
    aprs: list[float] = []
    outliers: list[int] = []
    loan_types: list[str] = []
    principals: list[float] = []

    type_probs = [0.22, 0.22, 0.24, 0.12, 0.10, 0.10]

    for _ in range(n_samples):
        lt = str(rng.choice(LOAN_TYPES, p=type_probs))
        mean_p, std_log, terms, base_apr, apr_std, base_orig = _TYPE_SPECS[lt]

        principal = float(np.clip(np.exp(np.log(mean_p) + rng.normal(0, std_log)), 1_000, 1_500_000))
        term = int(rng.choice(terms))

        # 8% predatory / outlier offers injected so anomaly detection & drift are realistic
        is_predatory = bool(rng.random() < 0.08)

        if is_predatory:
            orig_pct = float(np.clip(base_orig + rng.uniform(3.0, 6.5), 3.0, 10.0))
            other_fee_pct = float(rng.uniform(1.0, 3.0))
            late_pct = float(rng.uniform(5.0, 9.0))
            grace = int(rng.choice([0, 3, 5]))
            prepay = 1 if rng.random() < 0.85 else 0
            is_var = 1 if rng.random() < 0.55 else 0
            has_balloon = 1 if rng.random() < 0.6 else 0
            apr_bump = rng.uniform(3.0, 7.5)
        else:
            orig_pct = float(np.clip(rng.normal(base_orig, 0.7), 0.0, 3.5))
            other_fee_pct = float(np.clip(rng.exponential(0.35), 0.0, 1.8))
            late_pct = float(np.clip(rng.normal(3.2, 1.1), 0.5, 5.5))
            grace = int(rng.choice([10, 10, 12, 15, 15]))
            prepay = 1 if rng.random() < 0.08 else 0
            is_var = 1 if (lt == "mortgage" and rng.random() < 0.28) or (lt == "credit_card" and rng.random() < 0.75) else 0
            has_balloon = 1 if (lt == "business" and rng.random() < 0.12) else 0
            apr_bump = 0.0

        # Economically coherent effective APR target
        term_adj = 0.012 * (term - 48) if lt != "mortgage" else -0.002 * (term - 240)
        fee_apr_effect = (orig_pct + other_fee_pct) * (12.0 / max(term, 12)) * 2.1
        risk_premium = (
            prepay * 0.9
            + is_var * (-0.55 if lt == "mortgage" else 0.7)
            + has_balloon * 0.85
            + max(0.0, late_pct - 4.0) * 0.25
            - (grace - 10) * 0.06
        )
        eff_apr = float(
            np.clip(
                base_apr + term_adj + fee_apr_effect + risk_premium + apr_bump + rng.normal(0, apr_std * 0.45),
                2.5,
                39.9,
            )
        )

        other_fees = principal * (other_fee_pct / 100.0)
        balloon_amt = principal * 0.15 if has_balloon else 0.0

        vec = build_feature_vector(
            principal_amount=principal,
            term_months=term,
            origination_fee_pct=orig_pct,
            other_upfront_fees=other_fees,
            late_fee_pct=late_pct,
            late_fee_amount=0.0,
            grace_period_days=grace,
            prepayment_penalty_present=bool(prepay),
            rate_type="intro_variable" if is_var else "fixed",
            balloon_payment_amount=balloon_amt,
            loan_type=lt,
        )
        rows.append(vec)
        aprs.append(round(eff_apr, 2))
        outliers.append(1 if is_predatory else 0)
        loan_types.append(lt)
        principals.append(round(principal, 2))

    return {
        "X": np.vstack(rows),
        "y_apr": np.array(aprs, dtype=float),
        "is_outlier": np.array(outliers, dtype=int),
        "loan_types": loan_types,
        "principals": np.array(principals, dtype=float),
        "feature_names": FEATURE_NAMES,
    }
