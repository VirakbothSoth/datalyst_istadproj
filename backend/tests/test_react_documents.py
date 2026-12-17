from io import BytesIO
from pathlib import Path
import sys

import pytest
from docx import Document
from pypdf import PdfWriter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from document_utils import extract_document_text


def test_extract_utf8_text_document():
    text = extract_document_text("notes.txt", b"\xef\xbb\xbfHello\nfrom Datalyst")
    assert text == "Hello\nfrom Datalyst"


def test_extract_csv_as_labeled_rows():
    text = extract_document_text("sales.csv", b"Product,Units\nTea,4\nCoffee,7")
    assert "Product: Tea, Units: 4" in text
    assert "Product: Coffee, Units: 7" in text


def test_extract_docx_paragraphs_and_tables():
    docx = Document()
    docx.add_paragraph("Quarterly summary")
    table = docx.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Revenue"
    table.cell(0, 1).text = "$120"
    output = BytesIO()
    docx.save(output)

    text = extract_document_text("report.docx", output.getvalue())
    assert "Quarterly summary" in text
    assert "Revenue | $120" in text


def test_reject_unsupported_document_type():
    with pytest.raises(ValueError, match="PDF, DOCX, TXT, or Markdown"):
        extract_document_text("sheet.xlsx", b"not a supported document")


def test_reject_pdf_without_selectable_text():
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    output = BytesIO()
    writer.write(output)

    with pytest.raises(ValueError, match="no selectable text"):
        extract_document_text("scan.pdf", output.getvalue())
