"""Population Stability Index (PSI) data drift monitoring for submitted loans."""

from __future__ import annotations

from typing import Any

import numpy as np

from app.ml.registry import ensure_models_loaded


def _psi_from_quantiles(baseline_edges: list[float], observed: np.ndarray) -> float:
    """Compute PSI using baseline quantile bin edges."""
    if len(observed) < 2:
        return 0.0
    # Ensure strictly increasing edges by deduplicating ties
    edges = np.unique(np.array(baseline_edges, dtype=float))
    if len(edges) < 3:
        return 0.0

    # Baseline expected proportions match [0.0, 0.1, 0.25, 0.5, 0.75, 0.9, 1.0] quantile edges
    n_bins = len(edges) - 1
    if n_bins == 6:
        expected = np.array([0.10, 0.15, 0.25, 0.25, 0.15, 0.10], dtype=float)
    else:
        expected = np.full(n_bins, 1.0 / n_bins)
    counts, _ = np.histogram(observed, bins=np.concatenate(([-np.inf], edges[1:-1], [np.inf])))
    actual = counts / max(float(len(observed)), 1.0)

    # Smooth zeros to prevent log(0)
    eps = 1e-4
    expected = np.clip(expected, eps, 1.0)
    actual = np.clip(actual, eps, 1.0)
    return float(np.sum((actual - expected) * np.log(actual / expected)))


def compute_drift_report(agreements: list[Any]) -> dict[str, Any]:
    bundle, _ = ensure_models_loaded()
    quantiles = bundle.get("baseline_quantiles", {})

    samples = [a for a in agreements if a.terms is not None]
    if len(samples) < 3:
        return {
            "status": "insufficient_data",
            "submitted_count": len(samples),
            "min_required": 3,
            "message": "Submit at least 3 agreements to compute Population Stability Index (PSI) drift scores.",
            "features": [],
        }

    observed_map = {
        "effective_apr_pct": np.array([a.terms.effective_apr_pct for a in samples], dtype=float),
        "origination_fee_pct": np.array([a.terms.origination_fee_pct for a in samples], dtype=float),
        "term_months": np.array([a.terms.term_months for a in samples], dtype=float),
        "grace_period_days": np.array(
            [a.terms.grace_period_days if a.terms.grace_period_days is not None else 10.0 for a in samples],
            dtype=float,
        ),
        "late_fee_pct": np.array([a.terms.late_fee_pct for a in samples], dtype=float),
    }

    features = []
    max_psi = 0.0
    for fname, vals in observed_map.items():
        edges = quantiles.get(fname)
        if not edges:
            continue
        psi = _psi_from_quantiles(edges, vals)
        max_psi = max(max_psi, psi)
        severity = "high" if psi >= 0.25 else "moderate" if psi >= 0.1 else "stable"
        features.append(
            {
                "feature": fname,
                "psi": round(psi, 4),
                "severity": severity,
                "observed_mean": round(float(np.mean(vals)), 2),
                "baseline_median": round(float(edges[len(edges) // 2]), 2),
            }
        )

    overall = "drift_detected" if max_psi >= 0.25 else "watch" if max_psi >= 0.1 else "stable"
    return {
        "status": overall,
        "submitted_count": len(samples),
        "max_psi": round(max_psi, 4),
        "thresholds": {"stable": "< 0.10", "moderate": "0.10 - 0.25", "high_drift": ">= 0.25"},
        "features": features,
    }
