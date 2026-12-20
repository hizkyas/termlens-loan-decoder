"""Grounded RAG Q&A over loan agreement chunks with strict citation verification."""

from __future__ import annotations

import logging
import math
import re
from collections import Counter
from typing import Any

from app.core.config import get_settings
from app.ml.semantic_retriever import mmr_rerank_chunks, reciprocal_rank_fusion, semantic_rank_chunks
from app.services.ai_provider import _call_gemini, _call_ollama, _call_openai
from app.services.pdf_parser import verify_quote
from app.services.pii_redactor import redact_pii

logger = logging.getLogger(__name__)

_STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "what", "when", "where",
    "does", "will", "have", "has", "are", "was", "were", "can", "could", "would",
    "should", "about", "into", "your", "loan", "much", "many", "there", "their",
    "any", "all", "how", "is", "it", "in", "on", "of", "to", "a", "an", "or", "by",
}


def _tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9%$]+", text.lower()) if len(t) > 1 and t not in _STOPWORDS]


def retrieve_top_chunks(question: str, chunks: list, top_k: int = 3) -> list[dict[str, Any]]:
    """BM25-inspired lexical retrieval over document chunks."""
    if not chunks:
        return []
    q_tokens = _tokenize(question)
    if not q_tokens:
        return []

    doc_tokens_list = [_tokenize(c.text + " " + c.heading) for c in chunks]
    avg_len = sum(len(dt) for dt in doc_tokens_list) / max(len(doc_tokens_list), 1)
    n_docs = len(doc_tokens_list)
    df: Counter[str] = Counter()
    for dt in doc_tokens_list:
        for t in set(dt):
            df[t] += 1

    k1 = 1.5
    b = 0.75
    scored: list[tuple[float, Any]] = []
    for chunk, dt in zip(chunks, doc_tokens_list):
        tf = Counter(dt)
        doc_len = max(len(dt), 1)
        score = 0.0
        for qt in q_tokens:
            if qt not in tf:
                continue
            idf = math.log((n_docs - df[qt] + 0.5) / (df[qt] + 0.5) + 1.0)
            freq = tf[qt]
            denom = freq + k1 * (1.0 - b + b * (doc_len / max(avg_len, 1.0)))
            score += idf * (freq * (k1 + 1.0)) / denom
        if score > 0:
            scored.append((score, chunk))

    scored.sort(key=lambda x: x[0], reverse=True)
    # Hybrid Retrieval: fuse BM25 lexical ranking with TF-IDF/LSA semantic cosine similarity via RRF
    pos_map = {id(c): idx for idx, c in enumerate(chunks)}
    lexical_order = [pos_map[id(ch)] for _, ch in scored]
    bm25_scores = {pos_map[id(ch)]: sc for sc, ch in scored}
    semantic_ranked = semantic_rank_chunks(question, chunks, top_k=max(top_k * 2, 5))
    semantic_order = [idx for idx, _ in semantic_ranked]
    semantic_scores = dict(semantic_ranked)

    fused = reciprocal_rank_fusion(lexical_order, semantic_order)
    reranked = mmr_rerank_chunks(fused, chunks, top_k=top_k)
    results: list[dict[str, Any]] = []
    for pos_idx, rrf_score in reranked:
        chunk = chunks[pos_idx]
        # Pick the most relevant sentence as the concise quote
        sentences = re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", chunk.text).strip())
        best_sent = max(
            sentences,
            key=lambda s: sum(1 for qt in q_tokens if qt in s.lower()),
            default=chunk.text[:220],
        )
        results.append(
            {
                "page_number": chunk.page_number,
                "chunk_index": chunk.chunk_index,
                "heading": chunk.heading,
                "quote": best_sent[:280],
                "verified": True,
                "score": round(float(bm25_scores.get(pos_idx, 0.0) + semantic_scores.get(pos_idx, 0.0) + rrf_score), 3),
                "full_chunk": chunk.text,
            }
        )
    return results


