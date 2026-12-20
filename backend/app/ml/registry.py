"""Thread-safe ML model registry, artifact loading, and inference service."""

from __future__ import annotations

import json
import re
import threading
from typing import Any

import joblib
import numpy as np

from app.ml.data.market_dataset import build_feature_vector
from app.ml.explainability import compute_apr_shap_contributions
from app.ml.training import MODEL_BUNDLE_PATH, MODEL_CARD_PATH, train_and_save_all

_lock = threading.Lock()
_bundle_cache: dict[str, Any] | None = None
_card_cache: dict[str, Any] | None = None


def ensure_models_loaded(force_reload: bool = False) -> tuple[dict[str, Any], dict[str, Any]]:
    global _bundle_cache, _card_cache
    with _lock:
        if not force_reload and _bundle_cache is not None and _card_cache is not None:
            return _bundle_cache, _card_cache
        if not MODEL_BUNDLE_PATH.exists() or not MODEL_CARD_PATH.exists():
            card = train_and_save_all()
            _card_cache = card
            _bundle_cache = joblib.load(MODEL_BUNDLE_PATH)
        else:
            _bundle_cache = joblib.load(MODEL_BUNDLE_PATH)
            _card_cache = json.loads(MODEL_CARD_PATH.read_text(encoding="utf-8"))
        return _bundle_cache, _card_cache


def retrain_models() -> dict[str, Any]:
    card = train_and_save_all()
    ensure_models_loaded(force_reload=True)
    return card


def get_model_card() -> dict[str, Any]:
    _, card = ensure_models_loaded()
    return card


def _explain_clause(explainer: Any, text: str, target_class: str, top_k: int = 4) -> list[str]:
    vec = explainer.named_steps["tfidf"]
    lr = explainer.named_steps["clf"]
    x_row = vec.transform([text])
    classes = list(lr.classes_)
    if target_class not in classes:
        return []
    c_idx = classes.index(target_class)
    feature_names = vec.get_feature_names_out()
    weights = lr.coef_[c_idx]
    nz_cols = x_row.nonzero()[1]
    scored = [(float(x_row[0, j] * weights[j]), str(feature_names[j])) for j in nz_cols]
    scored = [item for item in scored if item[0] > 0]
    scored.sort(key=lambda t: t[0], reverse=True)
    return [tok for _, tok in scored[:top_k]]


def classify_document_clauses(chunks: list) -> list[dict[str, Any]]:
    """Classify each meaningful sentence inside document chunks with explainability."""
    bundle, _ = ensure_models_loaded()
    clf = bundle["clause_classifier"]
    explainer = bundle["clause_explainer"]

    results: list[dict[str, Any]] = []
    seen_sentences: set[str] = set()

    for ch in chunks:
        text = re.sub(r"\s+", " ", ch.text).strip()
        sentences = re.split(r"(?<=[.!?])\s+", text)
        for sent in sentences:
            s = sent.strip()
            if len(s) < 30 or s in seen_sentences:
                continue
            seen_sentences.add(s)
            proba = clf.predict_proba([s])[0]
            classes = list(clf.classes_)
            top_idx = int(np.argmax(proba))
            pred_label = str(classes[top_idx])
            confidence = float(proba[top_idx])
            top_terms = _explain_clause(explainer, s, pred_label)
            results.append(
                {
                    "page_number": ch.page_number,
                    "heading": ch.heading,
                    "sentence": s[:260],
                    "predicted_label": pred_label,
                    "confidence": round(confidence, 3),
                    "top_terms": top_terms,
                }
            )

    # Sort risky high-confidence predictions first, capped for clean UI
    results.sort(
        key=lambda r: (0 if r["predicted_label"] != "safe_standard" else 1, -r["confidence"])
    )
    return results[:18]


def _percentile_rank(val: float, arr: np.ndarray) -> int:
    return int(round(float(np.mean(arr <= val)) * 100.0))


