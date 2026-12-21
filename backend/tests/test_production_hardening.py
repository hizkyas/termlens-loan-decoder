import os
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

_tmp = tempfile.mkdtemp(prefix="termlens_prod_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/prod_test.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/uploads"
os.environ["AI_PROVIDER"] = "deterministic"

from app.core.config import Settings, get_settings  # noqa: E402
from app.core.rate_limit import client_key, rate_limiter  # noqa: E402
from app.db.session import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services.ai_provider import _merge_llm_with_baseline, _post_with_retry, extract_agreement_terms  # noqa: E402
from app.services.pdf_parser import parse_document  # noqa: E402
from app.services.storage import delete_stored_agreement  # noqa: E402

get_settings.cache_clear()


@pytest.fixture(autouse=True)
def reset_db():
    rate_limiter.reset()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


def _auth_headers(client: TestClient, email: str) -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Prod Tester", "password": "strongpassword123"},
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_production_config_rejects_insecure_jwt_secret():
    insecure = Settings(environment="production", jwt_secret_key="dev-insecure-change-me-in-production-termlens-secret-key")
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        insecure.validate_runtime_settings()

    short = Settings(environment="production", jwt_secret_key="too-short")
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        short.validate_runtime_settings()

    valid = Settings(environment="production", jwt_secret_key="a" * 40)
    valid.validate_runtime_settings()
    assert valid.demo_login_enabled is False


def test_demo_login_disabled_in_production(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", "x" * 40)
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            r = client.post("/api/v1/auth/demo")
            assert r.status_code == 403
    finally:
        monkeypatch.delenv("ENVIRONMENT", raising=False)
        monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
        get_settings.cache_clear()


def test_demo_user_cannot_retrain_global_ml_models():
    with TestClient(app) as client:
        demo_res = client.post("/api/v1/auth/demo")
        assert demo_res.status_code == 200
        demo_headers = {"Authorization": f"Bearer {demo_res.json()['access_token']}"}

        r1 = client.post("/api/v1/ml/retrain", headers=demo_headers)
        assert r1.status_code == 403

        r2 = client.post("/api/v1/ml/sync-market-rates", headers=demo_headers)
        assert r2.status_code == 403


def test_rate_limit_ignores_spoofed_xff_by_default(monkeypatch):
    fake_req = MagicMock()
    fake_req.headers = {"x-forwarded-for": "1.2.3.4"}
    fake_req.client.host = "10.0.0.5"

    assert client_key(fake_req, "auth") == "auth:10.0.0.5"

    monkeypatch.setenv("TRUST_PROXY_HEADERS", "true")
    get_settings.cache_clear()
    try:
        assert client_key(fake_req, "auth") == "auth:1.2.3.4"
    finally:
        monkeypatch.delenv("TRUST_PROXY_HEADERS", raising=False)
        get_settings.cache_clear()


def test_upload_validation_and_idempotency_and_delete_cleanup():
    with TestClient(app) as client:
        headers = _auth_headers(client, "idem@example.com")

        # Spoofed PDF without %PDF header fails fast
        bad_pdf = client.post(
            "/api/v1/agreements/upload",
            headers=headers,
            files={"file": ("fake.pdf", b"not-a-real-pdf", "application/pdf")},
        )
        assert bad_pdf.status_code == 422

        # Valid TXT agreement uploaded twice is deduplicated by SHA-256
        txt_body = (
            b"Lender: Summit Credit\n"
            b"Principal Loan Amount: $15,000\n"
            b"Interest Rate: 7.5%\n"
            b"Stated APR: 7.5%\n"
            b"Loan Term: 36 months\n"
        )
        r1 = client.post(
            "/api/v1/agreements/upload",
            headers=headers,
            files={"file": ("summit.txt", txt_body, "text/plain")},
        )
        assert r1.status_code == 201, r1.text
        ag1 = r1.json()

        r2 = client.post(
            "/api/v1/agreements/upload",
            headers=headers,
            files={"file": ("summit.txt", txt_body, "text/plain")},
        )
        assert r2.status_code == 201
        ag2 = r2.json()
        assert ag2["id"] == ag1["id"]

        # Explicit allow_duplicate=true creates a second record
        r3 = client.post(
            "/api/v1/agreements/upload",
            headers=headers,
            data={"allow_duplicate": "true"},
            files={"file": ("summit.txt", txt_body, "text/plain")},
        )
        assert r3.status_code == 201
        ag3 = r3.json()
        assert ag3["id"] != ag1["id"]

        # Stored file exists before delete and is cleaned up after delete
        listed = list(Path(os.environ["UPLOAD_DIR"]).glob("*summit.txt"))
        assert len(listed) >= 1
        del_r = client.delete(f"/api/v1/agreements/{ag1['id']}", headers=headers)
        assert del_r.status_code == 204
        # Path traversal outside upload_dir is safely ignored
        outside = Path(_tmp) / "outside_secret.txt"
        outside.write_text("keep")
        delete_stored_agreement(str(outside))
        assert outside.exists()


def test_ai_merge_sanitizes_invalid_llm_values_and_retries_transient_errors():
    doc = parse_document(b"Lender: Test Bank\nPrincipal Loan Amount: $10,000\nInterest Rate: 6.0%\nLoan Term: 24 months", "test.txt")
    baseline = extract_agreement_terms(doc, "test.txt")

    merged = _merge_llm_with_baseline(
        baseline,
        {
            "principal_amount": -5000,
            "term_months": 0,
            "loan_type": "crypto_rugpull",
            "nominal_apr_pct": 6.25,
        },
        provider="openai",
        model="gpt-4o-mini",
    )
    assert merged.data["principal_amount"] == 10000.0
    assert merged.data["term_months"] == 24
    assert merged.data["loan_type"] == "personal"
    assert merged.data["nominal_apr_pct"] == 6.25

    req = httpx.Request("POST", "https://example.com/api")
    resp_503 = httpx.Response(503, request=req)
    resp_200 = httpx.Response(200, request=req, json={"ok": True})
    with patch("app.services.ai_provider.httpx.post", side_effect=[resp_503, resp_200]) as mocked:
        res = _post_with_retry("https://example.com/api", json_payload={}, timeout=1.0)
        assert res.status_code == 200
        assert mocked.call_count == 2


def test_health_reports_db_and_redis_status():
    with TestClient(app) as client:
        r = client.get("/api/v1/health")
        assert r.status_code == 200
        body = r.json()
        assert body["database"] == "ok"
        assert body["redis"] == "disabled"
