import os
import tempfile

import pytest
from fastapi.testclient import TestClient

_tmp = tempfile.mkdtemp(prefix="termlens_demo_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/demo_test.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/uploads"
os.environ["AI_PROVIDER"] = "deterministic"

from app.core.config import get_settings  # noqa: E402
from app.core.rate_limit import rate_limiter  # noqa: E402
from app.db.session import Base, engine  # noqa: E402
from app.main import app  # noqa: E402

get_settings.cache_clear()


@pytest.fixture(autouse=True)
def reset_db():
    rate_limiter.reset()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


def test_one_click_demo_and_counter_offer():
    with TestClient(app) as client:
        # 1. One-click demo login seeds all 3 realistic agreements
        r = client.post("/api/v1/auth/demo")
        assert r.status_code == 200, r.text
        headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

        agreements = client.get("/api/v1/agreements", headers=headers).json()
        assert len(agreements) == 3

        # 2. Calling demo login again reuses existing seeded portfolio (idempotent)
        r2 = client.post("/api/v1/auth/demo")
        assert r2.status_code == 200
        assert len(client.get("/api/v1/agreements", headers=headers).json()) == 3

        # 3. Generate data-backed counter-offer on the auto loan trap
        auto = next(a for a in agreements if a["loan_type"] == "auto")
        co = client.post(f"/api/v1/agreements/{auto['id']}/counter-offer", headers=headers)
        assert co.status_code == 200
        data = co.json()
        assert data["projected_total_savings"] > 500
        assert data["asks_count"] >= 3
        assert "origination fee" in data["letter"].lower()
