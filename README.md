# TermLens — Loan, Mortgage & Credit Agreement Decoder

[![CI](https://github.com/hizkyas/termlens-loan-decoder/actions/workflows/ci.yml/badge.svg)](https://github.com/hizkyas/termlens-loan-decoder/actions/workflows/ci.yml)
[![CD](https://github.com/hizkyas/termlens-loan-decoder/actions/workflows/cd.yml/badge.svg)](https://github.com/hizkyas/termlens-loan-decoder/actions/workflows/cd.yml)

TermLens is a full-stack fintech + AI web application that helps borrowers and analysts **decode loan, mortgage, and credit agreements before signing**. It separates deterministic financial math from AI extraction, verifies every cited quote directly against the parsed PDF text, and gives users interactive payoff/refinance simulations and side-by-side comparisons.

## Key Features

- **True Effective APR Engine (Deterministic IRR):** Calculates monthly payments, full amortization schedules, fee-adjusted effective APR (Regulation Z style IRR via bisection), APR discrepancy vs. lender's stated rate, balloon payment handling, and refinance break-even months.
- **PDF Ingestion & Clause-Aware Chunking:** Extracts text page-by-page (`pypdf`), splits on headings/paragraphs with exact page numbers and SHA-256 content fingerprints, and runs **citation verification** on every extracted quote.
- **Fine-Print Risk Scoring (Grade A–F):** Flags APR discrepancies, high origination fees, additional closing fees, prepayment penalties, balloon payments, ARM/variable rate resets, steep late fees/short grace periods, mandatory arbitration, and cross-collateralization—each linked to its exact verified clause quote and page.
- **Pluggable AI Layer:** Supports **Gemini**, **OpenAI**, and **Ollama** (local) via environment variables, plus a robust **deterministic offline fallback** so every demo and test works without API keys.
- **Interactive Payoff & Refinance Simulator:** Real-time Recharts balance trajectories with sliders for extra monthly payments, lump sums, prepayment penalty estimates, refinance break-even testing, saved scenarios, and CSV amortization export.
- **Cited Q&A (Hybrid RAG):** Fuses **BM25** lexical ranking with **TF-IDF + TruncatedSVD (LSA)** semantic cosine similarity via **Reciprocal Rank Fusion (RRF)**, plus deterministic math answers and inline `[Page X]` verified citations.
- **Full ML Suite & Model Lab (`/ml-lab`):**
  - **Supervised Multi-Class NLP Classifier:** Compares `LogisticRegression`, `ComplementNB`, and `Calibrated LinearSVC` via 5-fold `StratifiedKFold` CV across 8 risk classes with confusion matrix, macro ROC-AUC, and per-clause n-gram explainability.
  - **Fair Market APR Regression:** Compares `Ridge`, `RandomForestRegressor`, and `GradientBoostingRegressor` (5-fold CV, MAE/RMSE/R²) to flag overpriced offers vs. comparable loans (trained on a clearly labeled synthetic benchmark dataset, `n=1200`).
  - **Unsupervised Anomaly Detection (`IsolationForest`):** Detects predatory/statistically unusual fee + rate + term combinations and reports per-feature market percentile ranks.
  - **Market Peer Clustering (`K-Means` + `PCA`):** Evaluates `k=3..6` via Silhouette & Davies-Bouldin scores and plots your agreement against peer clusters in 2D PCA space.
  - **MLOps & Monitoring:** Versioned model bundle with SHA-256 checksums, `model_card.json`, Population Stability Index (**PSI**) data drift monitor, one-click retraining endpoint, Alembic migrations, Ruff linting, pytest coverage, and GitHub Actions **CI + CD** (GHCR image publishing).
- **Side-by-Side Comparison:** Compare 2–4 loan offers with normalized effective APR, stacked Principal/Interest/Fees chart, winner highlights, and total-cost savings recommendation.
- **Human-in-the-Loop Audit Trail:** Override any extracted term with a reason; TermLens immediately recomputes every metric and risk flag and appends an immutable audit log entry.
- **Security & Production Hygiene:** Per-user isolated accounts with `scrypt` salted password hashing, JWT bearer auth, sliding-window rate limiting, strict ownership checks, request-ID structured JSON logging, security headers, non-root Docker images, and GitHub Actions CI.

## Architecture

```mermaid
flowchart LR
    U[Browser / Next.js App Router] -->|REST + JWT| A[FastAPI Backend]
    A --> P[PDF Parser & Clause Chunker]
    P --> X[Pluggable AI Extractor\nGemini / OpenAI / Ollama / Rules]
    X --> V[Quote Verifier]
    V --> M[Deterministic Finance Engine\nIRR / Amortization / Risk Score]
    M --> D[(PostgreSQL / SQLite)]
    A --> Q[BM25 RAG Q&A]
    Q --> D
```

## Project Structure

```
termlens/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI routes & auth dependencies
│   │   ├── core/           # Config, scrypt/JWT security, JSON logging, rate limiter
│   │   ├── db/             # SQLAlchemy 2.0 models & session setup
│   │   ├── schemas/        # Pydantic v2 request/response contracts
│   │   ├── services/       # finance_engine, pdf_parser, ai_provider, risk_analyzer, rag_qa, pipeline, sample_agreements
│   │   └── main.py         # App factory, CORS, middleware, error handlers
│   ├── evals/              # Automated extraction & citation verification eval suite
│   ├── tests/              # Unit & end-to-end API integration tests
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── app/            # Landing, Auth, Dashboard, Agreement Detail, Compare pages
│   │   ├── components/     # Navbar, PayoffSimulator (Recharts), AgreementQA
│   │   └── lib/            # Typed API client, formatters, interfaces
│   └── Dockerfile
├── .github/workflows/ci.yml
├── docker-compose.yml
└── .env.example
```

## Quick Start (Local Development)

### 1. Backend (FastAPI)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt email-validator
uvicorn app.main:app --reload --port 8000
```

Interactive OpenAPI docs: `http://localhost:8000/docs`

### 2. Frontend (Next.js)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`, create an account, and click any of the **Sample PDFs** (*Apex Auto Finance*, *Harborview 5/1 ARM Mortgage*, or *Civic Credit Union Personal Loan*) to explore the full analysis pipeline immediately—or upload your own PDF.

## Quick Start (Docker Compose with PostgreSQL)

```bash
cp .env.example .env
# Edit JWT_SECRET_KEY and POSTGRES_PASSWORD in .env (and optionally GEMINI_API_KEY / OPENAI_API_KEY)
docker compose up --build
```

- Frontend: `http://localhost:3000`
- Backend API: `http://localhost:8000/docs`

## Tests & Evaluation Suite

```bash
cd backend
source .venv/bin/activate
pytest -v
python -m evals.run_evals
```

Frontend typecheck & production build:

```bash
cd frontend
npm run typecheck
npm run build
```

## Disclaimer

TermLens provides educational financial analysis and document inspection—not legal or certified financial advice. Always verify contract terms with a qualified professional before signing.

## Production Configuration & Operational Notes

- **Startup Secret Validation:** When `ENVIRONMENT=production`, the API refuses to start if `JWT_SECRET_KEY` is still a placeholder or shorter than 32 characters.
- **Demo Account Gating:** `POST /api/v1/auth/demo` is disabled by default when `ENVIRONMENT=production` (override with `ENABLE_DEMO_LOGIN=true`). Demo accounts cannot trigger global ML retraining (`POST /api/v1/ml/retrain` or `/sync-market-rates`).
- **Rate Limiting & Proxy Headers:** The sliding-window rate limiter ignores `X-Forwarded-For` unless `TRUST_PROXY_HEADERS=true`. Note: the built-in limiter and async `ThreadPoolExecutor` job queue are per-process; multi-replica deployments should front with an external rate limiter (e.g. Redis/API gateway).
- **Upload Idempotency & Storage Cleanup:** Uploads validate `.pdf` magic bytes (`%PDF`) and deduplicate by `(user_id, file_sha256)` unless `allow_duplicate=true` is passed. Deleting an agreement (`DELETE /api/v1/agreements/{id}`) also removes its stored blob from local disk or S3/MinIO.
- **AI Provider Resilience:** External LLM calls (`gemini`, `openai`, `ollama`) use bounded timeouts and 1 transient retry before falling back to the deterministic rules extractor, and sanitize out-of-range numeric/enum outputs.
- **Synthetic Data Notice:** The ML Lab regression/anomaly/clustering models and the 3 sample PDFs are synthetic benchmarks for demonstration and testing, not calibrated against live lender portfolios.

## Scale & Production Architecture

- **Dedicated Worker + Dead-Letter Queue (`backend/app/worker.py`):** Redis-backed background worker with exponential-backoff retries and `/api/v1/jobs/dlq` inspection.
- **PgBouncer + `pgvector` Ready (`backend/alembic/versions/0001_pgvector_enterprise.py`):** Transaction pooling (`docker-compose.yml`) and 64-d L2-normalized chunk embeddings (`backend/app/ml/vector_store.py`).
- **Live Market Benchmarks (`backend/app/ml/market_feed.py`):** FRED API feed (30Y Mortgage, Auto, Personal, SOFR) with offline fallback and `/api/v1/ml/sync-market-rates`.
- **Kubernetes Helm + HPA + KEDA (`k8s/termlens/`):** CPU-based backend HPA and Redis-queue-depth KEDA autoscaler (`1 → 10` workers).
- **Cloud Blueprints & Load Tests:** One-click [Render Blueprint](render.yaml), [Vercel config](frontend/vercel.json), Prometheus + Grafana ([grafana-dashboard.json](observability/grafana-dashboard.json)), and `k6` load test ([k6_smoke.js](loadtests/k6_smoke.js)).
- **Security & Architecture Docs:** GitHub CodeQL SAST ([codeql.yml](.github/workflows/codeql.yml)), Dependabot ([dependabot.yml](.github/dependabot.yml)), and Architecture Decision Records ([`docs/adr/`](docs/adr/)).
- **1-Click Sandbox Demo & Negotiation:** `POST /api/v1/auth/demo` provisions a pre-seeded demo workspace, and `POST /api/v1/agreements/{id}/counter-offer` generates a data-backed lender negotiation letter.
