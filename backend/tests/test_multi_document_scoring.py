from app.core.config import settings
from app.services import document_checks
from app.services.document_ai import document_ai_service
from tests.conftest import client


def test_registration_fields_are_scoped_to_filer():
    fields = document_ai_service.extract_entities_with_provenance([
        dict(page=1, annual_return=True, text="CIN L17110MH1973PLC019786 PAN AAACR5055K"),
        dict(page=4, annual_return=True, text="Subsidiaries L65990MH1945PLC004558"),
    ])
    assert {f["entity_value"] for f in fields} == {"L17110MH1973PLC019786", "AAACR5055K"}


def test_contact_details_do_not_create_relationships():
    text = "Office: 9123456789. Mobile: 9234567890. Partner\nMembership No 12345"
    assert not document_ai_service.extract_entities(text)


def test_repeated_cin_conflict_and_coverage(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "UPLOADS_DIR", tmp_path)
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    cin = "L17110MH1973PLC019786"
    name = "Reliance Industries Limited"
    route = "/api/suppliers/" + client.post("/api/suppliers", json={"name": name}).json()["supplier_id"]

    def lookup(code, supplier):
        return dict(source="GLEIF", observed_at=document_checks.timestamp(),
                    url="https://api.gleif.org/", name_matches=code == cin,
                    verified=code == cin, snippet="Company registry check")

    monkeypatch.setattr(document_checks, "lookup_cin", lookup)

    def add(index, code=cin, extra=""):
        text = f"Corporate disclosure {index} CIN {code} Company secretary. {extra}"
        result = client.post(route + "/documents", files={"file": (f"filing{index}.txt", text.encode(), "text/plain")})
        assert result.status_code == 201, result.text
        doc = result.json()["document_id"]
        assert client.post(route + "/documents/" + doc + "/verify?live=true").status_code == 200
        return client.get(route + "/report").json()

    for i in range(4):
        partial = add(i, extra=f"Penalty Rs. {100000 if i == 3 else 10+i}. No complaint.")
        assert partial["risk_score"] is None
        assert partial["evidence_coverage"] == min(i+1, 3)*5 + 6 + 5
        assert not any("Price anomaly" in f["message"] for f in partial["key_findings"])

    report = add(4, extra="PAN AAACR5055K Date of incorporation 08/05/1973")
    assert report["assessment_state"] == "PROVISIONAL"
    assert report["risk_level"] == "UNASSESSED"
    assert report["evidence_coverage"] == 32
    assert report["risk_score"] == round((85*20 + 100*20 + 100*15)/55)
    for field in ["financial", "network", "reputation"]:
        assert report["risk_breakdown"][field] is None

    conflict = add(5, code="L65990MH1945PLC004558")
    assert conflict["assessment_state"] == "NOT_ASSESSABLE"
    assert conflict["risk_score"] is None
    assert "identity" in conflict["provisional_reason"]