def _deterministic_math_answer(question: str, terms: Any | None) -> str | None:
    if terms is None:
        return None
    ql = question.lower()
    if any(k in ql for k in ("effective apr", "true apr", "real apr", "actual apr")):
        return (
            f"Based on deterministic IRR math over the disclosed cash flows, the **effective APR is "
            f"{terms.effective_apr_pct:.2f}%** (compared to the stated/nominal rate of "
            f"{(terms.stated_apr_pct if terms.stated_apr_pct is not None else terms.nominal_apr_pct):.2f}%, "
            f"a {terms.apr_discrepancy_pct:+.2f}% gap due to ${terms.origination_fee_amount + terms.other_upfront_fees:,.2f} "
            f"in upfront fees)."
        )
    if any(k in ql for k in ("total cost", "total interest", "how much will i pay")):
        return (
            f"Deterministic calculation: **${terms.monthly_payment_computed:,.2f}/month** over "
            f"{terms.term_months} months equals **${terms.total_interest_computed:,.2f} in total interest**, "
            f"**${terms.total_fees_computed:,.2f} in fees**, and **${terms.total_cost_computed:,.2f} total cost**."
        )
    return None


def answer_agreement_question(
    question: str,
    full_text: str,
    chunks: list,
    terms: Any | None = None,
) -> tuple[str, list[dict[str, Any]], str]:
    """Answer user question strictly grounded in document chunks + deterministic math."""
    settings = get_settings()
    retrieved = retrieve_top_chunks(question, chunks, top_k=3)
    citations = [
        {
            "page_number": r["page_number"],
            "chunk_index": r["chunk_index"],
            "heading": r["heading"],
            "quote": r["quote"],
            "verified": verify_quote(r["quote"], full_text, chunks=chunks)[0],
            "score": r["score"],
        }
        for r in retrieved
    ]

    math_note = _deterministic_math_answer(question, terms)

    if not retrieved and not math_note:
        return (
            "I could not find a clause in this agreement that directly answers your question. "
            "Try asking about interest rates, APR, origination fees, prepayment penalties, balloon payments, late fees, or arbitration.",
            [],
            "retrieval-guardrail",
        )

    # Attempt LLM synthesis when explicitly configured
    if settings.ai_provider.lower() != "deterministic" and (
        settings.gemini_api_key or settings.openai_api_key or settings.ai_provider.lower() == "ollama"
    ):
        context_block = "\n\n".join(
            f"[Page {r['page_number']} — {r['heading']}]\n{redact_pii(r['full_chunk']).sanitized_text}"
            for r in retrieved
        )
        prompt = (
            "You are TermLens, a precise financial agreement assistant. Answer the question using ONLY "
            "the provided clauses and verified math facts. Cite page numbers inline as [Page X]. "
            "If the text doesn't say, state that clearly.\n\n"
            f"Verified Math: {math_note or 'N/A'}\n\n"
            f"Clauses:\n{context_block}\n\n"
            f"Question: {question}\nAnswer concisely:"
        )
        try:
            if settings.ai_provider.lower() in ("gemini", "auto") and settings.gemini_api_key:
                ans = _call_gemini(prompt, settings.gemini_api_key, settings.gemini_model, settings.ai_timeout_seconds, json_mode=False)
                return ans.strip(), citations, "gemini"
            if settings.ai_provider.lower() in ("openai", "auto") and settings.openai_api_key:
                ans = _call_openai(prompt, settings.openai_api_key, settings.openai_model, settings.ai_timeout_seconds, json_mode=False)
                return ans.strip(), citations, "openai"
            if settings.ai_provider.lower() == "ollama":
                ans = _call_ollama(prompt, settings.ollama_base_url, settings.ollama_model, settings.ai_timeout_seconds, json_mode=False)
                return ans.strip(), citations, "ollama"
        except Exception as exc:
            logger.warning("Q&A LLM call failed, falling back to cited retrieval answer: %s", exc)

    # Grounded deterministic answer with exact quotes
    parts: list[str] = []
    if math_note:
        parts.append(math_note)
    if retrieved:
        parts.append(f"From the agreement ([Page {retrieved[0]['page_number']}], {retrieved[0]['heading']}):")
        for r in retrieved[:2]:
            parts.append(f'- [Page {r["page_number"]}] "{r["quote"]}"')
    return "\n\n".join(parts), citations, "retrieval-grounded"
