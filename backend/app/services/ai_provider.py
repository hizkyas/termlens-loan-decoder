"""Pluggable AI provider adapter for structured loan term extraction.

Supports:
- Gemini REST API (when GEMINI_API_KEY is set)
- OpenAI REST API (when OPENAI_API_KEY is set)
- Ollama local REST API (when AI_PROVIDER=ollama)
- Deterministic regex/clause-pattern extractor (always available offline & as fallback)

Every extracted field comes with a confidence score and source quote candidate.
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.core.config import get_settings
from app.services.pdf_parser import ParsedDocument, verify_quote
from app.services.pii_redactor import redact_pii

logger = logging.getLogger(__name__)

PROMPT_VERSION = "termlens-extract-v1.1"


@dataclass
class ExtractionResult:
    data: dict[str, Any]
    confidence: dict[str, float] = field(default_factory=dict)
    source_quotes: dict[str, dict[str, Any]] = field(default_factory=dict)
    extraction_method: str = "deterministic"
    model_version: str = "rules-v1.1"
    prompt_version: str = PROMPT_VERSION


def _to_float(raw: str | None) -> float | None:
    if raw is None:
        return None
    cleaned = raw.replace(",", "").replace("$", "").strip()
    try:
        return float(cleaned)
    except ValueError:
        return None


def _sentence_around(text: str, start: int, end: int, max_len: int = 240) -> str:
    left = max(0, text.rfind(".", 0, start) + 1)
    right_dot = text.find(".", end)
    right = right_dot + 1 if right_dot != -1 else min(len(text), end + 120)
    snippet = re.sub(r"\s+", " ", text[left:right]).strip()
    if len(snippet) > max_len:
        snippet = snippet[: max_len - 3].rstrip() + "..."
    return snippet


def _record_quote(
    quotes: dict[str, dict[str, Any]],
    key: str,
    snippet: str,
    doc: ParsedDocument,
) -> None:
    verified, page = verify_quote(snippet, doc.full_text, chunks=doc.chunks)
    quotes[key] = {
        "quote": snippet,
        "page_number": page,
        "verified": verified,
    }


def _extract_deterministic(doc: ParsedDocument, filename: str = "") -> ExtractionResult:
    text = re.sub(r"\[Page \d+\]\s*", "", doc.full_text)
    lower = text.lower()
    confidence: dict[str, float] = {}
    quotes: dict[str, dict[str, Any]] = {}

    data: dict[str, Any] = {
        "title": filename.rsplit(".", 1)[0].replace("_", " ").replace("-", " ").title() or "Loan Agreement",
        "lender_name": "Unknown Lender",
        "loan_type": "personal",
        "currency": "USD",
        "principal_amount": 0.0,
        "nominal_apr_pct": 0.0,
        "stated_apr_pct": None,
        "term_months": 36,
        "monthly_payment_stated": None,
        "origination_fee_amount": 0.0,
        "other_upfront_fees": 0.0,
        "annual_fee": 0.0,
        "late_fee_amount": 0.0,
        "late_fee_pct": 0.0,
        "grace_period_days": None,
        "prepayment_penalty_present": False,
        "prepayment_penalty_pct": 0.0,
        "prepayment_penalty_summary": "",
        "rate_type": "fixed",
        "intro_rate_pct": None,
        "intro_period_months": None,
        "max_rate_cap_pct": None,
        "balloon_payment_amount": 0.0,
        "compounding_frequency": "monthly",
        "has_arbitration_clause": False,
        "has_cross_collateralization": False,
        "has_rate_reset_clause": False,
    }

    # Lender name
    m = re.search(r"Lender:\s*([^\.\n,]{2,80})", text, re.I)
    if m:
        data["lender_name"] = m.group(1).strip()
        confidence["lender_name"] = 0.92
        _record_quote(quotes, "lender_name", _sentence_around(text, m.start(), m.end()), doc)

    # Loan type
    if re.search(r"\bmortgage\b|\b5/1\s*arm\b|\bhome loan\b", lower):
        data["loan_type"] = "mortgage"
    elif re.search(r"\bauto loan\b|\bmotor vehicle\b|\bvehicle financing\b|\bcar loan\b", lower):
        data["loan_type"] = "auto"
    elif re.search(r"\bcredit card\b|\brevolving credit\b", lower):
        data["loan_type"] = "credit_card"
    elif re.search(r"\bstudent loan\b|\beducation loan\b", lower):
        data["loan_type"] = "student"
    elif re.search(r"\bbusiness loan\b|\bcommercial loan\b|\bsba\b", lower):
        data["loan_type"] = "business"
    else:
        data["loan_type"] = "personal"

    # Principal amount
    for pat in (
        r"(?:Principal(?:\s+Loan)?\s+Amount|Loan\s+Amount|Amount\s+Financed)[:\s]+(?:of\s+)?\$?([\d,]+(?:\.\d{1,2})?)",
        r"borrows?\s+(?:the\s+sum\s+of\s+)?\$([\d,]+(?:\.\d{1,2})?)",
    ):
        m = re.search(pat, text, re.I)
        if m:
            val = _to_float(m.group(1))
            if val and val >= 100:
                data["principal_amount"] = val
                confidence["principal_amount"] = 0.95
                _record_quote(quotes, "principal_amount", _sentence_around(text, m.start(), m.end()), doc)
                break

    # Term months (also supports years)
    m = re.search(r"(?:Loan\s+)?Term(?:\s+of)?[:\s]+(\d{1,3})\s*months?", text, re.I)
    if m:
        data["term_months"] = int(m.group(1))
        confidence["term_months"] = 0.95
        _record_quote(quotes, "term_months", _sentence_around(text, m.start(), m.end()), doc)
    else:
        m = re.search(r"(?:Loan\s+)?Term(?:\s+of)?[:\s]+(\d{1,2})\s*years?", text, re.I)
        if m:
            data["term_months"] = int(m.group(1)) * 12
            confidence["term_months"] = 0.9
            _record_quote(quotes, "term_months", _sentence_around(text, m.start(), m.end()), doc)

    # Introductory rate (for ARM / teaser rates)
    m_intro = re.search(
        r"Introductory\s+Interest\s+Rate(?:\s+is)?[:\s]+([\d.]+)\s*%", text, re.I
    )
    if m_intro:
        data["intro_rate_pct"] = _to_float(m_intro.group(1))
        data["rate_type"] = "intro_variable"
        confidence["intro_rate_pct"] = 0.9
        _record_quote(quotes, "intro_rate_pct", _sentence_around(text, m_intro.start(), m_intro.end()), doc)
        m_ip = re.search(r"first\s+(\d{1,3})[\-\s]*months?", text, re.I)
        if m_ip:
            data["intro_period_months"] = int(m_ip.group(1))

    # Nominal interest rate
    for pat in (
        r"(?:Stated\s+)?Interest\s+Rate(?:\s*\([^)]+\))?(?:\s+is)?[:\s]+([\d.]+)\s*%",
        r"Nominal\s+(?:Interest\s+)?Rate[:\s]+([\d.]+)\s*%",
    ):
        m = re.search(pat, text, re.I)
        if m:
            val = _to_float(m.group(1))
            if val is not None:
                data["nominal_apr_pct"] = val
                confidence["nominal_apr_pct"] = 0.93
                _record_quote(quotes, "nominal_apr_pct", _sentence_around(text, m.start(), m.end()), doc)
                break

    # Stated APR
    m = re.search(
        r"(?:Stated|Annual\s+Percentage\s+Rate|Disclosed)\s*APR(?:\s+(?:is|of))?[:\s]+([\d.]+)\s*%|APR(?:\s+(?:is|of))?[:\s]+([\d.]+)\s*%",
        text,
        re.I,
    )
    if m:
        val = _to_float(m.group(1) or m.group(2))
        if val is not None:
            data["stated_apr_pct"] = val
            confidence["stated_apr_pct"] = 0.93
            _record_quote(quotes, "stated_apr_pct", _sentence_around(text, m.start(), m.end()), doc)
            if data["nominal_apr_pct"] == 0.0:
                data["nominal_apr_pct"] = val

    # If intro rate exists and nominal not explicitly set separately, use intro as initial nominal
    if data["nominal_apr_pct"] == 0.0 and data["intro_rate_pct"] is not None:
        data["nominal_apr_pct"] = data["intro_rate_pct"]

    # Monthly payment stated
    m = re.search(
        r"(?:Estimated|Scheduled|Initial)?\s*Monthly(?:\s+Principal\s*&\s*Interest)?\s+Payment[:\s]+\$?([\d,]+(?:\.\d{1,2})?)",
        text,
        re.I,
    )
    if m:
        data["monthly_payment_stated"] = _to_float(m.group(1))
        confidence["monthly_payment_stated"] = 0.9
        _record_quote(quotes, "monthly_payment_stated", _sentence_around(text, m.start(), m.end()), doc)

    # Origination fee
    m = re.search(
        r"(?:Loan\s+)?Origination\s+Fee(?:\s+of)?[:\s]+\$?([\d,]+(?:\.\d{1,2})?)", text, re.I
    )
    if m:
        data["origination_fee_amount"] = _to_float(m.group(1)) or 0.0
        confidence["origination_fee_amount"] = 0.92
        _record_quote(quotes, "origination_fee_amount", _sentence_around(text, m.start(), m.end()), doc)
    else:
        m_pct = re.search(r"Origination\s+Fee(?:\s+of)?[:\s]+([\d.]+)\s*%", text, re.I)
        if m_pct and data["principal_amount"] > 0:
            pct = _to_float(m_pct.group(1)) or 0.0
            data["origination_fee_amount"] = round(data["principal_amount"] * pct / 100.0, 2)
            confidence["origination_fee_amount"] = 0.85
            _record_quote(quotes, "origination_fee_amount", _sentence_around(text, m_pct.start(), m_pct.end()), doc)

    # Other upfront fees (documentation, processing, underwriting, appraisal)
    other_fees = 0.0
    for pat in (
        r"(?:Documentation|Administrative|Processing|Underwriting|Appraisal)(?:\s+and\s+\w+)?\s+Fees?(?:\s+of)?[:\s]+\$?([\d,]+(?:\.\d{1,2})?)",
        r"Application\s+Fee(?:\s+of)?[:\s]+\$?([\d,]+(?:\.\d{1,2})?)",
    ):
        for mm in re.finditer(pat, text, re.I):
            val = _to_float(mm.group(1))
            if val:
                other_fees += val
                if "other_upfront_fees" not in quotes:
                    _record_quote(quotes, "other_upfront_fees", _sentence_around(text, mm.start(), mm.end()), doc)
    if other_fees > 0:
        data["other_upfront_fees"] = round(other_fees, 2)
        confidence["other_upfront_fees"] = 0.85

    # Annual fee
    if not re.search(r"no\s+annual\s+fees?", lower):
        m = re.search(r"Annual\s+Fee(?:\s+of)?[:\s]+\$?([\d,]+(?:\.\d{1,2})?)", text, re.I)
        if m:
            data["annual_fee"] = _to_float(m.group(1)) or 0.0
            confidence["annual_fee"] = 0.88
            _record_quote(quotes, "annual_fee", _sentence_around(text, m.start(), m.end()), doc)

    # Grace period
    m = re.search(r"Grace\s+Period(?:\s+of)?[:\s]+(\d{1,2})\s*days?", text, re.I)
    if m:
        data["grace_period_days"] = int(m.group(1))
        confidence["grace_period_days"] = 0.92
        _record_quote(quotes, "grace_period_days", _sentence_around(text, m.start(), m.end()), doc)

    # Late fee
    m_late = re.search(r"Late\s+Fee(?:\s+of)?[:\s]+([^\n\.]{1,90})", text, re.I)
    if m_late:
        clause = m_late.group(1)
        m_amt = re.search(r"\$([\d,]+(?:\.\d{1,2})?)", clause)
        m_pct = re.search(r"([\d.]+)\s*%", clause)
        if m_amt:
            data["late_fee_amount"] = _to_float(m_amt.group(1)) or 0.0
        if m_pct:
            data["late_fee_pct"] = _to_float(m_pct.group(1)) or 0.0
        confidence["late_fee"] = 0.88
        _record_quote(quotes, "late_fee", _sentence_around(text, m_late.start(), m_late.end()), doc)

    # Prepayment penalty (distinguish "no prepayment penalty" carefully!)
    no_prepay = re.search(r"no\s+prepayment\s+penalt|without\s+(?:any\s+)?prepayment\s+penalt", lower)
    if no_prepay:
        data["prepayment_penalty_present"] = False
        data["prepayment_penalty_summary"] = "No prepayment penalty."
        confidence["prepayment_penalty"] = 0.94
        _record_quote(quotes, "prepayment_penalty", _sentence_around(text, no_prepay.start(), no_prepay.end()), doc)
    else:
        m_pp = re.search(r"Prepayment\s+Penalty[^\.]{0,200}\.", text, re.I)
        if m_pp:
            sentence = m_pp.group(0).strip()
            data["prepayment_penalty_present"] = True
            data["prepayment_penalty_summary"] = sentence
            m_pct = re.search(r"([\d.]+)\s*%", sentence)
            if m_pct:
                data["prepayment_penalty_pct"] = _to_float(m_pct.group(1)) or 0.0
            confidence["prepayment_penalty"] = 0.9
            _record_quote(quotes, "prepayment_penalty", sentence, doc)

    # Balloon payment
    m_b = re.search(r"Balloon\s+Payment(?:\s+of)?[:\s]+\$?([\d,]+(?:\.\d{1,2})?)", text, re.I)
    if m_b:
        data["balloon_payment_amount"] = _to_float(m_b.group(1)) or 0.0
        confidence["balloon_payment_amount"] = 0.94
        _record_quote(quotes, "balloon_payment_amount", _sentence_around(text, m_b.start(), m_b.end()), doc)

    # Variable / ARM rate reset
    m_reset = re.search(
        r"(adjustable[\-\s]rate|rate\s+may\s+reset|variable\s+rate|rate\s+reset|5/1\s*arm)",
        text,
        re.I,
    )
    if m_reset:
        data["has_rate_reset_clause"] = True
        if data["rate_type"] == "fixed":
            data["rate_type"] = "intro_variable" if data["intro_rate_pct"] else "variable"
        _record_quote(quotes, "rate_reset", _sentence_around(text, m_reset.start(), m_reset.end()), doc)
        m_cap = re.search(r"(?:lifetime\s+)?maximum\s+rate\s+cap(?:\s+of)?[:\s]+([\d.]+)\s*%", text, re.I)
        if m_cap:
            data["max_rate_cap_pct"] = _to_float(m_cap.group(1))

    # Mandatory arbitration (avoid false positives like "does not require mandatory binding arbitration")
    neg_arb = re.search(r"does\s+not\s+require\s+(?:mandatory\s+)?(?:binding\s+)?arbitration", lower)
    m_arb = re.search(r"(mandatory\s+arbitration|binding\s+arbitration|waives\s+the\s+right\s+to\s+participate\s+in\s+any\s+class\s+action)", text, re.I)
    if m_arb and not neg_arb:
        data["has_arbitration_clause"] = True
        _record_quote(quotes, "arbitration", _sentence_around(text, m_arb.start(), m_arb.end()), doc)

    # Cross-collateralization
    m_cc = re.search(r"cross[\-\s]collateraliz\w*", text, re.I)
    if m_cc:
        data["has_cross_collateralization"] = True
        _record_quote(quotes, "cross_collateralization", _sentence_around(text, m_cc.start(), m_cc.end()), doc)

    # Compounding
    if re.search(r"compounded\s+daily|daily\s+periodic\s+rate", lower):
        data["compounding_frequency"] = "daily"
    else:
        data["compounding_frequency"] = "monthly"

    return ExtractionResult(
        data=data,
        confidence=confidence,
        source_quotes=quotes,
        extraction_method="deterministic",
        model_version="rules-v1.1",
    )


_LLM_SCHEMA_PROMPT = """You are a financial agreement analyzer. Extract ONLY facts explicitly stated in the document below.
Return strictly valid JSON with these keys (use null if absent):
{
  "lender_name": string,
  "loan_type": "mortgage"|"auto"|"personal"|"credit_card"|"business"|"student"|"other",
  "principal_amount": number,
  "nominal_apr_pct": number,
  "stated_apr_pct": number|null,
  "term_months": integer,
  "monthly_payment_stated": number|null,
  "origination_fee_amount": number,
  "other_upfront_fees": number,
  "annual_fee": number,
  "late_fee_amount": number,
  "late_fee_pct": number,
  "grace_period_days": integer|null,
  "prepayment_penalty_present": boolean,
  "prepayment_penalty_pct": number,
  "prepayment_penalty_summary": string,
  "rate_type": "fixed"|"variable"|"intro_variable",
  "intro_rate_pct": number|null,
  "intro_period_months": integer|null,
  "max_rate_cap_pct": number|null,
  "balloon_payment_amount": number,
  "has_arbitration_clause": boolean,
  "has_cross_collateralization": boolean,
  "has_rate_reset_clause": boolean
}
Do NOT invent numbers. Agreement text:
"""


def _parse_json_object(raw: str) -> dict[str, Any]:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.S).strip()
    start = raw.find("{")
    end = raw.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("LLM response did not contain a JSON object.")
    return json.loads(raw[start : end + 1])


_VALID_LOAN_TYPES = {"mortgage", "auto", "personal", "credit_card", "business", "student", "other"}
_VALID_RATE_TYPES = {"fixed", "variable", "intro_variable"}
_NON_NEGATIVE_NUMERIC_FIELDS = {
    "principal_amount",
    "nominal_apr_pct",
    "stated_apr_pct",
    "origination_fee_amount",
    "other_upfront_fees",
    "annual_fee",
    "late_fee_amount",
    "late_fee_pct",
    "prepayment_penalty_pct",
    "intro_rate_pct",
    "max_rate_cap_pct",
    "balloon_payment_amount",
}


def _merge_llm_with_baseline(
    baseline: ExtractionResult,
    llm_data: dict[str, Any],
    provider: str,
    model: str,
) -> ExtractionResult:
    merged = dict(baseline.data)
    confidence = dict(baseline.confidence)
    for key, val in llm_data.items():
        if key not in merged or val is None:
            continue
        if key == "loan_type" and (not isinstance(val, str) or val.strip() not in _VALID_LOAN_TYPES):
            continue
        if key == "rate_type" and (not isinstance(val, str) or val.strip() not in _VALID_RATE_TYPES):
            continue
        if key == "term_months":
            if not isinstance(val, (int, float)) or isinstance(val, bool) or int(val) < 1 or int(val) > 600:
                continue
            merged[key] = int(val)
            confidence[key] = max(confidence.get(key, 0.7), 0.88)
            continue
        if key in _NON_NEGATIVE_NUMERIC_FIELDS:
            if not isinstance(val, (int, float)) or isinstance(val, bool) or float(val) < 0:
                continue
        if isinstance(merged[key], bool) and isinstance(val, bool):
            merged[key] = val
            confidence[key] = max(confidence.get(key, 0.7), 0.86)
        elif isinstance(merged[key], (int, float)) and isinstance(val, (int, float)) and not isinstance(val, bool):
            if val > 0 or merged[key] == 0:
                merged[key] = val
                confidence[key] = max(confidence.get(key, 0.7), 0.88)
        elif isinstance(val, str) and val.strip():
            merged[key] = val.strip()
            confidence[key] = max(confidence.get(key, 0.7), 0.86)
    return ExtractionResult(
        data=merged,
        confidence=confidence,
        source_quotes=baseline.source_quotes,
        extraction_method=provider,
        model_version=model,
    )


def _post_with_retry(
    url: str,
    *,
    json_payload: dict[str, Any],
    timeout: float,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    max_attempts: int = 2,
) -> httpx.Response:
    """Bounded retry on transient network/5xx/429 responses."""
    retry_statuses = {429, 500, 502, 503, 504}
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            resp = httpx.post(url, params=params, headers=headers, json=json_payload, timeout=timeout)
            if resp.status_code in retry_statuses and attempt < max_attempts:
                time.sleep(0.4 * attempt)
                continue
            resp.raise_for_status()
            return resp
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            last_exc = exc
            if attempt < max_attempts:
                time.sleep(0.4 * attempt)
                continue
            raise
    assert last_exc is not None
    raise last_exc


def _call_gemini(prompt: str, api_key: str, model: str, timeout: float, json_mode: bool = True) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    gen_config: dict[str, Any] = {"temperature": 0.0}
    if json_mode:
        gen_config["responseMimeType"] = "application/json"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": gen_config,
    }
    resp = _post_with_retry(url, params={"key": api_key}, json_payload=payload, timeout=timeout)
    return resp.json()["candidates"][0]["content"]["parts"][0]["text"]


def _call_openai(prompt: str, api_key: str, model: str, timeout: float, json_mode: bool = True) -> str:
    url = "https://api.openai.com/v1/chat/completions"
    payload: dict[str, Any] = {
        "model": model,
        "temperature": 0.0,
        "messages": [{"role": "user", "content": prompt}],
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    headers = {"Authorization": f"Bearer {api_key}"}
    resp = _post_with_retry(url, headers=headers, json_payload=payload, timeout=timeout)
    return resp.json()["choices"][0]["message"]["content"]


def _call_ollama(prompt: str, base_url: str, model: str, timeout: float, json_mode: bool = True) -> str:
    url = f"{base_url.rstrip('/')}/api/generate"
    payload: dict[str, Any] = {"model": model, "prompt": prompt, "stream": False}
    if json_mode:
        payload["format"] = "json"
    resp = _post_with_retry(url, json_payload=payload, timeout=timeout)
    return resp.json()["response"]


def extract_agreement_terms(doc: ParsedDocument, filename: str = "") -> ExtractionResult:
    """Extract structured terms using configured AI provider with safe deterministic fallback."""
    settings = get_settings()
    baseline = _extract_deterministic(doc, filename=filename)

    provider = settings.ai_provider.lower()
    if provider == "deterministic":
        return baseline

    prompt = _LLM_SCHEMA_PROMPT + redact_pii(doc.full_text[:18000]).sanitized_text
    try:
        if provider in ("gemini", "auto") and settings.gemini_api_key:
            raw = _call_gemini(prompt, settings.gemini_api_key, settings.gemini_model, settings.ai_timeout_seconds)
            return _merge_llm_with_baseline(baseline, _parse_json_object(raw), "gemini", settings.gemini_model)
        if provider in ("openai", "auto") and settings.openai_api_key:
            raw = _call_openai(prompt, settings.openai_api_key, settings.openai_model, settings.ai_timeout_seconds)
            return _merge_llm_with_baseline(baseline, _parse_json_object(raw), "openai", settings.openai_model)
        if provider == "ollama":
            raw = _call_ollama(prompt, settings.ollama_base_url, settings.ollama_model, settings.ai_timeout_seconds)
            return _merge_llm_with_baseline(baseline, _parse_json_object(raw), "ollama", settings.ollama_model)
    except Exception as exc:
        logger.warning("LLM extraction failed (%s); falling back to deterministic extractor: %s", provider, exc)

    return baseline
