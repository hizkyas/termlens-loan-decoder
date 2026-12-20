import os
import tempfile

import pytest
from fastapi.testclient import TestClient

# Isolate DB & uploads in temp dir before importing app
_tmp = tempfile.mkdtemp(prefix="termlens_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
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


def _auth_headers(client: TestClient, email: str, name: str = "Test User") -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": name, "password": "strongpassword123"},
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_check():
    with TestClient(app) as client:
        r = client.get("/api/v1/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"


def test_end_to_end_sample_analysis_override_qa_simulate_compare():
    with TestClient(app) as client:
        headers = _auth_headers(client, "alice@example.com", "Alice")

        # 1. Load trap auto loan sample PDF
        r1 = client.post("/api/v1/agreements/sample", json={"sample_id": "auto_loan_trap"}, headers=headers)
        assert r1.status_code == 201, r1.text
        auto = r1.json()
        assert auto["terms"]["principal_amount"] == 28500.0
        assert auto["terms"]["effective_apr_pct"] > 11.0
        assert auto["terms"]["prepayment_penalty_present"] is True
        assert auto["terms"]["balloon_payment_amount"] == 3200.0
        assert auto["risk_grade"] in ("D", "F")
        # Every cited risk flag quote should be verified against the real parsed PDF text
        cited_flags = [f for f in auto["risk_flags"] if f["exact_quote"]]
        assert len(cited_flags) >= 4
        assert all(f["quote_verified"] for f in cited_flags)

        # 2. Load fair personal loan sample PDF
        r2 = client.post("/api/v1/agreements/sample", json={"sample_id": "fair_personal_loan"}, headers=headers)
        assert r2.status_code == 201
        fair = r2.json()
        assert fair["terms"]["prepayment_penalty_present"] is False
        assert fair["risk_score"] < auto["risk_score"]

        # 3. Compare both offers
        cmp_r = client.post(
            "/api/v1/compare",
            json={"agreement_ids": [auto["id"], fair["id"]]},
            headers=headers,
        )
        assert cmp_r.status_code == 200
        cmp_data = cmp_r.json()
        assert cmp_data["lowest_risk_score_id"] == fair["id"]
        assert cmp_data["max_total_cost_savings"] > 0

        # 4. Grounded Q&A
        qa_r = client.post(
            f"/api/v1/agreements/{auto['id']}/qa",
            json={"question": "What is the effective APR and prepayment penalty?"},
            headers=headers,
        )
        assert qa_r.status_code == 200
        qa = qa_r.json()
        assert "effective APR" in qa["assistant_message"]["content"]
        assert len(qa["citations"]) >= 1
        assert qa["citations"][0]["verified"] is True

        # 5. Simulate payoff & save scenario
        sim_r = client.post(
            f"/api/v1/agreements/{auto['id']}/simulate",
            json={"extra_monthly_payment": 200, "save_name": "Payoff Boost"},
            headers=headers,
        )
        assert sim_r.status_code == 200
        sim = sim_r.json()
        assert sim["months_saved"] > 10
        assert sim["saved_scenario"]["name"] == "Payoff Boost"

        # 6. Human-in-the-loop term override recomputes math + writes audit log
        ov_r = client.patch(
            f"/api/v1/agreements/{auto['id']}/terms",
            json={"reason": "Dealer waived origination fee", "origination_fee_amount": 0.0},
            headers=headers,
        )
        assert ov_r.status_code == 200
        updated = ov_r.json()
        assert updated["terms"]["effective_apr_pct"] < auto["terms"]["effective_apr_pct"]
        assert any(log["action"] == "term_override" for log in updated["audit_logs"])

        # 7. Exports
        csv_r = client.get(f"/api/v1/agreements/{auto['id']}/export/amortization.csv", headers=headers)
        assert csv_r.status_code == 200
        assert "remaining_balance" in csv_r.text

        md_r = client.get(f"/api/v1/agreements/{auto['id']}/export/report.md", headers=headers)
        assert md_r.status_code == 200
        assert "# TermLens Audit Report" in md_r.text


def test_access_control_isolates_users():
    with TestClient(app) as client:
        alice = _auth_headers(client, "alice@example.com", "Alice")
        bob = _auth_headers(client, "bob@example.com", "Bob")

        created = client.post("/api/v1/agreements/sample", json={"sample_id": "arm_mortgage"}, headers=alice).json()
        aid = created["id"]

        # Unauthenticated rejected
        assert client.get(f"/api/v1/agreements/{aid}").status_code == 401
        # Bob cannot read, override, or delete Alice's agreement
        assert client.get(f"/api/v1/agreements/{aid}", headers=bob).status_code == 404
        assert client.delete(f"/api/v1/agreements/{aid}", headers=bob).status_code == 404
        assert client.patch(
            f"/api/v1/agreements/{aid}/terms",
            json={"reason": "Unauthorized attempt", "nominal_apr_pct": 1.0},
            headers=bob,
        ).status_code == 404
        # Alice can delete her own agreement
        assert client.delete(f"/api/v1/agreements/{aid}", headers=alice).status_code == 204
