"""Dense chunk vector store (pgvector-compatible) for cross-document semantic search."""

from __future__ import annotations

import hashlib
import math
from typing import Any

import numpy as np


def compute_hashed_dense_embedding(text: str, dims: int = 64) -> list[float]:
    """Deterministic L2-normalized dense embedding (feature-hashed n-gram projection).

    Produces fixed-dimension vectors compatible with Postgres pgvector `vector(64)`
    or JSON storage without requiring external embedding API calls.
    """
    vec = np.zeros(dims, dtype=float)
    tokens = text.lower().split()
    for i, tok in enumerate(tokens):
        ngrams = [tok]
        if i + 1 < len(tokens):
            ngrams.append(f"{tok}_{tokens[i + 1]}")
        for ng in ngrams:
            digest = hashlib.blake2b(ng.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % dims
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign

    norm = float(np.linalg.norm(vec))
    if norm > 1e-9:
        vec = vec / norm
    return [round(float(x), 5) for x in vec]


def cosine_sim(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na < 1e-9 or nb < 1e-9:
        return 0.0
    return dot / (na * nb)


def search_corpus_vectors(query: str, chunks: list[Any], top_k: int = 5) -> list[dict[str, Any]]:
    q_vec = compute_hashed_dense_embedding(query)
    scored = []
    for ch in chunks:
        emb = getattr(ch, "embedding_json", None)
        if not emb:
            emb = compute_hashed_dense_embedding(f"{ch.heading} {ch.text}")
        sim = cosine_sim(q_vec, emb)
        if sim > 0.05:
            scored.append(
                {
                    "agreement_id": ch.agreement_id,
                    "page_number": ch.page_number,
                    "heading": ch.heading,
                    "snippet": ch.text[:220],
                    "similarity": round(sim, 4),
                }
            )
    scored.sort(key=lambda r: r["similarity"], reverse=True)
    return scored[:top_k]
