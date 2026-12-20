import os
import tempfile

import pytest
from fastapi.testclient import TestClient

_tmp = tempfile.mkdtemp(prefix="termlens_scale_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/scale_test.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/uploads"
os.environ["AI_PROVIDER"] = "deterministic"

from app.core.config import get_settings  # noqa: E402
from app.core.rate_limit import rate_limiter  # noqa: E402
from app.db.session import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.ml.vector_store import compute_hashed_dense_embedding, search_corpus_vectors  # noqa: E402
from app.worker import list_dlq, run_with_retry  # noqa: E402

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
        json={"email": email, "full_name": "Scale Tester", "password": "strongpassword123"},
    )
    assert r.status_code == 201
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_worker_retry_and_dead_letter_queue():
    attempts = {"count": 0}

    def flaky_ok():
        attempts["count"] += 1
        if attempts["count"] < 2:
            raise RuntimeError("transient error")
        return "ag-123"

    assert run_with_retry("job-ok", "u-1", "ok.pdf", flaky_ok, max_attempts=3, base_backoff_s=0.01) == "ag-123"

    def always_fail():
        raise ValueError("corrupt pdf")

    res = run_with_retry("job-fail", "u-dlq", "bad.pdf", always_fail, max_attempts=2, base_backoff_s=0.01)
    assert res is None
    dlq = list_dlq(user_id="u-dlq")
    assert len(dlq) >= 1
    assert dlq[0]["job_id"] == "job-fail"
    assert dlq[0]["attempts"] == 2


def test_dense_vector_store_similarity():
    class DummyChunk:
        def __init__(self, aid, page, heading, text):
            self.agreement_id = aid
            self.page_number = page
            self.heading = heading
            self.text = text
            self.embedding_json = compute_hashed_dense_embedding(f"{heading} {text}")

    chunks = [
        DummyChunk("a1", 1, "Prepayment", "3% prepayment penalty applies within 36 months"),
        DummyChunk("a2", 2, "Arbitration", "Binding arbitration waives jury trial rights"),
    ]
    hits = search_corpus_vectors("prepayment penalty", chunks, top_k=1)
    assert len(hits) == 1
    assert hits[0]["agreement_id"] == "a1"


def test_market_rates_and_dlq_endpoints():
    with TestClient(app) as client:
        headers = _auth(client, "scale@example.com")

        mr = client.get("/api/v1/ml/market-rates")
        assert mr.status_code == 200
        assert "mortgage_30y" in mr.json()["rates_pct"]

        sync = client.post("/api/v1/ml/sync-market-rates?auto_retrain=false", headers=headers)
        assert sync.status_code == 200
        assert sync.json()["model_version"].startswith("ml-")

        dlq = client.get("/api/v1/jobs/dlq", headers=headers)
        assert dlq.status_code == 200
        assert isinstance(dlq.json()["items"], list)
