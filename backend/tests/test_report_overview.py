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