def predict_agreement_ml_insights(agreement: Any) -> dict[str, Any]:
    """Run all 4 ML models on a single persisted agreement."""
    bundle, card = ensure_models_loaded()
    t = agreement.terms
    if t is None:
        raise ValueError("Agreement has no extracted terms.")

    x_base = build_feature_vector(
        principal_amount=t.principal_amount,
        term_months=t.term_months,
        origination_fee_pct=t.origination_fee_pct,
        other_upfront_fees=t.other_upfront_fees,
        late_fee_pct=t.late_fee_pct,
        late_fee_amount=t.late_fee_amount,
        grace_period_days=t.grace_period_days,
        prepayment_penalty_present=t.prepayment_penalty_present,
        rate_type=t.rate_type,
        balloon_payment_amount=t.balloon_payment_amount,
        loan_type=agreement.loan_type,
    ).reshape(1, -1)

    # 1. Fair Market APR Regression + SHAP-style additive attribution
    predicted_apr = float(bundle["apr_regressor"].predict(x_base)[0])
    shap_breakdown = compute_apr_shap_contributions(
        bundle["apr_regressor"], x_base, bundle["market_X_with_apr"]
    )
    mae = float(bundle["cv_apr_mae"])
    actual_eff_apr = float(t.effective_apr_pct)
    apr_delta = round(actual_eff_apr - predicted_apr, 2)
    if apr_delta >= 1.75:
        pricing_verdict = "significantly_overpriced"
    elif apr_delta >= 0.75:
        pricing_verdict = "above_market"
    elif apr_delta <= -0.75:
        pricing_verdict = "below_market"
    else:
        pricing_verdict = "fair_market"

    # 2. Isolation Forest Anomaly Detection
    x_full = np.column_stack([x_base, np.array([[actual_eff_apr]])])
    x_anom_scaled = bundle["anomaly_scaler"].transform(x_full)
    raw_score = float(bundle["anomaly_model"].decision_function(x_anom_scaled)[0])
    is_anomaly = bool(bundle["anomaly_model"].predict(x_anom_scaled)[0] == -1)

    # Normalize anomaly score into an intuitive 0-100 outlier index
    market_X = bundle["market_X_with_apr"]
    m_scores = bundle["anomaly_model"].decision_function(bundle["anomaly_scaler"].transform(market_X))
    outlier_percentile = int(round(float(np.mean(m_scores >= raw_score)) * 100.0))

    # Peer percentiles (filtered by loan type when sufficient samples exist)
    same_type_mask = np.array([lt == agreement.loan_type for lt in bundle["market_loan_types"]])
    peer_X = market_X[same_type_mask] if int(np.sum(same_type_mask)) >= 30 else market_X
    percentiles = {
        "effective_apr_pct": _percentile_rank(actual_eff_apr, peer_X[:, -1]),
        "origination_fee_pct": _percentile_rank(t.origination_fee_pct, peer_X[:, 2]),
        "other_upfront_fee_pct": _percentile_rank(float(x_base[0, 3]), peer_X[:, 3]),
        "grace_period_days": _percentile_rank(float(x_base[0, 5]), peer_X[:, 5]),
        "term_months": _percentile_rank(float(t.term_months), peer_X[:, 1]),
    }

    # 3. K-Means Market Cluster + PCA 2D Projection
    cols = [0, 1, 2, 3, 4, 5, 6, 7, 8, -1]
    x_econ_scaled = bundle["cluster_scaler"].transform(x_full[:, cols])
    cluster_id = int(bundle["kmeans"].predict(x_econ_scaled)[0])
    cluster_name = bundle["cluster_names"].get(cluster_id, f"Cluster {cluster_id}")
    pca_pt = bundle["pca"].transform(x_econ_scaled)[0]

    # 4. Supervised Clause Risk Classifier
    clause_predictions = classify_document_clauses(agreement.chunks)
    risky_clause_count = sum(1 for c in clause_predictions if c["predicted_label"] != "safe_standard")

    return {
        "model_version": bundle["version"],
        "trained_at": bundle["trained_at"],
        "fair_apr_regression": {
            "predicted_apr_pct": round(predicted_apr, 2),
            "uncertainty_mae": round(mae, 2),
            "actual_effective_apr_pct": round(actual_eff_apr, 2),
            "spread_vs_market_pct": apr_delta,
            "verdict": pricing_verdict,
            "model_r2": card["apr_regressor"]["best_metrics"]["r2"],
            "model_name": card["apr_regressor"]["selected_model"],
            "shap_breakdown": shap_breakdown,
        },
        "anomaly_detection": {
            "is_anomaly": is_anomaly,
            "isolation_score": round(raw_score, 4),
            "outlier_percentile": outlier_percentile,
            "peer_group": agreement.loan_type if int(np.sum(same_type_mask)) >= 30 else "all_loans",
            "peer_sample_size": int(len(peer_X)),
            "feature_percentiles": percentiles,
        },
        "market_clustering": {
            "cluster_id": cluster_id,
            "cluster_name": cluster_name,
            "agreement_point": {
                "x": round(float(pca_pt[0]), 3),
                "y": round(float(pca_pt[1]), 3),
            },
            "peer_points": bundle["peer_points"],
            "silhouette_score": card["market_clustering"]["silhouette_score"],
            "clusters": card["market_clustering"]["clusters"],
        },
        "clause_classification": {
            "model_name": card["clause_classifier"]["selected_model"],
            "cv_f1_macro": card["clause_classifier"]["best_metrics"]["f1_macro"],
            "risky_clauses_found": risky_clause_count,
            "predictions": clause_predictions,
        },
    }
