from io import BytesIO

from pypdf import PdfReader
from tests.conftest import client


def test_empty_profile_exports_plain_language_before_the_details():
    sid = client.post("/api/suppliers", json={"name": "Example & Company"}).json()["supplier_id"]
    url = f"/api/suppliers/{sid}/report/export?format="
    pdf = client.get(url + "pdf")
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    pages = PdfReader(BytesIO(pdf.content)).pages
    cover = pages[0].extract_text()
    assert "Request documents" in cover and "What to do next" in cover and "Withheld" in cover
    assert "How each area scored" in pages[1].extract_text()
    html = client.get(url + "html").text
    assert "Request documents" in html and "<svg" in html and "<progress" in html
    assert client.get(url + "json").json()["plain_language"]["title"] == "Request documents"


def test_assessment_explanations_do_not_cite_a_supplier_file():
    from types import SimpleNamespace
    from app.services.report_summary import source_claims

    note = "This score applies only to the available evidence."
    report = SimpleNamespace(document_count=3, provisional_reason=note, claims=[
        SimpleNamespace(claim_text=note),
        SimpleNamespace(claim_text="3 document(s) were submitted for Example"),
        SimpleNamespace(claim_text="The company owns a factory.", status="INSUFFICIENT_EVIDENCE",
                        evidence_snippet="Unrelated wording", reviewer_state="PENDING"),
    ])
    assert list(source_claims(report)) == [
        ("Needs confirmation", "The company owns a factory.", "", "PENDING")]
