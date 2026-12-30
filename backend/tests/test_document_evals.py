from evals import run_document_evals


def test_document_eval_set_has_30_varied_cases():
    cases = run_document_evals.load_cases()
    categories = {case["category"] for case in cases}

    assert len(cases) == 30
    assert {"clean_text", "non_english", "table", "multi_column", "long_text", "malformed", "scan", "rotated"} <= categories


def test_generated_two_column_pdf_retains_expected_answer_evidence():
    case = next(case for case in run_document_evals.load_cases() if case["id"] == "pdf-columns")

    result = run_document_evals.evaluate_case(case)

    assert result["parse_succeeded"] is True
    assert result["content_fragments_found"] == result["content_fragments_expected"]
    assert result["answer_evidence_found"] is True
