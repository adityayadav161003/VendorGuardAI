import pytest
from app.validators.india import (validate_gstin, validate_pan, validate_ifsc,
                                  gstin_matches_pan, gstin_check_char)


def make_gstin(state="27", pan="AAPFU0939F", entity="1"):
    base = f"{state}{pan}{entity}Z"
    return base + gstin_check_char(base)


def test_generated_gstin_is_valid():
    g = make_gstin()
    r = validate_gstin(g)
    assert r.valid, r.errors
    assert r.details["pan"] == "AAPFU0939F"
    assert r.details["holder_type"] == "Firm/LLP"


def test_gstin_wrong_checksum_rejected():
    g = make_gstin()
    bad = g[:-1] + ("A" if g[-1] != "A" else "B")
    r = validate_gstin(bad)
    assert not r.valid
    assert any("Checksum" in e for e in r.errors)


def test_gstin_bad_length_and_state():
    assert not validate_gstin("27AAPFU0939F1Z").valid
    assert not validate_gstin(make_gstin(state="50")).valid


def test_gstin_normalizes_spaces_and_case():
    g = make_gstin().lower()
    assert validate_gstin(" " + g[:5] + " " + g[5:]).valid


@pytest.mark.parametrize("pan,ok", [
    ("ABCDE1234F", False),   # 4th char 'D' is not a holder type
    ("ABCPE1234F", True),
    ("ABCCE1234F", True),
    ("abcpe1234f", True),
    ("ABCPE12345", False),
    ("ABPE1234F", False),
])
def test_pan(pan, ok):
    assert validate_pan(pan).valid is ok


def test_ifsc():
    assert validate_ifsc("SBIN0001234").valid
    assert not validate_ifsc("SBIN1001234").valid
    assert not validate_ifsc("SBI00001234").valid


def test_gstin_pan_cross_check():
    g = make_gstin()
    assert gstin_matches_pan(g, "AAPFU0939F").valid
    r = gstin_matches_pan(g, "ABCPE1234F")
    assert not r.valid and "embeds PAN" in r.errors[0]
