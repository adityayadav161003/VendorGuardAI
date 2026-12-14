"""Document-bound observations. No external calls without a reviewer action."""
from datetime import datetime, timezone
from pathlib import Path

from app.models.entities import ExtractedEntity
from app.services.document_ai import document_ai_service
from app.services.registry_lookup import legal_name_key, lookup_cin, verify_ifsc_live
from app.services.validators import validate_cin, validate_gstin, validate_ifsc, validate_pan

VALIDATORS = {"GSTIN": validate_gstin, "PAN": validate_pan, "CIN": validate_cin, "IFSC": validate_ifsc}


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def pdf_signatures(path):
    """Offline PDF integrity only. No certificate retrieval or revocation requests."""
    if path.suffix.lower() != ".pdf":
        return []
    base = dict(kind="PDF signature", page=None, source="Local PDF inspection", observed_at=timestamp())
    try:
        from pyhanko.pdf_utils.reader import PdfFileReader
        from pyhanko.sign.validation import validate_pdf_signature
        from pyhanko.sign.validation.status import SignatureCoverageLevel
        from pyhanko_certvalidator import ValidationContext

        with path.open("rb") as stream:
            signatures = PdfFileReader(stream).embedded_regular_signatures
            if not signatures:
                return [dict(base, status="UNSIGNED", message="No embedded digital signature found.")]
            results = []
            for signature in signatures[:5]:
                context = ValidationContext(allow_fetching=False)
                status = validate_pdf_signature(signature, signer_validation_context=context,
                                                 ts_validation_context=context)
                if not status.intact or not status.valid:
                    state, detail = "INVALID", "Signature or signed content failed the integrity check."
                elif status.coverage != SignatureCoverageLevel.ENTIRE_FILE:
                    state, detail = "REVIEW", "Signature does not cover the complete current file."
                else:
                    state, detail = "INTACT", "Signature covers this file. Issuer authority and revocation unchecked."
                results.append(dict(base, status=state, message=detail))
            if len(signatures) > 5:
                results.append(dict(base, status="REVIEW", message="Only the first five signatures were checked."))
            return results
    except Exception as exc:
        detail = ("Hybrid-reference PDF. Signature validation requires independent review."
                  if "hybrid-reference" in str(exc).lower() else "Could not evaluate embedded signatures.")
        return [dict(base, status="INCONCLUSIVE", message=detail)]


def process_upload(db, doc, pages, supplier_name, signatures):
    unreadable = document_ai_service.is_unreadable(pages)
    doc.status = "NEEDS_OCR" if unreadable else "PROCESSED"
    doc.extracted_text = "\n\n".join(
        f"--- Page {p['page']} ---\n{p['text']}" for p in pages
    )[:10000]
    fields = [] if unreadable else document_ai_service.extract_entities_with_provenance(pages)
    for field in fields:
        db.add(ExtractedEntity(document_id=doc.document_id, **field))
    doc.metadata_json = {
        "needs_ocr": unreadable,
        "signatures": signatures,
        "annual_return": any(p.get("annual_return") for p in pages),
        "ocr_pages": [p["page"] for p in pages if p.get("method") == "ocr"],
        "unreadable_pages": [p["page"] for p in pages if p.get("method") == "unreadable"],
        "truncated": any(p.get("truncated") for p in pages),
    }
    db.flush()
    verify_document(db, doc, supplier_name, live=False)
    return len(fields)


def verify_document(db, doc, supplier_name, live):
    metadata = dict(doc.metadata_json or {})
    rows = []
    observed = timestamp()
    fields = db.query(ExtractedEntity).filter_by(document_id=doc.document_id).all()
    remaining = 5
    for field in fields:
        kind, value = field.entity_type, field.entity_value.strip()
        if kind not in VALIDATORS and kind != "LEGAL_NAME":
            continue
        page = field.page_number or 1
        display = value if kind not in ("GSTIN", "PAN") else "••••" + value[-4:]
        row = dict(kind=kind, value=display, page=page, status="NOT_CHECKED",
                   source="Local", observed_at=observed, message="")
        rows.append(row)
        if kind == "LEGAL_NAME":
            same = legal_name_key(value) == legal_name_key(supplier_name)
            row.update(status="MATCH" if same else "REVIEW",
                       message="Matches supplier name." if same else "Name differs from the supplier profile.")
            continue
        check = VALIDATORS[kind](value)
        if not check["passed"]:
            row.update(status="INVALID", message="Format or checksum failed. Check the original page.")
            continue
        row.update(status="FORMAT_ONLY", message="Format passed. Issuer status unchecked.")
        if kind == "GSTIN":
            row.update(message="Format and checksum passed. Confirm taxpayer status on the GST portal.",
                       url="https://services.gst.gov.in/services/searchtp")
        if kind not in ("CIN", "IFSC") or not live:
            continue
        if remaining == 0:
            row.update(message="Lookup limit reached. Check this code separately.")
            continue
        remaining -= 1
        result = lookup_cin(value, supplier_name) if kind == "CIN" else verify_ifsc_live(value)
        status = "INCONCLUSIVE"
        if result.get("verified") is True:
            status = "NAME_MATCH" if kind == "CIN" else "BRANCH_FOUND"
        elif result.get("name_matches") is False:
            status = "NAME_MISMATCH"
        elif result.get("entity_status") or result.get("verified") is False:
            status = "REVIEW"
        detail = result.get("snippet") or result.get("reason") or "No conclusive response."
        if kind == "IFSC":
            detail += " Account ownership unchecked."
        row.update(status=status, message=detail, source=result["source"],
                   url=result.get("url"), observed_at=result["observed_at"])
    if not rows:
        rows.append(dict(kind="Document", value="", page=None, status="REVIEW",
                         source="Local", observed_at=observed,
                         message="No readable identifiers. Check the scan or request a clearer file."
                         if doc.status == "NEEDS_OCR" else "No supported identifiers found. Review manually."))
    if metadata.get("annual_return"):
        rows.append(dict(kind="Annual return", value="", page=1, status="SCOPE", source="Local",
                         observed_at=observed, message="Only the first-page registration fields are attributed to the filing company."))
    rows.extend(metadata.get("signatures", []))
    if metadata.get("unreadable_pages") or metadata.get("truncated"):
        rows.append(dict(kind="Coverage", value="", page=None, status="REVIEW", source="Local",
                         observed_at=observed, message="Some pages were unreadable or outside the processing limit."))
    snapshot = dict(checked_at=timestamp(), supplier_name=supplier_name, file_hash=doc.file_hash,
                    checks=rows, live_requested=live)
    doc.metadata_json = {**metadata, "verification": snapshot}
    return snapshot


def check_file(doc):
    try:
        return bool(doc.file_hash and document_ai_service.compute_sha256(Path(doc.file_path)) == doc.file_hash)
    except OSError:
        return False


def report_checks(doc, supplier_name):
    snapshot = (doc.metadata_json or {}).get("verification")
    if not snapshot:
        return []
    if snapshot["supplier_name"] != supplier_name or snapshot["file_hash"] != doc.file_hash:
        return [dict(kind="Document", status="REVIEW", page=None, source="Local",
                     message="Supplier or document changed. Run the document checks again.")]
    return snapshot["checks"]
