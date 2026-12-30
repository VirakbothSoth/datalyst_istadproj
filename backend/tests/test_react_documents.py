from io import BytesIO
from pathlib import Path
import sys

import pytest
from docx import Document
from pypdf import PdfWriter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from document_utils import extract_document, extract_document_text
from api import _document_context


def test_extract_utf8_text_document():
    text = extract_document_text("notes.txt", b"\xef\xbb\xbfHello\nfrom Datalyst")
    assert text == "Hello\nfrom Datalyst"


@pytest.mark.parametrize("filename,content", [("empty.txt", b""), ("empty.md", b"  \n")])
def test_reject_empty_text_documents(filename, content):
    with pytest.raises(ValueError, match="does not contain readable text"):
        extract_document_text(filename, content)


def test_reject_corrupt_pdf_with_actionable_error():
    with pytest.raises(ValueError, match="Could not read this PDF"):
        extract_document_text("broken.pdf", b"not a PDF")


def test_reject_password_protected_pdf_with_actionable_error():
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.encrypt("secret")
    output = BytesIO()
    writer.write(output)

    with pytest.raises(ValueError, match="password-protected"):
        extract_document_text("locked.pdf", output.getvalue())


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


def test_docx_extraction_reports_diagnostics_and_preserves_headings_and_lists():
    docx = Document()
    docx.add_paragraph("Quarterly report heading", style="Heading 1")
    docx.add_paragraph("First important finding", style="List Bullet")
    docx.add_paragraph("This longer paragraph contains enough words to check the quality score and provide useful content for downstream retrieval.")
    output = BytesIO()
    docx.save(output)

    text, diagnostic = extract_document("report.docx", output.getvalue())
    assert "[Heading 1] Quarterly report heading" in text
    assert "• First important finding" in text
    assert diagnostic["detected_type"] == "docx"
    assert diagnostic["page_count"] is None
    assert diagnostic["extraction_method"] == "python-docx paragraph and table extraction"
    assert diagnostic["confidence"] == "high"
    assert any("pagination is not available" in warning for warning in diagnostic["warnings"])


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


def test_level_count_context_counts_heading_labels_not_prose_mentions():
    text = (
        "From L08 to L14 we focus on advanced topics. Finish L01-L08. "
        "L01: Python foundations. L02: Core ML. "
        "L02: repeated reference. Level 1 foundations. L14: Governance."
    )
    context = _document_context(
        [{"name": "syllabus.pdf", "extracted_text": text}],
        "There are 5 levels L01 through L05. How many levels are actually described?",
    )
    assert "heading inventory: L01, L02, L14" in context
    assert "L08" not in context.splitlines()[0]


def test_document_context_matches_unspaced_japanese_query_to_source():
    context = _document_context(
        [{"name": "notes.txt", "extracted_text": "担当者の記録\n\n責任者：佐藤\n\n日付：1月12日"}],
        "責任者は誰ですか？",
    )
    assert "責任者：佐藤" in context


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

