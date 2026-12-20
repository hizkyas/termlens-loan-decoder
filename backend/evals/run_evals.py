"""Offline extraction & risk-flag evaluation suite for TermLens.

Run with:
    python -m evals.run_evals
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.ai_provider import extract_agreement_terms
from app.services.finance_engine import compute_loan_metrics
from app.services.pdf_parser import parse_document
from app.services.risk_analyzer import evaluate_risk_flags
from app.services.sample_agreements import build_sample_pdf

GROUND_TRUTH = {
    "auto_loan_trap": {
        "fields": {
            "loan_type": "auto",
            "principal_amount": 28500.0,
            "nominal_apr_pct": 8.9,
            "stated_apr_pct": 8.9,
            "term_months": 60,
            "origination_fee_amount": 1140.0,
            "other_upfront_fees": 495.0,
            "prepayment_penalty_present": True,
            "balloon_payment_amount": 3200.0,
            "has_arbitration_clause": True,
            "has_cross_collateralization": True,
            "has_rate_reset_clause": False,
        },
        "expected_rules": {
            "APR_DISCREPANCY_HIGH",
            "HIGH_ORIGINATION_FEE",
            "ADDITIONAL_UPFRONT_FEES",
            "PREPAYMENT_PENALTY",
            "BALLOON_PAYMENT",
            "STRICT_LATE_FEE",
            "MANDATORY_ARBITRATION",
            "CROSS_COLLATERALIZATION",
        },
    },
    "arm_mortgage": {
        "fields": {
            "loan_type": "mortgage",
            "principal_amount": 360000.0,
            "term_months": 360,
            "origination_fee_amount": 3600.0,
            "prepayment_penalty_present": False,
            "has_arbitration_clause": False,
            "has_rate_reset_clause": True,
            "max_rate_cap_pct": 10.45,
        },
        "expected_rules": {
            "ADDITIONAL_UPFRONT_FEES",
            "VARIABLE_RATE_RESET",
        },
    },
    "fair_personal_loan": {
        "fields": {
            "loan_type": "personal",
            "principal_amount": 28500.0,
            "nominal_apr_pct": 7.25,
            "stated_apr_pct": 7.42,
            "term_months": 60,
            "origination_fee_amount": 285.0,
            "annual_fee": 0.0,
            "prepayment_penalty_present": False,
            "has_arbitration_clause": False,
            "balloon_payment_amount": 0.0,
        },
        "expected_rules": set(),
    },
}


def run_eval() -> dict:
    total_fields = 0
    matched_fields = 0
    tp = fp = fn = 0
    verified_quotes = 0
    total_quotes = 0
    per_sample = {}

    for sid, spec in GROUND_TRUTH.items():
        pdf_bytes, meta = build_sample_pdf(sid)
        doc = parse_document(pdf_bytes, meta["filename"])
        ext = extract_agreement_terms(doc, filename=meta["filename"])
        metrics = compute_loan_metrics(
            principal=ext.data["principal_amount"],
            nominal_apr_pct=ext.data["nominal_apr_pct"],
            term_months=ext.data["term_months"],
            origination_fee_amount=ext.data["origination_fee_amount"],
            other_upfront_fees=ext.data["other_upfront_fees"],
            annual_fee=ext.data["annual_fee"],
            stated_apr_pct=ext.data["stated_apr_pct"],
            balloon_payment_amount=ext.data["balloon_payment_amount"],
        )
        flags = evaluate_risk_flags(ext.data, metrics, ext.source_quotes)

        field_misses = {}
        for k, expected in spec["fields"].items():
            total_fields += 1
            actual = ext.data.get(k)
            if actual == expected:
                matched_fields += 1
            else:
                field_misses[k] = {"expected": expected, "actual": actual}

        predicted_rules = {f["rule_code"] for f in flags}
        expected_rules = spec["expected_rules"]
        tp += len(predicted_rules & expected_rules)
        fp += len(predicted_rules - expected_rules)
        fn += len(expected_rules - predicted_rules)

        for f in flags:
            if f["exact_quote"]:
                total_quotes += 1
                if f["quote_verified"]:
                    verified_quotes += 1

        per_sample[sid] = {
            "field_misses": field_misses,
            "missing_rules": sorted(expected_rules - predicted_rules),
            "unexpected_rules": sorted(predicted_rules - expected_rules),
            "effective_apr_pct": metrics["effective_apr_pct"],
        }

    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

    report = {
        "field_accuracy": round(matched_fields / max(total_fields, 1), 4),
        "fields_matched": f"{matched_fields}/{total_fields}",
        "risk_flag_precision": round(precision, 4),
        "risk_flag_recall": round(recall, 4),
        "risk_flag_f1": round(f1, 4),
        "citation_verification_rate": round(verified_quotes / max(total_quotes, 1), 4),
        "quotes_verified": f"{verified_quotes}/{total_quotes}",
        "per_sample": per_sample,
    }
    return report


if __name__ == "__main__":
    result = run_eval()
    print(json.dumps(result, indent=2))
    assert result["field_accuracy"] == 1.0, f"Field accuracy below 100%: {result}"
    assert result["citation_verification_rate"] == 1.0, f"Unverified citations found: {result}"
