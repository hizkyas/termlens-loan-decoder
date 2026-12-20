"""End-to-end ML training, cross-validation, evaluation, and Model Card generation.

Run via CLI:
    python -m app.ml.training
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.ensemble import GradientBoostingRegressor, IsolationForest, RandomForestRegressor
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    davies_bouldin_score,
    f1_score,
    mean_absolute_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    root_mean_squared_error,
    silhouette_score,
)
from sklearn.model_selection import KFold, StratifiedKFold, cross_val_predict
from sklearn.naive_bayes import ComplementNB
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler, label_binarize
from sklearn.svm import LinearSVC

from app.ml.data.clauses_dataset import LABELS, get_clause_dataset
from app.ml.data.market_dataset import FEATURE_NAMES, generate_market_dataset

ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
MODEL_BUNDLE_PATH = ARTIFACTS_DIR / "termlens_ml_bundle.joblib"
MODEL_CARD_PATH = ARTIFACTS_DIR / "model_card.json"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def _train_clause_classifier() -> tuple[Pipeline, dict[str, Any]]:
    texts, labels = get_clause_dataset()
    y = np.array(labels)
    # Match scikit-learn's alphabetical classes_ ordering so probability columns align with label_binarize
    ordered_classes = sorted(LABELS)
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)

    candidates: dict[str, Pipeline] = {
        "logistic_regression": Pipeline(
            [
                ("tfidf", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english", max_features=3500)),
                ("clf", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)),
            ]
        ),
        "complement_nb": Pipeline(
            [
                ("tfidf", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english", max_features=3500)),
                ("clf", ComplementNB(alpha=0.35)),
            ]
        ),
        "calibrated_linear_svc": Pipeline(
            [
                ("tfidf", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english", max_features=3500)),
                ("clf", CalibratedClassifierCV(LinearSVC(C=1.5, class_weight="balanced", random_state=42), cv=3)),
            ]
        ),
    }

    comparison = []
    best_name = ""
    best_f1 = -1.0
    best_oof_preds = None
    best_oof_proba = None

    y_bin = label_binarize(y, classes=ordered_classes)

    for name, pipe in candidates.items():
        oof_preds = cross_val_predict(pipe, texts, y, cv=cv)
        oof_proba = cross_val_predict(pipe, texts, y, cv=cv, method="predict_proba")
        acc = float(accuracy_score(y, oof_preds))
        prec = float(precision_score(y, oof_preds, average="macro", zero_division=0))
        rec = float(recall_score(y, oof_preds, average="macro", zero_division=0))
        f1 = float(f1_score(y, oof_preds, average="macro", zero_division=0))
        roc_auc = float(roc_auc_score(y_bin, oof_proba, average="macro", multi_class="ovr"))
        comparison.append(
            {
                "model": name,
                "cv_accuracy": round(acc, 4),
                "cv_precision_macro": round(prec, 4),
                "cv_recall_macro": round(rec, 4),
                "cv_f1_macro": round(f1, 4),
                "cv_roc_auc_macro": round(roc_auc, 4),
            }
        )
        if f1 > best_f1:
            best_f1 = f1
            best_name = name
            best_oof_preds = oof_preds
            best_oof_proba = oof_proba

    best_pipe = candidates[best_name]
    best_pipe.fit(texts, y)

    # Always keep a fitted LogisticRegression explainer for interpretable n-gram weights
    explainer_pipe = candidates["logistic_regression"]
    explainer_pipe.fit(texts, y)
    vec = explainer_pipe.named_steps["tfidf"]
    lr = explainer_pipe.named_steps["clf"]
    feature_names = np.array(vec.get_feature_names_out())
    top_terms: dict[str, list[str]] = {}
    for idx, cls in enumerate(lr.classes_):
        top_idx = np.argsort(lr.coef_[idx])[::-1][:8]
        top_terms[str(cls)] = [str(feature_names[j]) for j in top_idx]

    cm = confusion_matrix(y, best_oof_preds, labels=ordered_classes).tolist()
    best_auc = float(roc_auc_score(y_bin, best_oof_proba, average="macro", multi_class="ovr"))

    card = {
        "task": "Supervised Multi-Class NLP Clause Risk Classification",
        "dataset_size": len(texts),
        "num_classes": len(ordered_classes),
        "classes": ordered_classes,
        "selected_model": best_name,
        "cv_strategy": "5-fold StratifiedKFold",
        "model_comparison": comparison,
        "best_metrics": {
            "accuracy": round(float(accuracy_score(y, best_oof_preds)), 4),
            "f1_macro": round(best_f1, 4),
            "roc_auc_macro": round(best_auc, 4),
        },
        "confusion_matrix": cm,
        "top_terms_per_class": top_terms,
    }
    return best_pipe, card


def _train_apr_regressor(X: np.ndarray, y_apr: np.ndarray) -> tuple[Any, dict[str, Any]]:
    cv = KFold(n_splits=5, shuffle=True, random_state=42)
    candidates: dict[str, Any] = {
        "ridge": Pipeline([("scaler", StandardScaler()), ("reg", Ridge(alpha=1.0))]),
        "random_forest": RandomForestRegressor(n_estimators=160, max_depth=10, random_state=42, n_jobs=-1),
        "gradient_boosting": GradientBoostingRegressor(
            n_estimators=160, learning_rate=0.06, max_depth=4, random_state=42
        ),
    }

    comparison = []
    best_name = ""
    best_r2 = -999.0
    best_mae = 0.0
    best_rmse = 0.0

    for name, model in candidates.items():
        oof = cross_val_predict(model, X, y_apr, cv=cv)
        mae = float(mean_absolute_error(y_apr, oof))
        rmse = float(root_mean_squared_error(y_apr, oof))
        r2 = float(r2_score(y_apr, oof))
        comparison.append(
            {
                "model": name,
                "cv_mae": round(mae, 3),
                "cv_rmse": round(rmse, 3),
                "cv_r2": round(r2, 4),
            }
        )
        if r2 > best_r2:
            best_r2 = r2
            best_mae = mae
            best_rmse = rmse
            best_name = name

    best_model = candidates[best_name]
    best_model.fit(X, y_apr)

    # Feature importances from best model (tree importances or |coef|)
    if hasattr(best_model, "feature_importances_"):
        imps = best_model.feature_importances_
    elif hasattr(best_model, "named_steps"):
        imps = np.abs(best_model.named_steps["reg"].coef_)
    else:
        imps = np.zeros(len(FEATURE_NAMES))
    imp_total = float(np.sum(imps)) or 1.0
    feature_importance = sorted(
        [
            {"feature": fname, "importance": round(float(val / imp_total), 4)}
            for fname, val in zip(FEATURE_NAMES, imps)
        ],
        key=lambda d: d["importance"],
        reverse=True,
    )[:10]

    card = {
        "task": "Regression — Fair Market Effective APR Prediction",
        "data_source": "Synthetic benchmark market dataset (n=1200, clearly labeled)",
        "selected_model": best_name,
        "cv_strategy": "5-fold KFold",
        "model_comparison": comparison,
        "best_metrics": {
            "mae": round(best_mae, 3),
            "rmse": round(best_rmse, 3),
            "r2": round(best_r2, 4),
        },
        "feature_importance": feature_importance,
    }
    return best_model, card


def _train_anomaly_detector(X_with_apr: np.ndarray, y_outlier: np.ndarray) -> tuple[StandardScaler, IsolationForest, dict[str, Any]]:
    scaler = StandardScaler()
    Xs = scaler.fit_transform(X_with_apr)

    iso = IsolationForest(
        n_estimators=200,
        contamination=0.08,
        random_state=42,
    )
    iso.fit(Xs)

    # Higher raw score = more normal; negate for anomaly probability ranking
    anomaly_strength = -iso.decision_function(Xs)
    roc_auc = float(roc_auc_score(y_outlier, anomaly_strength))
    pr_auc = float(average_precision_score(y_outlier, anomaly_strength))
    preds = (iso.predict(Xs) == -1).astype(int)
    f1 = float(f1_score(y_outlier, preds, zero_division=0))

    # Distribution quantiles for PSI data drift monitoring
    baseline_quantiles: dict[str, list[float]] = {}
    col_names = FEATURE_NAMES + ["effective_apr_pct"]
    for i, cname in enumerate(col_names[:10]):  # numeric + effective APR
        qs = np.quantile(X_with_apr[:, i], [0.0, 0.1, 0.25, 0.5, 0.75, 0.9, 1.0])
        baseline_quantiles[cname] = [round(float(v), 4) for v in qs]
    # Also store effective_apr_pct quantiles explicitly
    apr_qs = np.quantile(X_with_apr[:, -1], [0.0, 0.1, 0.25, 0.5, 0.75, 0.9, 1.0])
    baseline_quantiles["effective_apr_pct"] = [round(float(v), 4) for v in apr_qs]

    card = {
        "task": "Unsupervised Anomaly Detection (Isolation Forest)",
        "contamination": 0.08,
        "roc_auc_vs_injected_outliers": round(roc_auc, 4),
        "pr_auc_vs_injected_outliers": round(pr_auc, 4),
        "f1_vs_injected_outliers": round(f1, 4),
        "baseline_samples": int(len(X_with_apr)),
        "baseline_quantiles": baseline_quantiles,
    }
    return scaler, iso, card


def _train_market_clustering(X_with_apr: np.ndarray, loan_types: list[str]) -> tuple[StandardScaler, KMeans, PCA, dict[int, str], list[dict], dict[str, Any]]:
    # Cluster on key numeric economic dimensions (excluding one-hot loan type flags)
    # Indices: 0=principal_log, 1=term_months, 2=orig_pct, 3=other_pct, 4=late_pct, 5=grace, 6=prepay, 7=is_var, 8=balloon, -1=effective_apr
    cols = [0, 1, 2, 3, 4, 5, 6, 7, 8, -1]
    X_econ = X_with_apr[:, cols]
    scaler = StandardScaler()
    Xs = scaler.fit_transform(X_econ)

    # Evaluate k=3..6 and report silhouette scores
    k_evals = []
    for k in (3, 4, 5, 6):
        km_tmp = KMeans(n_clusters=k, n_init=10, random_state=42)
        lab_tmp = km_tmp.fit_predict(Xs)
        k_evals.append(
            {
                "k": k,
                "silhouette": round(float(silhouette_score(Xs, lab_tmp)), 4),
                "davies_bouldin": round(float(davies_bouldin_score(Xs, lab_tmp)), 4),
            }
        )

    best_k = 4
    kmeans = KMeans(n_clusters=best_k, n_init=20, random_state=42)
    cluster_ids = kmeans.fit_predict(Xs)

    sil = float(silhouette_score(Xs, cluster_ids))
    dbi = float(davies_bouldin_score(Xs, cluster_ids))

    pca = PCA(n_components=2, random_state=42)
    coords = pca.fit_transform(Xs)

    # Assign human-readable labels based on cluster centroids in original units
    cluster_names: dict[int, str] = {}
    cluster_stats = []
    for cid in range(best_k):
        mask = cluster_ids == cid
        sub = X_econ[mask]
        mean_apr = float(np.mean(sub[:, -1]))
        mean_orig = float(np.mean(sub[:, 2]))
        mean_term = float(np.mean(sub[:, 1]))
        mean_prepay = float(np.mean(sub[:, 6]))
        if mean_term >= 150:
            name = "Long-Term Mortgage Tier"
        elif mean_orig >= 3.0 or mean_prepay >= 0.45:
            name = "High-Fee / Restrictive Risk"
        elif mean_apr >= 14.0:
            name = "High-APR Revolving / Short-Term"
        else:
            name = "Standard Prime Fixed"
        # Ensure uniqueness
        if name in cluster_names.values():
            name = f"{name} #{cid + 1}"
        cluster_names[cid] = name
        cluster_stats.append(
            {
                "cluster_id": cid,
                "name": name,
                "count": int(np.sum(mask)),
                "avg_effective_apr": round(mean_apr, 2),
                "avg_origination_pct": round(mean_orig, 2),
                "avg_term_months": round(mean_term, 1),
            }
        )

    # Sample 180 points for fast frontend PCA scatter visualization
    rng = np.random.default_rng(42)
    sample_idx = rng.choice(len(coords), size=min(180, len(coords)), replace=False)
    peer_points = [
        {
            "x": round(float(coords[i, 0]), 3),
            "y": round(float(coords[i, 1]), 3),
            "cluster_id": int(cluster_ids[i]),
            "cluster_name": cluster_names[int(cluster_ids[i])],
            "loan_type": loan_types[i],
            "effective_apr": round(float(X_econ[i, -1]), 2),
            "origination_pct": round(float(X_econ[i, 2]), 2),
        }
        for i in sample_idx
    ]

    card = {
        "task": "Unsupervised K-Means Market Segmentation + PCA Projection",
        "selected_k": best_k,
        "silhouette_score": round(sil, 4),
        "davies_bouldin_index": round(dbi, 4),
        "pca_explained_variance_ratio": [round(float(v), 4) for v in pca.explained_variance_ratio_],
        "k_sweep": k_evals,
        "clusters": cluster_stats,
    }
    return scaler, kmeans, pca, cluster_names, peer_points, card


def train_and_save_all() -> dict[str, Any]:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    market = generate_market_dataset(n_samples=1200, seed=42)
    X = market["X"]
    y_apr = market["y_apr"]
    y_outlier = market["is_outlier"]
    X_with_apr = np.column_stack([X, y_apr])

    clause_clf, clf_card = _train_clause_classifier()
    apr_reg, reg_card = _train_apr_regressor(X, y_apr)
    anom_scaler, anom_model, anom_card = _train_anomaly_detector(X_with_apr, y_outlier)
    cl_scaler, kmeans, pca, cluster_names, peer_points, cl_card = _train_market_clustering(
        X_with_apr, market["loan_types"]
    )

    # Also fit a standalone LR explainer on clause data for per-clause n-gram explanations
    texts, labels = get_clause_dataset()
    explainer = Pipeline(
        [
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english", max_features=3500)),
            ("clf", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)),
        ]
    )
    explainer.fit(texts, np.array(labels))

    bundle = {
        "version": "ml-v1.0.0",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "clause_classifier": clause_clf,
        "clause_explainer": explainer,
        "apr_regressor": apr_reg,
        "anomaly_scaler": anom_scaler,
        "anomaly_model": anom_model,
        "cluster_scaler": cl_scaler,
        "kmeans": kmeans,
        "pca": pca,
        "cluster_names": cluster_names,
        "peer_points": peer_points,
        "market_X_with_apr": X_with_apr,
        "market_loan_types": market["loan_types"],
        "cv_apr_mae": reg_card["best_metrics"]["mae"],
        "baseline_quantiles": anom_card["baseline_quantiles"],
    }
    joblib.dump(bundle, MODEL_BUNDLE_PATH, compress=3)
    checksum = _sha256_file(MODEL_BUNDLE_PATH)

    model_card = {
        "model_version": bundle["version"],
        "trained_at": bundle["trained_at"],
        "artifact_sha256": checksum,
        "feature_names": FEATURE_NAMES + ["effective_apr_pct"],
        "disclaimer": (
            "Market regression, anomaly detection, and clustering models are trained on a "
            "clearly labeled synthetic benchmark distribution (n=1200) for demonstration and "
            "can be retrained on proprietary lender datasets with zero code changes."
        ),
        "clause_classifier": clf_card,
        "apr_regressor": reg_card,
        "anomaly_detector": {k: v for k, v in anom_card.items() if k != "baseline_quantiles"},
        "market_clustering": cl_card,
    }
    MODEL_CARD_PATH.write_text(json.dumps(model_card, indent=2), encoding="utf-8")
    # Also silence sklearn warning on LinearSVC/unused cross_val_score import by dropping unused import
    return model_card


if __name__ == "__main__":
    card = train_and_save_all()
    print(json.dumps({
        "model_version": card["model_version"],
        "artifact_sha256": card["artifact_sha256"][:16],
        "clause_classifier": card["clause_classifier"]["best_metrics"],
        "apr_regressor": card["apr_regressor"]["best_metrics"],
        "anomaly_roc_auc": card["anomaly_detector"]["roc_auc_vs_injected_outliers"],
        "clustering_silhouette": card["market_clustering"]["silhouette_score"],
    }, indent=2))
