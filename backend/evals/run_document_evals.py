"""Model-free document extraction and evidence-availability evaluation."""
from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from docx import Document

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from document_utils import extract_document  # noqa: E402

CASES_PATH = Path(__file__).with_name("document_cases.json")
BASELINE_PATH = Path(__file__).with_name("document_baseline.json")


def _pdf_bytes(pages: list[str], rotate: int = 0, two_columns: bool = False) -> bytes:
    """Create a small searchable PDF using only standard PDF text objects."""
    objects: list[bytes] = []
    page_ids = [3 + index * 2 for index in range(len(pages))]
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode())
    for index, page_text in enumerate(pages):
        page_id = page_ids[index]
        content_id = page_id + 1
        page_object = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {3 + len(pages) * 2} 0 R >> >> "
            f"/Contents {content_id} 0 R /Rotate {rotate} >>"
        )
        lines = page_text.splitlines() if page_text else []
        commands = ["BT", "/F1 12 Tf", "50 750 Td"]
        for line_number, line in enumerate(lines):
            if two_columns and " || " in line:
                for column_index, column in enumerate(line.split(" || ", 1)):
                    safe = column.encode("ascii", "replace").decode("ascii")
                    escaped = safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
                    commands.extend((f"1 0 0 1 {50 if column_index == 0 else 320} {750 - line_number * 22} Tm", f"({escaped}) Tj"))
            else:
                safe = line.encode("ascii", "replace").decode("ascii")
                escaped = safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
                if line_number:
                    commands.append("0 -16 Td")
                commands.append(f"({escaped}) Tj")
        commands.append("ET")
        stream = "\n".join(commands).encode("ascii")
        objects.append(page_object.encode())
        objects.append(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{index} 0 obj\n".encode())
        pdf.extend(obj)
        pdf.extend(b"\nendobj\n")
    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n".encode())
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode())
    pdf.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode()
    )
    return bytes(pdf)


def _docx_bytes(case: dict) -> bytes:
    document = Document()
    if case.get("docx_heading"):
        document.add_paragraph(case["docx_heading"], style="Heading 1")
    if case.get("docx_paragraph"):
        document.add_paragraph(case["docx_paragraph"])
    if case.get("docx_paragraph_repeat"):
        document.add_paragraph(case["docx_paragraph_repeat"] * case["repeat_count"])
    for item in case.get("docx_list", []):
        document.add_paragraph(item, style="List Bullet")
    if case.get("docx_table"):
        rows = case["docx_table"]
        table = document.add_table(rows=len(rows), cols=len(rows[0]))
        for row_index, row in enumerate(rows):
            for column_index, value in enumerate(row):
                table.cell(row_index, column_index).text = value
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def _document_bytes(case: dict) -> tuple[str, bytes]:
    extension = case["format"]
    filename = f"{case['id']}.{extension}"
    if "raw_hex" in case:
        return filename, bytes.fromhex(case["raw_hex"])
    if extension in {"txt", "md", "csv"}:
        content = case.get("content", "")
        if "repeat" in case:
            content = case["repeat"] * case["repeat_count"]
        return filename, content.encode("utf-8")
    if extension == "docx":
        return filename, _docx_bytes(case)
    if extension == "pdf":
        if case.get("blank_pages"):
            from pypdf import PdfWriter

            writer = PdfWriter()
            for _ in range(case["blank_pages"]):
                writer.add_blank_page(width=612, height=792)
            output = BytesIO()
            writer.write(output)
            return filename, output.getvalue()
        pages = case.get("pages", [case.get("content", "")])
        return filename, _pdf_bytes(pages, case.get("rotate", 0), case.get("layout") == "two_columns")
    raise ValueError(f"Unsupported fixture format: {extension}")


def load_cases() -> list[dict]:
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    if len(cases) < 30 or len(cases) > 50:
        raise ValueError("The document eval set must contain 30–50 cases.")
    if len({case["id"] for case in cases}) != len(cases):
        raise ValueError("Document eval case IDs must be unique.")
    return cases


