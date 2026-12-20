import os
import tempfile

import pytest
from fastapi.testclient import TestClient

_tmp = tempfile.mkdtemp(prefix="termlens_ml_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/ml_test.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/uploads"
os.environ["AI_PROVIDER"] = "deterministic"

from app.core.config import get_settings  # noqa: E402
from app.core.rate_limit import rate_limiter  # noqa: E402
from app.db.session import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.ml.registry import get_model_card  # noqa: E402
from app.ml.semantic_retriever import reciprocal_rank_fusion  # noqa: E402

get_settings.cache_clear()


@pytest.fixture(autouse=True)
def reset_db():
    rate_limiter.reset()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


def _auth(client: TestClient, email: str) -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "ML Tester", "password": "strongpassword123"},
    )
    assert r.status_code == 201
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_model_card_quality_gates():
    card = get_model_card()
    assert card["clause_classifier"]["best_metrics"]["roc_auc_macro"] >= 0.85
    assert card["clause_classifier"]["best_metrics"]["f1_macro"] >= 0.60
    assert card["apr_regressor"]["best_metrics"]["r2"] >= 0.85
    assert card["anomaly_detector"]["roc_auc_vs_injected_outliers"] >= 0.90
    assert card["market_clustering"]["silhouette_score"] >= 0.25
    assert len(card["clause_classifier"]["confusion_matrix"]) == 8


def test_reciprocal_rank_fusion_combines_lists():
    fused = reciprocal_rank_fusion([2, 0, 1], [0, 2, 3])
    top_ids = [idx for idx, _ in fused[:2]]
    assert set(top_ids) == {0, 2}


def test_ml_endpoints_end_to_end():
    with TestClient(app) as client:
        headers = _auth(client, "ml@example.com")
        bob = _auth(client, "bob_ml@example.com")

        # Model card endpoint
        mc = client.get("/api/v1/ml/model-card")
        assert mc.status_code == 200
        assert mc.json()["model_version"].startswith("ml-")

        # Drift with 0 agreements -> insufficient_data
        dr0 = client.get("/api/v1/ml/drift", headers=headers)
        assert dr0.status_code == 200
        assert dr0.json()["status"] == "insufficient_data"

        # Load all 3 realistic samples
        ids = []
        for sid in ("auto_loan_trap", "arm_mortgage", "fair_personal_loan"):
            r = client.post("/api/v1/agreements/sample", json={"sample_id": sid}, headers=headers)
            assert r.status_code == 201
            ids.append(r.json()["id"])

        # ML insights on trap auto loan vs fair loan
        ins_auto = client.get(f"/api/v1/ml/insights/{ids[0]}", headers=headers).json()
        ins_fair = client.get(f"/api/v1/ml/insights/{ids[2]}", headers=headers).json()
        assert ins_auto["anomaly_detection"]["is_anomaly"] is True
        assert ins_auto["anomaly_detection"]["outlier_percentile"] > ins_fair["anomaly_detection"]["outlier_percentile"]
        assert ins_auto["clause_classification"]["risky_clauses_found"] >= 3
        assert len(ins_auto["market_clustering"]["peer_points"]) > 50

        # Ownership isolation on ML insights
        assert client.get(f"/api/v1/ml/insights/{ids[0]}", headers=bob).status_code == 404

        # Drift report now computes real PSI across submitted agreements
        dr = client.get("/api/v1/ml/drift", headers=headers)
        assert dr.status_code == 200
        assert dr.json()["status"] in ("stable", "watch", "drift_detected")
        assert len(dr.json()["features"]) >= 4
