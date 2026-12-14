import io
from pathlib import Path

from reportlab.pdfgen.canvas import Canvas
from app.core.config import settings
from app.services import document_checks
from tests.conftest import client

CIN = "L85110KA1981PLC013115"


def supplier():
    response = client.post("/api/suppliers", json={"name": "Infosys Limited"})
    return "/api/suppliers/" + response.json()["supplier_id"]


def upload(route, text):
    buf = io.BytesIO()
    pdf = Canvas(buf)
    pdf.drawString(50, 720, "Company Name: Infosys Limited")
    pdf.showPage()
    pdf.drawString(50, 700, text)
    pdf.save()
    response = client.post(route + "/documents", files={"file": ("company.pdf", buf.getvalue(), "application/pdf")},
                           data={"document_type": "INCORPORATION"})
    assert response.status_code == 201, response.text
    return response.json()


def test_file_bound_verification_and_report(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "UPLOADS_DIR", tmp_path)
    route = supplier()
    calls = []

    def lookup(code, name):
        calls.append((code, name))
        return dict(source="GLEIF", observed_at=document_checks.timestamp(),
                    name_matches=False, verified=None, snippet="Names differ.")

    monkeypatch.setattr(document_checks, "lookup_cin", lookup)
    doc = upload(route, "CIN " + CIN)
    assert not calls
    checks = doc["metadata_json"]["verification"]["checks"]
    assert any(r["status"] == "UNSIGNED" for r in checks)
    assert any(r["kind"] == "CIN" and r["page"] == 2 and r["status"] == "FORMAT_ONLY" for r in checks)
    first = client.get(route + "/report").json()
    path = "/documents/" + doc["document_id"] + "/verify?live=true"
    assert client.post(supplier() + path).status_code == 404
    assert client.post(route + path).status_code == 200
    assert calls == [(CIN, "Infosys Limited")]
    saved = client.get(route + "/document-checks").json()[0]
    assert any(row["status"] == "NAME_MISMATCH" for row in saved["checks"])
    second = client.get(route + "/report").json()
    assert second["analysis_id"] != first["analysis_id"]
    assert any("NAME MISMATCH" in row["message"] for row in second["key_findings"])
    assert client.get(route + "/report").json()["analysis_id"] == second["analysis_id"]
    next(tmp_path.glob("*.pdf")).write_bytes(b"changed")
    assert client.post(route + path).status_code == 409
    assert len(calls) == 1


def test_private_identifiers_stay_local(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "UPLOADS_DIR", tmp_path)
    route = supplier()
    doc = upload(route, "PAN AAACV1234C GSTIN 27AAACV1234C1Z0")
    response = client.post(route + "/documents/" + doc["document_id"] + "/verify?live=true")
    assert response.status_code == 200
    assert "AAACV1234C" not in response.text
    assert {row["kind"] for row in response.json()["checks"]} >= {"PAN", "GSTIN"}


def test_directory_outage(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "UPLOADS_DIR", tmp_path)
    route = supplier()
    doc = upload(route, "Branch code IFSC HDFC0000001")
    monkeypatch.setattr(document_checks, "verify_ifsc_live", lambda value: dict(
        source="Razorpay", verified=None, observed_at=document_checks.timestamp(), reason="Offline"))
    result = client.post(route + "/documents/" + doc["document_id"] + "/verify?live=true")
    assert any(row["status"] == "INCONCLUSIVE" for row in result.json()["checks"])


def test_scanned_pdf_fallback(monkeypatch, tmp_path):
    from app.services import document_ai
    path = tmp_path / "scan.pdf"
    pdf = Canvas(str(path))
    pdf.showPage()
    pdf.save()
    monkeypatch.setattr(document_ai, "_ocr", lambda image: "Company registration CIN " + CIN)
    pages = document_ai.document_ai_service.extract_text_from_file(Path(path))
    assert pages[0]["method"] == "ocr" and CIN in pages[0]["text"]


def test_real_supplier_graph_contains_only_observed_directors(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "UPLOADS_DIR", tmp_path)
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    route = supplier()
    empty = client.get(route + "/graph").json()
    assert not any(n["node_type"] == "DIRECTOR" for n in empty["nodes"])
    upload(route, "Director: Amar Kapoor")
    graph = client.get(route + "/graph").json()
    assert [n["label"] for n in graph["nodes"] if n["node_type"] == "DIRECTOR"] == ["Amar Kapoor"]


def test_company_spelling_preserves_distinct_legal_forms():
    from app.services.registry_lookup import legal_name_key
    expected = legal_name_key("MAHINDRA AND MAHINDRA LIMITED")
    assert legal_name_key("Mahindra & Mahindra Ltd.") == expected
    assert legal_name_key("Mahindra & Mahindra Private Limited") != expected
    assert legal_name_key("Infosys Limited") != expected


def test_shareholder_wording_is_not_a_bank_record():
    from app.services.document_ai import document_ai_service
    fields = document_ai_service.extract_entities("original share certificate(s) held by them. $11:Td7TncTrWTeT")
    assert not any(f["type"] in {"ACCOUNT_HOLDER", "AMOUNT"} for f in fields)
    bank = document_ai_service.extract_entities("Bank account held by Example Industries Limited.")
    assert any(f["type"] == "ACCOUNT_HOLDER" for f in bank)
