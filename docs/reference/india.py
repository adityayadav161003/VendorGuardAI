"""Offline validators for Indian business identifiers.

These checks need no external API. They catch typos, malformed numbers and
GSTIN/PAN mismatches. They do NOT prove a GSTIN is registered or active;
that needs an authorised registry/KYB API.
"""
import re
from dataclasses import dataclass, field

_CHARSET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
_IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
# 4th PAN character = holder type
PAN_HOLDER_TYPES = {
    "P": "Individual", "C": "Company", "H": "HUF", "F": "Firm/LLP",
    "A": "Association of Persons", "T": "Trust", "B": "Body of Individuals",
    "L": "Local Authority", "J": "Artificial Juridical Person", "G": "Government",
}
# GST state codes: 01-38 plus 97 (other territory) and 99 (centre). Verify against
# the current GSTN list before production; codes have changed over time.
VALID_STATE_CODES = {f"{i:02d}" for i in range(1, 39)} | {"97", "99"}


@dataclass
class ValidationResult:
    valid: bool
    value: str
    errors: list = field(default_factory=list)
    details: dict = field(default_factory=dict)


def normalize(value: str) -> str:
    return re.sub(r"\s+", "", (value or "")).upper()


def gstin_check_char(first14: str) -> str:
    total = 0
    for i, ch in enumerate(first14):
        val = _CHARSET.index(ch) * (1 if i % 2 == 0 else 2)
        total += val // 36 + val % 36
    return _CHARSET[(36 - total % 36) % 36]


def validate_pan(pan: str) -> ValidationResult:
    pan = normalize(pan)
    errors = []
    if not _PAN_RE.match(pan):
        errors.append("PAN must look like ABCDE1234F (5 letters, 4 digits, 1 letter)")
        return ValidationResult(False, pan, errors)
    holder = PAN_HOLDER_TYPES.get(pan[3])
    if holder is None:
        errors.append(f"4th character '{pan[3]}' is not a valid holder type")
        return ValidationResult(False, pan, errors)
    return ValidationResult(True, pan, [], {"holder_type": holder})


def validate_gstin(gstin: str) -> ValidationResult:
    gstin = normalize(gstin)
    errors = []
    if len(gstin) != 15:
        return ValidationResult(False, gstin, ["GSTIN must be 15 characters"])
    if gstin[:2] not in VALID_STATE_CODES:
        errors.append(f"Unknown state code '{gstin[:2]}'")
    pan_part = validate_pan(gstin[2:12])
    if not pan_part.valid:
        errors.append("Embedded PAN (characters 3-12) is invalid")
    if gstin[12] == "0" or gstin[12] not in _CHARSET:
        errors.append("13th character (entity number) is invalid")
    if gstin[13] != "Z":
        errors.append("14th character must be 'Z'")
    if any(c not in _CHARSET for c in gstin):
        errors.append("Contains characters outside A-Z/0-9")
    else:
        expected = gstin_check_char(gstin[:14])
        if gstin[14] != expected:
            errors.append(f"Checksum mismatch (expected '{expected}')")
    details = {"state_code": gstin[:2], "pan": gstin[2:12], **pan_part.details}
    return ValidationResult(not errors, gstin, errors, details)


def validate_ifsc(ifsc: str) -> ValidationResult:
    ifsc = normalize(ifsc)
    if not _IFSC_RE.match(ifsc):
        return ValidationResult(False, ifsc, ["IFSC must be 4 letters, '0', then 6 alphanumerics"])
    return ValidationResult(True, ifsc, [], {"bank_code": ifsc[:4]})


def gstin_matches_pan(gstin: str, pan: str) -> ValidationResult:
    """Cross-document check: the PAN inside a GSTIN must equal the PAN document."""
    g, p = normalize(gstin), normalize(pan)
    if len(g) != 15:
        return ValidationResult(False, g, ["GSTIN must be 15 characters"])
    if g[2:12] != p:
        return ValidationResult(False, g, [f"GSTIN embeds PAN {g[2:12]} but PAN document says {p}"])
    return ValidationResult(True, g, [], {"pan": p})
