import re
import hashlib
import json
from pathlib import Path
from typing import Dict, List, Any, Optional

try:
    from pypdf import PdfReader
    HAS_PYPDF = True
except ImportError:
    HAS_PYPDF = False

import sys
from threading import Lock
from PIL import Image

_PDF_LOCK = Lock()
_TESSDATA = Path(sys.prefix) / "tessdata"


def _ocr(image):
    if image.width * image.height > 20_000_000 or min(image.size) < 12:
        return ""
    if sys.platform == "win32" and (_TESSDATA / "eng.traineddata").exists():
        import tesserocr
        with tesserocr.PyTessBaseAPI(path=str(_TESSDATA), lang="eng") as engine:
            engine.SetImage(image.convert("RGB"))
            return engine.GetUTF8Text() or ""
    import pytesseract
    return pytesseract.image_to_string(image, timeout=15) or ""


def _scan_page(path, index):
    import pypdfium2 as pdfium
    # PDFium calls must be serialized across request threads.
    with _PDF_LOCK, pdfium.PdfDocument(str(path)) as pdf:
        page = pdf[index]
        scale = min(3, 3200 / max(page.get_size()))
        bitmap = page.render(scale=scale)
        image = bitmap.to_pil().copy()
        bitmap.close()
        page.close()
    with image:
        return _ocr(image)


# Standard Regex patterns for Indian B2B Supplier Verification
PATTERNS = {
    "GSTIN": r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[0-9A-Z]{2,3})\b",
    "PAN": r"\b([A-Z]{5}[0-9]{4}[A-Z]{1})\b",
    "CIN": r"\b([LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6})\b",
    "IFSC": r"\b([A-Z]{4}0[A-Z0-9]{6})\b",
    "BANK_ACCOUNT": r"\b(?:account|a/c|acct)\s*(?:number|no\.?|#)?[ \t:.-]*([0-9]{9,18})\b",
    "EXPIRY_DATE": r"(?:expires?\s+on|expired\s+on|valid\s+(?:till|until|upto)|validity\s+(?:till|until|upto)|expiry\s+date|date\s+of\s+expiry|expires?[\s:])[ \t:]*([0-9]{1,2}[-/.][0-9]{1,2}[-/.][0-9]{2,4}|[0-9]{4}[-/.][0-9]{1,2}[-/.][0-9]{1,2})",
    "DATE": r"\b([0-9]{1,2}[-/.][0-9]{1,2}[-/.][0-9]{2,4}|[0-9]{4}[-/.][0-9]{1,2}[-/.][0-9]{1,2})\b",
    "ACCOUNT_HOLDER": r"(?:account\s+holder|under\s+name|held\s+by|in\s+the\s+name\s+of|operated\s+by)[\s:]*[\"']?([A-Za-z][A-Za-z0-9&.,'\- ]{2,60}?)[\"']?\s*(?:,|\.|$|\n)",
    "INCORPORATION_YEAR": r"(?:incorporated|registered|established|incorporation\s+date|date\s+of\s+incorporation)[^.\n]{0,40}?\b(19\d{2}|20[0-2]\d)\b",
    "AMOUNT": r"(?:₹|INR|Rs\.?|USD|\$)\s*([0-9]{1,3}(?:[,][0-9]{2,3})*(?:\.[0-9]{1,2})?|[0-9]+(?:\.[0-9]{1,2})?)",
}

# Magic-byte signatures used to verify that file content matches its extension
MAGIC_SIGNATURES = {
    ".pdf": b"%PDF-",
    ".png": b"\x89PNG\r\n\x1a\n",
    ".jpg": b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
}


