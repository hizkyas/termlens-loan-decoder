# ADR 0001: Separate Deterministic Financial Math from LLM Extraction

- **Status:** Accepted
- **Date:** 2026-12-20

## Context
LLMs frequently hallucinate arithmetic, compounding schedules, and IRR/APR calculations, which is unacceptable in consumer and SMB fintech products.

## Decision
All monetary calculations—monthly payments, Regulation Z effective APR via bisection IRR, amortization schedules, Monte Carlo Vasicek rate paths, TILA tolerance checks, and risk scores—execute exclusively in deterministic Python (`app/services/finance_engine.py`). The AI layer (`app/services/ai_provider.py`) is restricted to structured clause extraction and plain-English synthesis, with every extracted field editable via a human-in-the-loop override that immediately recomputes all math and writes an immutable `AuditLog`.

## Consequences
- Zero arithmetic hallucinations even when running with external LLMs.
- 100% reproducible unit tests and deterministic fallback mode with zero API keys.
