"""Hybrid semantic + lexical retrieval using TF-IDF/LSA cosine similarity & RRF."""

from __future__ import annotations

import re

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def semantic_rank_chunks(question: str, chunks: list, top_k: int = 5) -> list[tuple[int, float]]:
    """Return list of (chunk_position_index, cosine_similarity) using TF-IDF + optional LSA."""
    if not chunks or not question.strip():
        return []

    corpus = [re.sub(r"\s+", " ", f"{c.heading}. {c.text}") for c in chunks]
    vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english")
    try:
        mat = vec.fit_transform(corpus + [question])
    except ValueError:
        return []

    doc_mat = mat[:-1]
    q_vec = mat[-1]

    # Use TruncatedSVD (Latent Semantic Analysis) when enough docs & features exist
    n_docs, n_feats = doc_mat.shape
    if n_docs >= 4 and n_feats >= 12:
        n_comp = min(8, n_docs - 1, n_feats - 1)
        svd = TruncatedSVD(n_components=n_comp, random_state=42)
        doc_emb = svd.fit_transform(doc_mat)
        q_emb = svd.transform(q_vec)
        sims = cosine_similarity(q_emb, doc_emb)[0]
    else:
        sims = cosine_similarity(q_vec, doc_mat)[0]

    order = np.argsort(sims)[::-1][:top_k]
    return [(int(i), float(sims[i])) for i in order if float(sims[i]) > 0.05]


def reciprocal_rank_fusion(
    lexical_order: list[int],
    semantic_order: list[int],
    k: int = 60,
) -> list[tuple[int, float]]:
    """Combine lexical (BM25) and semantic (TF-IDF/LSA) rankings via RRF."""
    scores: dict[int, float] = {}
    for rank, idx in enumerate(lexical_order):
        scores[idx] = scores.get(idx, 0.0) + 1.0 / (k + rank + 1)
    for rank, idx in enumerate(semantic_order):
        scores[idx] = scores.get(idx, 0.0) + 1.0 / (k + rank + 1)
    fused = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    return [(idx, round(score, 4)) for idx, score in fused]
