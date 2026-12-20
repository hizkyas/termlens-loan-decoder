import os
import tempfile
import time

import pytest
from fastapi.testclient import TestClient

_tmp = tempfile.mkdtemp(prefix="termlens_ent_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/ent_test.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/uploads"
os.environ["AI_PROVIDER"] = "deterministic"

from app.core.config import get_settings  # noqa: E402
from app.core.rate_limit import rate_limiter  # noqa: E402
from app.db.session import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services.finance_engine import evaluate_tila_compliance, monte_carlo_arm_simulation  # noqa: E402
from app.services.pii_redactor import redact_pii  # noqa: E402
from app.services.webhooks import sign_payload  # noqa: E402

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
        json={"email": email, "full_name": "Enterprise User", "password": "strongpassword123"},
    )
    assert r.status_code == 201
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_pii_redactor_scrubs_sensitive_fields():
    raw = "Borrower John Doe SSN 123-45-6789, email john@acme.com, phone (415) 555-0199, Account Number: 9876543210."
    res = redact_pii(raw)
    assert res.total_redactions == 4
    assert "123-45-6789" not in res.sanitized_text
    assert "john@acme.com" not in res.sanitized_text
    assert "[REDACTED_SSN]" in res.sanitized_text
    assert "[REDACTED_ACCOUNT]" in res.sanitized_text


def test_monte_carlo_and_tila_compliance():
    mc = monte_carlo_arm_simulation(
        principal=360_000,
        initial_rate_pct=5.45,
        term_months=360,
        intro_period_months=60,
        rate_cap_pct=10.45,
        n_paths=200,
    )
    assert mc["paths"] == 200
    assert mc["p90_peak_payment"] >= mc["p50_peak_payment"]
    assert mc["rate_cap_pct"] == 10.45

    tila_fail = evaluate_tila_compliance(8.90, 11.26, 590.24, 590.24, balloon_payment_amount=3200.0)
    assert tila_fail["overall_status"] == "non_compliant"
    assert tila_fail["apr_tolerance_pct"] == 0.25

    tila_pass = evaluate_tila_compliance(7.42, 7.50, 567.71, 567.71, balloon_payment_amount=0.0)
    assert tila_pass["overall_status"] == "compliant"


def test_async_upload_workspaces_webhooks_shap_and_metrics():
    with TestClient(app) as client:
        alice = _auth(client, "alice_ent@example.com")
        bob = _auth(client, "bob_ent@example.com")

        # 1. Async upload + poll job completion
        sample_txt = (
            b"Lender: Summit Bank\nPrincipal Amount: $25,000.00\nTerm: 48 months\n"
            b"Interest Rate: 7.50% per annum\nStated APR: 7.50%\nOrigination Fee: $750.00\n"
        )
        up = client.post(
            "/api/v1/agreements/upload-async",
            files={"file": ("summit_loan.txt", sample_txt, "text/plain")},
            headers=alice,
        )
        assert up.status_code == 202
        job_id = up.json()["job_id"]

        for _ in range(30):
            job = client.get(f"/api/v1/jobs/{job_id}", headers=alice).json()
            if job["status"] == "completed":
                break
            time.sleep(0.1)
        assert job["status"] == "completed"
        aid = job["agreement_id"]
        assert aid is not None

        # 2. Monte Carlo, TILA Compliance & SHAP attribution
        assert client.post(f"/api/v1/agreements/{aid}/monte-carlo", headers=alice).status_code == 200
        assert client.get(f"/api/v1/agreements/{aid}/compliance", headers=alice).status_code == 200
        ml = client.get(f"/api/v1/ml/insights/{aid}", headers=alice).json()
        assert "shap_breakdown" in ml["fair_apr_regression"]
        assert len(ml["fair_apr_regression"]["shap_breakdown"]["contributions"]) >= 3

        # 3. Workspaces & RBAC
        ws_r = client.post("/api/v1/enterprise/workspaces", json={"name": "Risk Team"}, headers=alice)
        assert ws_r.status_code == 201
        ws_id = ws_r.json()["id"]

        # Bob is not admin -> 403
        assert (
            client.post(
                f"/api/v1/enterprise/workspaces/{ws_id}/members",
                json={"email": "alice_ent@example.com", "role": "reviewer"},
                headers=bob,
            ).status_code
            == 403
        )
        # Alice adds Bob as analyst -> 201
        add_r = client.post(
            f"/api/v1/enterprise/workspaces/{ws_id}/members",
            json={"email": "bob_ent@example.com", "role": "analyst"},
            headers=alice,
        )
        assert add_r.status_code == 201
        assert len(client.get("/api/v1/enterprise/workspaces", headers=bob).json()) == 1

        # 4. Signed Webhooks CRUD & HMAC signature check
        wh = client.post(
            "/api/v1/enterprise/webhooks",
            json={"url": "https://example.com/hook"},
            headers=alice,
        )
        assert wh.status_code == 201
        assert sign_payload("abc", b"{}").startswith("sha256=")
        assert client.delete(f"/api/v1/enterprise/webhooks/{wh.json()['id']}", headers=alice).status_code == 204

        # 5. Prometheus metrics endpoint
        met = client.get("/metrics")
        assert met.status_code == 200
        assert "termlens_http_requests_total" in met.text
