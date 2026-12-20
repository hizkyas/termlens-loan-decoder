"""Deterministic PII redaction gate applied before sending text to external LLMs."""

from __future__ import annotations

import re
from dataclasses import dataclass

_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    ("SSN", re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[REDACTED_SSN]"),
    ("EIN", re.compile(r"\b\d{2}-\d{7}\b"), "[REDACTED_EIN]"),
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    ("PHONE", re.compile(r"\b(?:\+1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b"), "[REDACTED_PHONE]"),
    (
        "ACCOUNT_NO",
        re.compile(r"(?i)(?:account|routing|card|iban)\s*(?:no\.?|number|#|:)?\s*[:#]?\s*[A-Z0-9\-]{6,20}"),
        "[REDACTED_ACCOUNT]",
    ),
]


@dataclass
class RedactionResult:
    sanitized_text: str
    total_redactions: int
    counts_by_type: dict[str, int]


def redact_pii(text: str) -> RedactionResult:
    sanitized = text
    counts: dict[str, int] = {}
    total = 0
    for label, pattern, replacement in _PATTERNS:
        sanitized, n = pattern.subn(replacement, sanitized)
        if n > 0:
            counts[label] = n
            total += n
    return RedactionResult(
        sanitized_text=sanitized,
        total_redactions=total,
        counts_by_type=counts,
    )
