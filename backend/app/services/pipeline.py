"""End-to-end agreement ingestion and analysis pipeline."""

from __future__ import annotations

import hashlib
import os
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Agreement, AgreementTerms, AuditLog, DocumentChunk, RiskFlag, User
from app.ml.vector_store import compute_hashed_dense_embedding
from app.services.ai_provider import extract_agreement_terms
from app.services.finance_engine import compute_loan_metrics, compute_risk_score
from app.services.pdf_parser import parse_document
from app.services.risk_analyzer import build_plain_english_summary, evaluate_risk_flags
from app.services.storage import delete_stored_agreement, store_agreement_bytes
from app.services.webhooks import dispatch_webhook_event


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._\-]+", "_", os.path.basename(name))
    return cleaned[:120] or "agreement.pdf"


def ingest_and_analyze_agreement(
    db: Session,
    user: User,
    content: bytes,
    filename: str,
    title_override: str | None = None,
    lender_override: str | None = None,
    is_sample: bool = False,
    allow_duplicate: bool = False,
) -> Agreement:
    content_sha256 = hashlib.sha256(content).hexdigest()
    if not allow_duplicate:
        existing = db.scalar(
            select(Agreement)
            .where(Agreement.user_id == user.id, Agreement.file_sha256 == content_sha256)
            .order_by(Agreement.created_at.desc())
        )
        if existing is not None:
            return existing

    doc = parse_document(content, filename)
    extraction = extract_agreement_terms(doc, filename=filename)
    data = extraction.data

    title = (title_override or data.get("title") or "Loan Agreement").strip()[:200]
    lender = (lender_override or data.get("lender_name") or "Unknown Lender").strip()[:160]

    metrics = compute_loan_metrics(
        principal=float(data.get("principal_amount") or 0.0),
        nominal_apr_pct=float(data.get("nominal_apr_pct") or 0.0),
        term_months=int(data.get("term_months") or 36),
        origination_fee_amount=float(data.get("origination_fee_amount") or 0.0),
        other_upfront_fees=float(data.get("other_upfront_fees") or 0.0),
        annual_fee=float(data.get("annual_fee") or 0.0),
        stated_apr_pct=data.get("stated_apr_pct"),
        balloon_payment_amount=float(data.get("balloon_payment_amount") or 0.0),
    )

    flags = evaluate_risk_flags(data, metrics, extraction.source_quotes)
    risk_score, risk_grade = compute_risk_score(flags)
    summary = build_plain_english_summary(title, data, metrics, flags)

    # Persist uploaded file via pluggable storage (S3/MinIO or local disk)
    safe_name = _safe_filename(filename)
    stored_path = store_agreement_bytes(f"{doc.sha256[:16]}_{safe_name}", content)

    agreement = Agreement(
        user_id=user.id,
        title=title,
        lender_name=lender,
        loan_type=str(data.get("loan_type") or "personal"),
        currency=str(data.get("currency") or "USD"),
        filename=safe_name,
        file_sha256=doc.sha256,
        storage_path=str(stored_path),
        page_count=doc.page_count,
        raw_text=doc.full_text,
        status="analyzed",
        extraction_method=extraction.extraction_method,
        model_version=extraction.model_version,
        prompt_version=extraction.prompt_version,
        risk_score=risk_score,
        risk_grade=risk_grade,
        summary=summary,
        is_sample=is_sample,
    )
    db.add(agreement)
    db.flush()

    terms = AgreementTerms(
        agreement_id=agreement.id,
        principal_amount=float(data.get("principal_amount") or 0.0),
        nominal_apr_pct=float(data.get("nominal_apr_pct") or 0.0),
        stated_apr_pct=data.get("stated_apr_pct"),
        effective_apr_pct=metrics["effective_apr_pct"],
        apr_discrepancy_pct=metrics["apr_discrepancy_pct"],
        term_months=int(data.get("term_months") or 36),
        monthly_payment_stated=data.get("monthly_payment_stated"),
        monthly_payment_computed=metrics["monthly_payment_computed"],
        total_interest_computed=metrics["total_interest_computed"],
        total_fees_computed=metrics["total_fees_computed"],
        total_cost_computed=metrics["total_cost_computed"],
        origination_fee_amount=float(data.get("origination_fee_amount") or 0.0),
        origination_fee_pct=metrics["origination_fee_pct"],
        other_upfront_fees=float(data.get("other_upfront_fees") or 0.0),
        annual_fee=float(data.get("annual_fee") or 0.0),
        late_fee_amount=float(data.get("late_fee_amount") or 0.0),
        late_fee_pct=float(data.get("late_fee_pct") or 0.0),
        grace_period_days=data.get("grace_period_days"),
        prepayment_penalty_present=bool(data.get("prepayment_penalty_present")),
        prepayment_penalty_pct=float(data.get("prepayment_penalty_pct") or 0.0),
        prepayment_penalty_summary=str(data.get("prepayment_penalty_summary") or ""),
        rate_type=str(data.get("rate_type") or "fixed"),
        intro_rate_pct=data.get("intro_rate_pct"),
        intro_period_months=data.get("intro_period_months"),
        max_rate_cap_pct=data.get("max_rate_cap_pct"),
        balloon_payment_amount=float(data.get("balloon_payment_amount") or 0.0),
        compounding_frequency=str(data.get("compounding_frequency") or "monthly"),
        has_arbitration_clause=bool(data.get("has_arbitration_clause")),
        has_cross_collateralization=bool(data.get("has_cross_collateralization")),
        has_rate_reset_clause=bool(data.get("has_rate_reset_clause")),
        confidence_json=extraction.confidence,
        source_quotes_json=extraction.source_quotes,
    )
    db.add(terms)

    for ch in doc.chunks:
        db.add(
            DocumentChunk(
                agreement_id=agreement.id,
                page_number=ch.page_number,
                chunk_index=ch.chunk_index,
                char_start=ch.char_start,
                char_end=ch.char_end,
                heading=ch.heading,
                text=ch.text,
                embedding_json=compute_hashed_dense_embedding(f"{ch.heading} {ch.text}"),
            )
        )

    for fl in flags:
        db.add(
            RiskFlag(
                agreement_id=agreement.id,
                rule_code=fl["rule_code"],
                category=fl["category"],
                severity=fl["severity"],
                title=fl["title"],
                explanation=fl["explanation"],
                estimated_cost_impact=fl.get("estimated_cost_impact"),
                page_number=fl.get("page_number"),
                exact_quote=fl.get("exact_quote") or "",
                quote_verified=bool(fl.get("quote_verified", False)),
                status="open",
            )
        )

    db.add(
        AuditLog(
            user_id=user.id,
            agreement_id=agreement.id,
            action="analyzed",
            actor_email=user.email,
            details_json={
                "filename": safe_name,
                "sha256": doc.sha256[:16],
                "extraction_method": extraction.extraction_method,
                "model_version": extraction.model_version,
                "prompt_version": extraction.prompt_version,
                "risk_score": risk_score,
                "risk_grade": risk_grade,
                "flags_count": len(flags),
                "is_sample": is_sample,
            },
        )
    )

    try:
        db.commit()
    except Exception:
        db.rollback()
        delete_stored_agreement(str(stored_path))
        raise
    db.refresh(agreement)

    # Fire signed outbound webhooks if configured
    dispatch_webhook_event(
        db,
        user.id,
        "agreement.analyzed",
        {
            "agreement_id": agreement.id,
            "title": agreement.title,
            "risk_score": risk_score,
            "risk_grade": risk_grade,
        },
    )
    if any(fl["severity"] == "high" for fl in flags):
        dispatch_webhook_event(
            db,
            user.id,
            "risk.high_detected",
            {
                "agreement_id": agreement.id,
                "high_risk_rules": [fl["rule_code"] for fl in flags if fl["severity"] == "high"],
            },
        )
    return agreement