def evaluate_case(case: dict) -> dict:
    filename, content = _document_bytes(case)
    result = {
        "id": case["id"],
        "format": case["format"],
        "category": case["category"],
        "expected_error": case.get("expected_error"),
        "expected_error_matched": False,
        "parse_succeeded": False,
        "content_fragments_expected": len(case.get("expected", [])),
        "content_fragments_found": 0,
        "answer_evidence_expected": bool(case.get("answer_evidence")),
        "answer_evidence_found": False,
        "warning_expected": bool(case.get("warning_contains")),
        "warning_found": False,
        "diagnostics_complete": False,
        "page_count_expected": case.get("page_count"),
        "page_count_actual": None,
        "error": None,
    }
    try:
        pdf_logger = logging.getLogger("pypdf")
        previous_log_level = pdf_logger.level
        pdf_logger.setLevel(logging.CRITICAL)
        try:
            text, diagnostic = extract_document(filename, content)
        finally:
            pdf_logger.setLevel(previous_log_level)
        result["parse_succeeded"] = True
        result["content_fragments_found"] = sum(fragment in text for fragment in case.get("expected", []))
        evidence = case.get("answer_evidence")
        result["answer_evidence_found"] = bool(evidence and evidence in text)
        warnings = " ".join(diagnostic["warnings"]).lower()
        result["warning_found"] = bool(case.get("warning_contains") and case["warning_contains"].lower() in warnings)
        result["diagnostics_complete"] = all(
            key in diagnostic
            for key in ("detected_type", "page_count", "extraction_method", "confidence", "warnings", "character_count")
        )
        result["page_count_actual"] = diagnostic["page_count"]
        result["diagnostic"] = diagnostic
        if case.get("page_count") is not None:
            result["page_count_matched"] = diagnostic["page_count"] == case["page_count"]
    except ValueError as error:
        message = str(error)
        result["error"] = message
        expected_error = case.get("expected_error")
        result["expected_error_matched"] = bool(expected_error and expected_error.lower() in message.lower())
    except Exception as error:  # Capture unexpected extractor failures as eval results.
        result["error"] = f"Unexpected {type(error).__name__}: {error}"
    return result


def run_evaluation() -> dict:
    cases = load_cases()
    results = [evaluate_case(case) for case in cases]
    parse_expectations = [case.get("expected_error") is None for case in cases]
    parse_correct = [
        result["parse_succeeded"] if should_parse else result["expected_error_matched"]
        for result, should_parse in zip(results, parse_expectations)
    ]
    expected_fragments = sum(result["content_fragments_expected"] for result in results)
    found_fragments = sum(result["content_fragments_found"] for result in results)
    expected_evidence = [result for result in results if result["answer_evidence_expected"]]
    expected_warnings = [result for result in results if result["warning_expected"]]
    page_cases = [result for result in results if result["page_count_expected"] is not None]
    parsed = [result for result in results if result["parse_succeeded"]]
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "evaluation": "document extraction and evidence availability; no LLM call",
        "case_count": len(cases),
        "summary": {
            "expected_parse_outcome_accuracy": sum(parse_correct) / len(cases),
            "content_fragment_recall": found_fragments / expected_fragments if expected_fragments else 0,
            "answer_evidence_availability": sum(item["answer_evidence_found"] for item in expected_evidence) / len(expected_evidence) if expected_evidence else 0,
            "diagnostic_completeness": sum(item["diagnostics_complete"] for item in parsed) / len(parsed) if parsed else 0,
            "expected_warning_recall": sum(item["warning_found"] for item in expected_warnings) / len(expected_warnings) if expected_warnings else None,
            "page_count_accuracy": sum(item.get("page_count_matched", False) for item in page_cases) / len(page_cases) if page_cases else None,
            "unexpected_errors": sum(bool(item["error"] and not item["expected_error_matched"]) for item in results),
            "llm_answer_accuracy": None,
            "citation_accuracy": None,
        },
        "results": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=BASELINE_PATH, help="JSON file to save evaluation results.")
    args = parser.parse_args()
    report = run_evaluation()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Document cases: {report['case_count']}")
    for metric, value in report["summary"].items():
        shown = "not measured" if value is None else f"{value:.1%}" if isinstance(value, float) else value
        print(f"{metric}: {shown}")
    print(f"Saved: {args.output.relative_to(ROOT_DIR) if args.output.is_relative_to(ROOT_DIR) else args.output}")


if __name__ == "__main__":
    main()
