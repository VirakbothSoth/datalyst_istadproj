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


def test_ensure_sample_document_deduplicates_existing_samples(monkeypatch):
    import chat_store

    executed = []

    class FakeCursor:
        def execute(self, sql, params=None):
            executed.append((" ".join(sql.split()), params))

        def fetchall(self):
            last_sql = executed[-1][0]
            if "WHERE fingerprint = ANY" in last_sql:
                return [
                    {"id": "11111111-1111-1111-1111-111111111111", "name": "Sample sales data.csv"},
                    {"id": "22222222-2222-2222-2222-222222222222", "name": "Sample sales data.csv"},
                ]
            return [
                {
                    "id": "11111111-1111-1111-1111-111111111111",
                    "name": "Sample sales data.csv",
                    "mime_type": "text/csv",
                    "fingerprint": "lf-hash",
                    "size_bytes": 120,
                    "created_at": None,
                }
            ]

    monkeypatch.setattr(chat_store, "_run", lambda op: op(FakeCursor()))

    rows = chat_store.ensure_sample_document(
        name="Sample sales data.csv",
        mime_type="text/csv",
        raw_fingerprint="crlf-hash",
        normalized_fingerprint="lf-hash",
        file_data=b"a,b\n1,2\n",
        extracted_text="a: 1, b: 2",
    )

    assert len(rows) == 1
    assert any("DELETE FROM datalyst_documents WHERE id = ANY" in sql for sql, _ in executed)
    assert not any("INSERT INTO datalyst_documents" in sql for sql, _ in executed)

