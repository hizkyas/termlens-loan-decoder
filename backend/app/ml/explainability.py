"""Per-loan additive SHAP-style feature attribution for Fair Market APR predictions."""

from __future__ import annotations

from typing import Any

import numpy as np

from app.ml.data.market_dataset import FEATURE_NAMES

_HUMAN_LABELS = {
    "principal_log": "Loan Size (log10 Principal)",
    "term_months": "Repayment Term (Months)",
    "origination_fee_pct": "Origination Fee (%)",
    "other_upfront_fee_pct": "Other Upfront Fees (%)",
    "late_fee_pct": "Late Fee (%)",
    "grace_period_days": "Grace Period (Days)",
    "prepayment_penalty": "Prepayment Penalty",
    "is_variable_rate": "Variable / ARM Rate",
    "has_balloon": "Balloon Payment",
}


def compute_apr_shap_contributions(
    model: Any,
    x_row: np.ndarray,
    background_X: np.ndarray,
    top_k: int = 6,
) -> dict[str, Any]:
    """Compute exact occlusion/baseline-conditional Shapley-style additive contributions.

    Uses the market dataset mean as the reference baseline and measures each
    feature's marginal contribution toward the predicted Fair Market APR,
    normalized so base_value + sum(contributions) == predicted_apr.
    """
    x_vec = x_row.reshape(-1)
    bg_mean = np.mean(background_X[:, : len(FEATURE_NAMES)], axis=0)
    base_apr = float(model.predict(bg_mean.reshape(1, -1))[0])
    pred_apr = float(model.predict(x_vec.reshape(1, -1))[0])

    raw_deltas: list[float] = []
    for i in range(len(FEATURE_NAMES)):
        probe_on = bg_mean.copy()
        probe_on[i] = x_vec[i]
        delta_from_bg = float(model.predict(probe_on.reshape(1, -1))[0]) - base_apr

        probe_off = x_vec.copy()
        probe_off[i] = bg_mean[i]
        delta_from_x = pred_apr - float(model.predict(probe_off.reshape(1, -1))[0])

        # Symmetrized 2-point Shapley approximation (exact for additive models, fast for GBR)
        raw_deltas.append(0.5 * (delta_from_bg + delta_from_x))

    # Efficiency axiom normalization so contributions sum exactly to (pred_apr - base_apr)
    target_diff = pred_apr - base_apr
    raw_sum = sum(raw_deltas)
    if abs(raw_sum) > 1e-6:
        scale = target_diff / raw_sum
        raw_deltas = [d * scale for d in raw_deltas]

    items = []
    for fname, val, contrib in zip(FEATURE_NAMES, x_vec, raw_deltas):
        if fname.startswith("loan_type_") and val == 0.0:
            continue
        label = _HUMAN_LABELS.get(fname, fname.replace("loan_type_", "Loan Type: ").replace("_", " ").title())
        items.append(
            {
                "feature": fname,
                "label": label,
                "feature_value": round(float(val), 3),
                "apr_contribution": round(float(contrib), 3),
            }
        )

    items.sort(key=lambda d: abs(d["apr_contribution"]), reverse=True)
    return {
        "base_apr_pct": round(base_apr, 2),
        "predicted_apr_pct": round(pred_apr, 2),
        "contributions": items[:top_k],
    }
