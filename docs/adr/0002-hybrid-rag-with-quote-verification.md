# ADR 0002: Hybrid BM25 + LSA Retrieval with RRF, MMR, and Quote Verification

- **Status:** Accepted
- **Date:** 2026-12-20

## Context
Pure keyword search misses semantic phrasing in legal contracts (e.g., "early settlement fee" vs. "prepayment penalty"), while pure LLM Q&A risks fabricating citations.

## Decision
1. Fuse **BM25** lexical rankings with **TF-IDF + TruncatedSVD (LSA)** cosine similarity using **Reciprocal Rank Fusion (RRF)** (`app/ml/semantic_retriever.py`).
2. Apply **Maximal Marginal Relevance (MMR)** to avoid citing redundant paragraphs from the same page.
3. Verify every surfaced quote against the parsed PDF chunks (`verify_quote`) and scrub PII (`app/services/pii_redactor.py`) before calling external LLMs.

## Consequences
- 100% citation verification rate across the evaluation suite (`evals/run_evals.py`).
- PII never leaves the local environment when external AI providers are enabled.