def recompute_agreement_from_terms(
    db: Session,
    agreement: Agreement,
    user: User,
    changed_fields: dict,
    reason: str,
) -> Agreement:
    """Re-run deterministic math + risk rules after a human-in-the-loop override."""
    terms = agreement.terms
    assert terms is not None

    metrics = compute_loan_metrics(
        principal=terms.principal_amount,
        nominal_apr_pct=terms.nominal_apr_pct,
        term_months=terms.term_months,
        origination_fee_amount=terms.origination_fee_amount,
        other_upfront_fees=terms.other_upfront_fees,
        annual_fee=terms.annual_fee,
        stated_apr_pct=terms.stated_apr_pct,
        balloon_payment_amount=terms.balloon_payment_amount,
    )
    terms.effective_apr_pct = metrics["effective_apr_pct"]
    terms.apr_discrepancy_pct = metrics["apr_discrepancy_pct"]
    terms.monthly_payment_computed = metrics["monthly_payment_computed"]
    terms.total_interest_computed = metrics["total_interest_computed"]
    terms.total_fees_computed = metrics["total_fees_computed"]
    terms.total_cost_computed = metrics["total_cost_computed"]
    terms.origination_fee_pct = metrics["origination_fee_pct"]

    terms_dict = {
        "principal_amount": terms.principal_amount,
        "nominal_apr_pct": terms.nominal_apr_pct,
        "stated_apr_pct": terms.stated_apr_pct,
        "term_months": terms.term_months,
        "origination_fee_amount": terms.origination_fee_amount,
        "other_upfront_fees": terms.other_upfront_fees,
        "annual_fee": terms.annual_fee,
        "late_fee_amount": terms.late_fee_amount,
        "late_fee_pct": terms.late_fee_pct,
        "grace_period_days": terms.grace_period_days,
        "prepayment_penalty_present": terms.prepayment_penalty_present,
        "prepayment_penalty_pct": terms.prepayment_penalty_pct,
        "rate_type": terms.rate_type,
        "max_rate_cap_pct": terms.max_rate_cap_pct,
        "balloon_payment_amount": terms.balloon_payment_amount,
        "has_arbitration_clause": terms.has_arbitration_clause,
        "has_cross_collateralization": terms.has_cross_collateralization,
        "has_rate_reset_clause": terms.has_rate_reset_clause,
    }
    flags = evaluate_risk_flags(terms_dict, metrics, terms.source_quotes_json or {})
    # Preserve acknowledged/dismissed statuses by rule_code
    prior_status = {f.rule_code: f.status for f in agreement.risk_flags}
    for old_flag in list(agreement.risk_flags):
        db.delete(old_flag)
    db.flush()

    for fl in flags:
        db.add(
            RiskFlag(
                agreement_id=agreement.id,
                rule_code=fl["rule_code"],
                category=fl["category"],
                severity=fl["severity"],
                title=fl["title"],
                explanation=fl["explanation"],
                estimated_cost_impact=fl.get("estimated_cost_impact"),
                page_number=fl.get("page_number"),
                exact_quote=fl.get("exact_quote") or "",
                quote_verified=bool(fl.get("quote_verified", False)),
                status=prior_status.get(fl["rule_code"], "open"),
            )
        )

    agreement.risk_score, agreement.risk_grade = compute_risk_score(flags)
    agreement.summary = build_plain_english_summary(agreement.title, terms_dict, metrics, flags)

    db.add(
        AuditLog(
            user_id=user.id,
            agreement_id=agreement.id,
            action="term_override",
            actor_email=user.email,
            details_json={"reason": reason, "changes": changed_fields},
        )
    )
    db.commit()
    db.refresh(agreement)
    return agreement
