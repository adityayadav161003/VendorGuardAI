"""
External Registry Verification Connectors.

Provides live, provenance-carrying verification against free public directories:
  - Razorpay IFSC Public API (https://ifsc.razorpay.com/{IFSC}) — verifies
    Indian bank branch IFSC codes without requiring an API key.

Graceful degradation: network/timeout errors return `verified=None` ("unavailable")
and never fabricate positive or negative findings.
"""

import re
from datetime import datetime, timezone
from typing import Any, Dict

import httpx

IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
RAZORPAY_IFSC_URL = "https://ifsc.razorpay.com/{ifsc}"


def verify_ifsc_live(ifsc: str, timeout: float = 4.0) -> Dict[str, Any]:
    """Queries Razorpay's public IFSC API and returns structured provenance."""
    code = (ifsc or "").strip().upper()
    observed_at = datetime.now(timezone.utc).isoformat()
    url = RAZORPAY_IFSC_URL.format(ifsc=code)

    if not IFSC_RE.match(code):
        return {
            "verified": False,
            "ifsc": code,
            "source": "Razorpay IFSC Public API",
            "url": url,
            "observed_at": observed_at,
            "error": "Invalid IFSC format (expected 11-character code like HDFC0001234).",
            "snippet": f"IFSC '{code}' failed structural format validation.",
        }

    try:
        resp = httpx.get(url, timeout=timeout)
        if resp.status_code == 200:
            data = resp.json()
            bank = data.get("BANK", "Unknown Bank")
            branch = data.get("BRANCH", "Unknown Branch")
            city = data.get("CITY", "")
            state = data.get("STATE", "")
            return {
                "verified": True,
                "ifsc": code,
                "bank": bank,
                "branch": branch,
                "city": city,
                "state": state,
                "address": data.get("ADDRESS", ""),
                "source": "Razorpay IFSC Public API",
                "url": url,
                "observed_at": observed_at,
                "snippet": f"IFSC {code} verified: {bank}, {branch} ({city}, {state}).",
            }
        if resp.status_code == 404:
            return {
                "verified": False,
                "ifsc": code,
                "source": "Razorpay IFSC Public API",
                "url": url,
                "observed_at": observed_at,
                "error": "IFSC code not found in bank branch directory.",
                "snippet": f"IFSC {code} was not found in the public bank branch directory (HTTP 404).",
            }
        return {
            "verified": None,
            "ifsc": code,
            "source": "Razorpay IFSC Public API",
            "url": url,
            "observed_at": observed_at,
            "error": f"Unexpected registry status HTTP {resp.status_code}.",
            "snippet": f"IFSC {code} lookup returned HTTP {resp.status_code}; verification inconclusive.",
        }
    except httpx.HTTPError as exc:
        return {
            "verified": None,
            "ifsc": code,
            "source": "Razorpay IFSC Public API",
            "url": url,
            "observed_at": observed_at,
            "error": f"Registry lookup unavailable: {type(exc).__name__}",
            "snippet": f"IFSC {code} lookup could not be completed (network unavailable).",
        }
