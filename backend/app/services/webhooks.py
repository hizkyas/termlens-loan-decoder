"""HMAC-SHA256 signed outbound webhook dispatcher."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


def sign_payload(secret: str, payload_bytes: bytes) -> str:
    mac = hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
    return f"sha256={mac}"


def dispatch_webhook_event(
    db: Session,
    user_id: str,
    event_type: str,
    data: dict[str, Any],
) -> list[dict[str, Any]]:
    from app.db.models import WebhookEndpoint

    endpoints = list(
        db.scalars(
            select(WebhookEndpoint).where(
                WebhookEndpoint.user_id == user_id,
                WebhookEndpoint.is_active.is_(True),
            )
        ).all()
    )
    if not endpoints:
        return []

    envelope = {
        "event": event_type,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "data": data,
    }
    raw = json.dumps(envelope).encode("utf-8")
    deliveries: list[dict[str, Any]] = []

    for ep in endpoints:
        if ep.events and event_type not in ep.events:
            continue
        sig = sign_payload(ep.secret, raw)
        status_code = None
        ok = False
        try:
            resp = httpx.post(
                ep.url,
                content=raw,
                headers={
                    "Content-Type": "application/json",
                    "X-TermLens-Event": event_type,
                    "X-TermLens-Signature": sig,
                },
                timeout=4.0,
            )
            status_code = resp.status_code
            ok = 200 <= resp.status_code < 300
        except Exception as exc:
            logger.warning("Webhook delivery to %s failed: %s", ep.url, exc)
        deliveries.append({"url": ep.url, "status_code": status_code, "delivered": ok})

    return deliveries
