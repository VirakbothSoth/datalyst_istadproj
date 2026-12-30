"""Text extraction helpers for documents stored by the React API."""
from __future__ import annotations

import csv
from io import BytesIO, StringIO
from pathlib import Path
import re
from zipfile import ZipFile, is_zipfile

MAX_EXTRACTED_CHARACTERS = 1_000_000
MAX_UPLOAD_BYTES = 15 * 1024 * 1024
MAX_DOCX_UNCOMPRESSED_BYTES = 30 * 1024 * 1024
MAX_PDF_PAGES = 500
EXTRACTOR_VERSION = 1
SUPPORTED_EXTENSIONS = {".csv", ".pdf", ".docx", ".txt", ".md"}


def extract_document_text(filename: str, content: bytes) -> str:
    """Extract readable text; retained as a compatibility wrapper."""
    return extract_document(filename, content)[0]


def extract_document(filename: str, content: bytes) -> tuple[str, dict]:
    """Extract text and return per-file diagnostics for the upload UI/API."""
    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise ValueError(f"Choose a PDF, DOCX, TXT, or Markdown file ({supported}).")
    if len(content) > MAX_UPLOAD_BYTES:
        raise ValueError("Documents must be 15 MB or smaller.")

    warnings = []
    page_count = None
    method = "utf-8 text decode"
    if extension in {".txt", ".md", ".csv"}:
        try:
            decoded = content.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ValueError("Text and CSV documents must use UTF-8 encoding.") from error
        if extension == ".csv":
            method = "CSV row extraction"
            rows = list(csv.reader(StringIO(decoded)))
            if not rows:
                raise ValueError("This CSV does not contain any rows.")
            headers = rows[0]
            text = "\n".join(
                ", ".join(f"{header}: {value}" for header, value in zip(headers, row))
                for row in rows[1:]
            ) or ", ".join(headers)
        else:
            text = decoded
    elif extension == ".pdf":
        from pypdf import PdfReader

        try:
            reader = PdfReader(BytesIO(content))
            if reader.is_encrypted:
                try:
                    decrypted = reader.decrypt("")
                except Exception:
                    decrypted = 0
                if not decrypted:
                    raise ValueError("This PDF is password-protected. Remove its password and upload it again.")
                warnings.append("The PDF is encrypted but opened with an empty password.")
            page_count = len(reader.pages)
            if page_count > MAX_PDF_PAGES:
                raise ValueError("This PDF has more than 500 pages. Split it into smaller files and upload again.")
            method = "pypdf text extraction"
            pages = []
            for page_number, page in enumerate(reader.pages, start=1):
                # Keep line boundaries for headings and lists while normalizing
                # spacing noise within each extracted line.
                if int(page.get("/Rotate", 0) or 0) % 360:
                    warnings.append(f"Page {page_number} is rotated; text was extracted without changing page orientation.")
                page_text = "\n".join(
                    re.sub(r"[ \t]+", " ", line).strip()
                    for line in (page.extract_text() or "").splitlines()
                    if line.strip()
                )
                if len(page_text) < 20:
                    warnings.append(f"Page {page_number} has little selectable text; it may be scanned or image-only.")
                if page_text:
                    pages.append(f"[Page {page_number}]\n{page_text}")
            text = "\n\n".join(pages)
        except ValueError:
            raise
        except Exception as error:
            raise ValueError("Could not read this PDF.") from error
        if not text.strip():
            raise ValueError("This PDF has no selectable text. Scanned PDFs are not supported yet.")
    else:
        from docx import Document
        try:
            if not is_zipfile(BytesIO(content)):
                raise ValueError("Could not read this DOCX document. The file may be corrupt or not a DOCX.")
            with ZipFile(BytesIO(content)) as archive:
                if sum(item.file_size for item in archive.infolist()) > MAX_DOCX_UNCOMPRESSED_BYTES:
                    raise ValueError("This DOCX expands beyond the 30 MB processing limit.")
            document = Document(BytesIO(content))
            method = "python-docx paragraph and table extraction"
            blocks = []
            for paragraph in document.paragraphs:
                value = paragraph.text.strip()
                if not value:
                    continue
                style_name = getattr(paragraph.style, "name", "") or ""
                if style_name.lower().startswith("heading"):
                    value = f"[{style_name}] {value}"
                elif style_name.lower().startswith("list"):
                    value = f"• {value}"
                blocks.append(value)
            for table in document.tables:
                warnings.append("DOCX table structure was flattened into rows; verify column relationships for complex tables.")
                for row in table.rows:
                    cells = [cell.text.strip() for cell in row.cells]
                    if any(cells):
                        blocks.append(" | ".join(cells))
            text = "\n\n".join(blocks)
        except ValueError:
            raise
        except Exception as error:
            raise ValueError("Could not read this DOCX document.") from error

    text = re.sub(r"\r\n?", "\n", text).strip()
    if not text:
        raise ValueError("This document does not contain readable text.")
    if len(text) > MAX_EXTRACTED_CHARACTERS:
        raise ValueError("Extracted document text must be 1 million characters or less.")
    if extension == ".pdf" and _text_confidence(text) == "low":
        warnings.append("Text extraction may be incomplete. Check pages flagged as scanned or fragmented before relying on answers.")
    if extension == ".docx":
        warnings.append("DOCX pagination is not available in this extractor; citations use document text rather than page numbers.")
    diagnostic = {
        "extractor_version": EXTRACTOR_VERSION,
        "detected_type": extension.lstrip("."),
        "page_count": page_count,
        "extraction_method": method,
        "confidence": _text_confidence(text),
        "warnings": list(dict.fromkeys(warnings)),
        "character_count": len(text),
    }
    return text, diagnostic


def _text_confidence(text: str) -> str:
    words = re.findall(r"\b\w+\b", text)
    if len(text.strip()) < 100 or (len(words) >= 20 and sum(len(word) == 1 for word in words) / len(words) > 0.45):
        return "low"
    return "high"
