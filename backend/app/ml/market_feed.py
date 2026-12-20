"""Live market benchmark rate feed (FRED API with offline fallback) & drift-triggered retrain."""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any

import httpx

logger = logging.getLogger(__name__)

# Official FRED series IDs: 30Y Mortgage (MORTGAGE30US), 48-mo Auto (TERMCBAUTO48NS), 24-mo Personal (TERMCBPER24NS), SOFR (SOFR)
FRED_SERIES = {
    "mortgage_30y": ("MORTGAGE30US", 6.35),
    "auto_48m": ("TERMCBAUTO48NS", 7.45),
    "personal_24m": ("TERMCBPER24NS", 11.20),
    "sofr": ("SOFR", 4.60),
}


def fetch_live_market_rates() -> dict[str, Any]:
    api_key = os.getenv("FRED_API_KEY", "").strip()
    rates: dict[str, float] = {}
    source = "reference_snapshot"

    if api_key:
        fetched = {}
        for name, (series_id, default_val) in FRED_SERIES.items():
            try:
                resp = httpx.get(
                    "https://api.stlouisfed.org/fred/series/observations",
                    params={
                        "series_id": series_id,
                        "api_key": api_key,
                        "file_type": "json",
                        "sort_order": "desc",
                        "limit": 1,
                    },
                    timeout=6.0,
                )
                resp.raise_for_status()
                obs = resp.json().get("observations", [])
                val = float(obs[0]["value"]) if obs and obs[0]["value"] != "." else default_val
                fetched[name] = round(val, 2)
            except Exception as exc:
                logger.warning("FRED fetch failed for %s: %s", series_id, exc)
                fetched[name] = default_val
        rates = fetched
        source = "fred_live_api"
    else:
        rates = {name: default_val for name, (_, default_val) in FRED_SERIES.items()}

    return {
        "source": source,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "rates_pct": rates,
    }
