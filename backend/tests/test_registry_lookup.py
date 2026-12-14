"""Tests for live IFSC registry verification connector (mocked HTTP, no network required)."""

import httpx
from tests.conftest import client_for
from app.services import registry_lookup


class _FakeResponse:
    def __init__(self, status_code: int, payload=None):
        self.status_code = status_code
        self._payload = payload or {}

    def json(self):
        return self._payload


def _create_supplier(client, name: str) -> str:
    res = client.post("/api/suppliers", json={"name": name, "business_type": "Pvt Ltd", "industry": "Manufacturing"})
    assert res.status_code in (200, 201), res.text
    return res.json()["supplier_id"]


def test_verify_ifsc_success_persists_evidence(monkeypatch):
    monkeypatch.setattr(
        registry_lookup.httpx,
        "get",
        lambda url, timeout=4.0: _FakeResponse(
            200,
            {"BANK": "HDFC Bank", "BRANCH": "MUMBAI MAIN", "CITY": "MUMBAI", "STATE": "MAHARASHTRA", "ADDRESS": "Fort"},
        ),
    )
    client = client_for("proc@test.local")
    sid = _create_supplier(client, "IFSC Verified Co")

    res = client.post(f"/api/suppliers/{sid}/verify-ifsc?ifsc=HDFC0001234")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["verified"] is True
    assert body["bank"] == "HDFC Bank"
    assert body["evidence_id"] is not None


def test_verify_ifsc_not_found(monkeypatch):
    monkeypatch.setattr(
        registry_lookup.httpx,
        "get",
        lambda url, timeout=4.0: _FakeResponse(404),
    )
    client = client_for("proc@test.local")
    sid = _create_supplier(client, "IFSC Missing Co")

    res = client.post(f"/api/suppliers/{sid}/verify-ifsc?ifsc=HDFC0999999")
    assert res.status_code == 200
    body = res.json()
    assert body["verified"] is False
    assert body["evidence_id"] is not None


def test_verify_ifsc_offline_degrades_gracefully(monkeypatch):
    def _raise(*args, **kwargs):
        raise httpx.ConnectTimeout("timeout")

    monkeypatch.setattr(registry_lookup.httpx, "get", _raise)
    client = client_for("proc@test.local")
    sid = _create_supplier(client, "IFSC Offline Co")

    res = client.post(f"/api/suppliers/{sid}/verify-ifsc?ifsc=SBIN0004567")
    assert res.status_code == 200
    body = res.json()
    assert body["verified"] is None
    assert body["evidence_id"] is None
    assert "unavailable" in body["error"].lower()


def test_verify_ifsc_invalid_format():
    client = client_for("proc@test.local")
    sid = _create_supplier(client, "IFSC Bad Format Co")

    res = client.post(f"/api/suppliers/{sid}/verify-ifsc?ifsc=BADCODE")
    assert res.status_code == 200
    body = res.json()
    assert body["verified"] is False
    assert "invalid ifsc" in body["error"].lower()

def test_cin_provenance(monkeypatch):
    code = "L22210MH1995PLC084781"
    entity = {"legalName": {"name": "Example Limited"}, "registeredAs": code,
              "jurisdiction": "IN", "status": "ACTIVE"}
    data = [{"id": "A" * 20, "attributes": {"entity": entity}}]
    monkeypatch.setattr(registry_lookup.httpx, "get",
                        lambda *a, **kw: _FakeResponse(200, {"data": data}))
    client = client_for("proc@test.local")
    sid = _create_supplier(client, "Example Limited")
    route = f"/api/suppliers/{sid}/verify-cin"
    assert client.post(route, params={"cin": "bad"}).status_code == 422
    first = client.post(route, params={"cin": code}).json()
    assert first["verified"] and first["evidence_id"]
    assert client.post(route, params={"cin": code}).json()["evidence_id"] == first["evidence_id"]
    entity["status"] = "INACTIVE"
    assert registry_lookup.lookup_cin(code, "Example Limited")["verified"] is None
    entity["status"] = "ACTIVE"
    assert registry_lookup.lookup_cin(code, "Other")["name_matches"] is False
    data.clear()
    assert registry_lookup.lookup_cin(code, "Example Limited")["verified"] is None