def content_matches_extension(file_path: Path, declared_ext: Optional[str] = None) -> bool:
    """Validates that the first bytes of the file match a known signature for
    its extension. Text formats (.txt/.json/.csv) must decode as UTF-8.
    The extension is passed explicitly because uploads are staged under a
    server-generated temp name that carries no extension."""
    ext = (declared_ext or file_path.suffix).lower()
    try:
        with open(file_path, "rb") as f:
            head = f.read(8192)
    except OSError:
        return False
    signature = MAGIC_SIGNATURES.get(ext)
    if signature is not None:
        return head.startswith(signature)
    if ext in {".txt", ".json", ".csv"}:
        try:
            head.decode("utf-8")
            return True
        except UnicodeDecodeError:
            return False
    return False


class DocumentAIService:
    @staticmethod
    def compute_sha256(file_path: Path) -> str:
        sha256 = hashlib.sha256()
        with open(file_path, "rb") as f:
            for block in iter(lambda: f.read(65536), b""):
                sha256.update(block)
        return sha256.hexdigest()

    @staticmethod
    def ocr_image(file_path: Path) -> str:
        """Runs OCR on an image when tesseract is installed. Returns '' when
        OCR is unavailable — callers must treat empty text as UNREADABLE, not
        as healthy."""
        try:
            with Image.open(file_path) as image:
                return _ocr(image)
        except Exception:
            return ""

    @staticmethod
    def extract_text_from_file(file_path: Path, max_pages: int = 50) -> List[Dict[str, Any]]:
        """
        Extracts text page by page.
        Returns a list of dicts: [{"page": 1, "text": "..."}]
        Page caps bound pypdf decompression work (parser-abuse defence).
        """
        pages_content = []
        ext = file_path.suffix.lower()

        if ext == ".pdf" and HAS_PYPDF:
            try:
                reader = PdfReader(str(file_path))
                scans = 0
                annual_return = False
                for idx, page in enumerate(reader.pages[:max_pages]):
                    try:
                        text = (page.extract_text() or "").strip()
                    except Exception:
                        text = ""
                    if idx == 0:
                        annual_return = bool(re.search(r"\bMGT\s*[-–]?\s*7A?\b", text, re.I)
                                             and "Corporate Identification Number" in text)
                    method = "text"
                    # Fillable annual returns may have a text layer for labels only.
                    missing_registration = (
                        idx == 0 and "Corporate Identification Number" in text
                        and not re.search(PATTERNS["CIN"], text, re.I)
                    )
                    if len(text) < 20 or missing_registration:
                        method = "unreadable"
                        if scans < 8:
                            scans += 1
                            try:
                                scanned = _scan_page(file_path, idx).strip()
                                if (missing_registration and re.search(PATTERNS["CIN"], scanned, re.I)
                                        or len(scanned) > len(text)):
                                    text, method = scanned, "ocr"
                            except Exception:
                                pass
                    pages_content.append({"page": idx + 1, "text": text, "method": method,
                                          "truncated": len(reader.pages) > max_pages,
                                          "annual_return": annual_return})
            except Exception as e:
                pages_content.append({"page": 1, "text": f"[Error reading PDF: {e}]"})
        elif ext in {".png", ".jpg", ".jpeg"}:
            text = DocumentAIService.ocr_image(file_path)
            pages_content.append({"page": 1, "text": text.strip(), "method": "ocr" if text else "unreadable"})
        elif ext in {".txt", ".csv"}:
            try:
                with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                    pages_content.append({"page": 1, "text": f.read().strip()})
            except Exception as e:
                pages_content.append({"page": 1, "text": f"[Error reading text file: {e}]"})
        elif ext == ".json":
            try:
                with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                    data = json.load(f)
                pages_content.append({"page": 1, "text": json.dumps(data, indent=2)[:100000]})
            except Exception as e:
                pages_content.append({"page": 1, "text": f"[Error reading JSON: {e}]"})
        else:
            # Fallback for unknown formats
            pages_content.append({"page": 1, "text": ""})

        return pages_content

    @staticmethod
    def is_unreadable(pages_content: List[Dict[str, Any]]) -> bool:
        """True when no page yielded meaningful text (scanned image without OCR,
        encrypted PDF, empty file, ...). Reader-error placeholders also count as
        unreadable — error text must never be scored as a healthy document."""
        for p in pages_content:
            text = (p.get("text") or "").strip()
            if text.startswith("[Error reading"):
                continue
            if len(text) >= 20:
                return False
        return True

    @staticmethod
    def extract_entities_with_provenance(pages_content: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Extracts structured entities with provenance (AC2: page number + snippet + confidence).
        """
        extracted = []
        seen = set()

        for page_data in pages_content:
            page_num = page_data["page"]
            text = page_data["text"]
            if not text or (page_data.get("annual_return") and page_num != 1):
                # MGT-7 schedules include subsidiaries, transfer agents and other parties.
                # Keep their text available, but don't assign their fields to the filer.
                continue

            # 1. Regex Extraction
            for entity_type, pattern in PATTERNS.items():
                for match in re.finditer(pattern, text, re.IGNORECASE):
                    val = match.group(1).strip()
                    if entity_type == "ACCOUNT_HOLDER":
                        context = text[max(0, match.start() - 100):match.start(1)]
                        if (not re.search(r"\b(?:bank|account|a/c|ifsc)\b", context, re.I)
                                or val.casefold() in {"them", "him", "her", "you", "the company"}):
                            continue
                    if entity_type == "AMOUNT" and re.match(r"[:A-Za-z0-9]", text[match.end():]):
                        continue
                    key = (entity_type, val.upper())
                    if key in seen:
                        continue
                    seen.add(key)

                    # Extract context snippet (surrounding 40 characters)
                    start_pos = max(0, match.start() - 30)
                    end_pos = min(len(text), match.end() + 30)
                    snippet = text[start_pos:end_pos].replace("\n", " ").strip()

                    extracted.append({
                        "entity_type": entity_type,
                        "entity_value": val.upper() if entity_type in ["GSTIN", "PAN", "CIN", "IFSC"] else val,
                        "confidence_score": 0.98 if entity_type in ["GSTIN", "PAN", "CIN"] else 0.90,
                        "page_number": page_num,
                        "snippet": f"...{snippet}..."
                    })

            # 2. Extract Legal / Trade Name
            name_match = re.search(r"(?:Legal Name of Business|Name of Business|Legal Name|Company Name|Name of the company)[\s:]+([A-Za-z0-9 &.,'-]{3,100}?(?:Pvt\.?\s*Ltd\.?|Private Limited|Limited|Ltd\.?|LLP|Corporation|Enterprises|Packaging)\b)", text, re.IGNORECASE)
            if name_match:
                company_name = name_match.group(1).strip()
                extracted.append({
                    "entity_type": "LEGAL_NAME",
                    "entity_value": company_name,
                    "confidence_score": 0.92,
                    "page_number": page_num,
                    "snippet": f"...{name_match.group(0)}..."
                })

            # 3. Extract Directors / Key Persons
            director_match = re.findall(r"(?:Director|Partner|Authorised Signatory|Proprietor)[ \t]*:[ \t]*([A-Z][a-z]+(?:[ \t]+[A-Z][a-z]+){1,3})", text)
            for d in director_match:
                extracted.append({
                    "entity_type": "DIRECTOR",
                    "entity_value": d.strip(),
                    "confidence_score": 0.88,
                    "page_number": page_num,
                    "snippet": f"Director/Signatory: {d.strip()}"
                })

        return extracted

    @classmethod
    def extract_entities(cls, text: str) -> List[Dict[str, Any]]:
        """Extracts structured statutory entities directly from raw text."""
        pages = [{"page": 1, "text": text}]
        results = cls.extract_entities_with_provenance(pages)
        return [{"type": r["entity_type"], "value": r["entity_value"], "confidence": r["confidence_score"]} for r in results]

document_ai_service = DocumentAIService()
