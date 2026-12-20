# ADR 0003: Async Redis Worker Queue with Exponential Backoff and Dead-Letter Queue

- **Status:** Accepted
- **Date:** 2026-12-20

## Context
Multi-page PDF parsing, OCR fallback, and ML inference can exceed synchronous HTTP timeout budgets under concurrent load.

## Decision
Introduce `POST /api/v1/agreements/upload-async` returning `202 Accepted` + `job_id`, streaming progress over SSE (`/api/v1/jobs/{job_id}/events`), backed by Redis state and a standalone worker process (`app/worker.py`) with exponential-backoff retries and a Dead-Letter Queue (`/api/v1/jobs/dlq`). An in-process `ThreadPoolExecutor` fallback keeps zero-config local development seamless.

## Consequences
- API pods remain responsive and scale independently of worker pods via KEDA (`k8s/termlens/templates/keda-scaledobject.yaml`).
