"""Text extraction helpers for documents stored by the React API."""
from __future__ import annotations

import csv
from io import BytesIO, StringIO
from pathlib import Path
import re

MAX_EXTRACTED_CHARACTERS = 1_000_000
SUPPORTED_EXTENSIONS = {".csv", ".pdf", ".docx", ".txt", ".md"}


def extract_document_text(filename: str, content: bytes) -> str:
    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise ValueError(f"Choose a PDF, DOCX, TXT, or Markdown file ({supported}).")

    if extension in {".txt", ".md", ".csv"}:
        try:
            decoded = content.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ValueError("Text and CSV documents must use UTF-8 encoding.") from error
        if extension == ".csv":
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
            pages = []
            for page_number, page in enumerate(reader.pages, start=1):
                # PDFs often encode every word or visual line as a separate
                # line. Collapse that layout noise so phrases and headings
                # remain searchable as normal prose.
                page_text = re.sub(r"\s+", " ", page.extract_text() or "").strip()
                if page_text:
                    pages.append(f"[Page {page_number}]\n{page_text}")
            text = "\n\n".join(pages)
        except Exception as error:
            raise ValueError("Could not read this PDF.") from error
        if not text.strip():
            raise ValueError("This PDF has no selectable text. Scanned PDFs are not supported yet.")
    else:
        from docx import Document

        try:
            document = Document(BytesIO(content))
            blocks = [paragraph.text.strip() for paragraph in document.paragraphs if paragraph.text.strip()]
            for table in document.tables:
                for row in table.rows:
                    cells = [cell.text.strip() for cell in row.cells]
                    if any(cells):
                        blocks.append(" | ".join(cells))
            text = "\n\n".join(blocks)
        except Exception as error:
            raise ValueError("Could not read this DOCX document.") from error

    text = re.sub(r"\r\n?", "\n", text).strip()
    if not text:
        raise ValueError("This document does not contain readable text.")
    if len(text) > MAX_EXTRACTED_CHARACTERS:
        raise ValueError("Extracted document text must be 1 million characters or less.")
    return text
