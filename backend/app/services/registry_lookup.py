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
            if (not isinstance(data, dict) or data.get("IFSC", code) != code
                    or not all(isinstance(data.get(k), str) and data[k].strip() for k in ("BANK", "BRANCH"))):
                raise ValueError("Incomplete IFSC response")
            bank = data["BANK"]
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
    except (httpx.HTTPError, ValueError) as exc:
        return {
            "verified": None,
            "ifsc": code,
            "source": "Razorpay IFSC Public API",
            "url": url,
            "observed_at": observed_at,
            "error": f"Registry lookup unavailable: {type(exc).__name__}",
            "snippet": f"IFSC {code} lookup could not be completed (network unavailable).",
        }

def legal_name_key(name: str) -> str:
    """Normalize common spellings without dropping legal form or using fuzzy scores."""
    text = " ".join(name.casefold().replace("&", " and ").split())
    text = re.sub(r"\bltd\.?$", "limited", text)
    return re.sub(r"\bpvt\.? limited$", "private limited", text)


def lookup_cin(cin: str, supplier_name: str) -> Dict[str, Any]:
    """Cross-check an Indian CIN using GLEIF. Only the CIN leaves the app."""
    from app.services.validators import validate_cin

    check = validate_cin(cin)
    if not check["passed"]:
        raise ValueError("Invalid CIN format")
    code = check["normalized_value"]
    url = "https://api.gleif.org/api/v1/lei-records"
    result = dict(cin=code, source="GLEIF", verified=None,
                  observed_at=datetime.now(timezone.utc).isoformat())
    try:
        response = httpx.get(url, params={"filter[entity.registeredAs]": code}, timeout=6)
        if response.status_code != 200:
            return dict(result, reason="Registry unavailable")
        payload = response.json()
        records = payload["data"]
        if len(records) != 1 or (payload.get("links") or {}).get("next"):
            return dict(result, reason="No unique GLEIF record")
        record = records[0]
        entity = record["attributes"]["entity"]
        name = entity["legalName"]["name"]
        if (entity["registeredAs"] != code or entity["jurisdiction"] != "IN"
                or not re.fullmatch("[A-Z0-9]{20}", record["id"])
                or not isinstance(name, str) or not name.strip()):
            return dict(result, reason="No exact Indian registration match")
        matches = legal_name_key(name) == legal_name_key(supplier_name)
        return dict(result, legal_name=name, entity_status=entity["status"],
                    url=f"{url}/{record['id']}", name_matches=matches,
                    verified=True if matches and entity["status"] == "ACTIVE" else None,
                    snippet=f"GLEIF lists {code} as {name} ({entity['status']}). "
                            f"Normalized supplier name match: {matches}. No direct MCA check.")
    except (httpx.HTTPError, ValueError, TypeError, KeyError, AttributeError):
        return dict(result, reason="Registry unavailable or response incomplete")
