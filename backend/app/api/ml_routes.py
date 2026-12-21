from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user, get_owned_agreement
from app.db.models import Agreement, AuditLog, User
from app.db.session import get_db
from app.ml.drift import compute_drift_report
from app.ml.market_feed import fetch_live_market_rates
from app.ml.registry import get_model_card, predict_agreement_ml_insights, retrain_models

router = APIRouter(prefix="/api/v1/ml", tags=["ml"])


@router.get("/model-card")
def model_card():
    return get_model_card()


@router.get("/insights/{agreement_id}")
def agreement_ml_insights(
    agreement_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    agreement = get_owned_agreement(agreement_id, user, db)
    if agreement.terms is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Agreement terms are required for ML inference.",
        )
    return predict_agreement_ml_insights(agreement)


@router.get("/drift")
def drift_report(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Agreement)
        .where(Agreement.user_id == user.id)
        .options(selectinload(Agreement.terms))
    )
    agreements = list(db.scalars(stmt).all())
    return compute_drift_report(agreements)


def _require_non_demo_user(user: User) -> None:
    if user.email == "demo@termlens.dev":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo accounts cannot modify global ML model artifacts.",
        )


@router.post("/retrain")
def retrain(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_non_demo_user(user)
    card = retrain_models()
    db.add(
        AuditLog(
            user_id=user.id,
            agreement_id=None,
            action="ml_retrained",
            actor_email=user.email,
            details_json={
                "model_version": card["model_version"],
                "artifact_sha256": card["artifact_sha256"][:16],
                "classifier_f1_macro": card["clause_classifier"]["best_metrics"]["f1_macro"],
                "regressor_r2": card["apr_regressor"]["best_metrics"]["r2"],
                "anomaly_roc_auc": card["anomaly_detector"]["roc_auc_vs_injected_outliers"],
                "clustering_silhouette": card["market_clustering"]["silhouette_score"],
            },
        )
    )
    db.commit()
    return card


@router.get("/market-rates")
def market_rates():
    return fetch_live_market_rates()


@router.post("/sync-market-rates")
def sync_market_rates_and_retrain(
    auto_retrain: bool = True,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_non_demo_user(user)
    feed = fetch_live_market_rates()
    card = retrain_models() if auto_retrain else get_model_card()
    db.add(
        AuditLog(
            user_id=user.id,
            agreement_id=None,
            action="market_rates_synced",
            actor_email=user.email,
            details_json={"source": feed["source"], "rates_pct": feed["rates_pct"], "retrained": auto_retrain},
        )
    )
    db.commit()
    return {"feed": feed, "model_version": card["model_version"], "artifact_sha256": card["artifact_sha256"][:16]}
