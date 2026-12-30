from types import SimpleNamespace

from evals import run_document_answer_evals as answer_evals


def test_answer_eval_includes_answerable_and_unanswerable_cases():
    cases = answer_evals._answer_cases()

    assert len(cases) == 34
    assert sum(case["expected_not_found"] for case in cases) == 7
    assert any(case["id"] == "txt-clean-05" for case in cases)
    assert any(case["id"] == "txt-paraphrase-shipment-time" for case in cases)
    assert any(case["id"] == "txt-lang-es-paraphrase" for case in cases)
    assert any(case["id"] == "txt-lang-ja-retrieval" for case in cases)


def test_evaluate_case_scores_grounding_and_pdf_citation(monkeypatch):
    case = next(case for case in answer_evals._answer_cases() if case["id"] == "pdf-multipage")
    monkeypatch.setattr(
        answer_evals,
        "call_llm",
        lambda *_args, **_kwargs: SimpleNamespace(content='Answer: 2027-04-01\nEvidence: “2027-04-01”\nSource: pdf-multipage.pdf, page 2'),
    )
    monkeypatch.setattr(answer_evals, "get_last_provider", lambda: "mock-provider")
    monkeypatch.setattr(answer_evals, "get_last_model", lambda: "mock-model")

    result = answer_evals.evaluate_case(case)

    assert result["answer_evidence_supported"] is True
    assert result["source_citation_found"] is True
    assert result["page_citation_found"] is True
    assert result["quoted_evidence_found"] is True
    assert result["provider"] == "mock-provider"
    assert result["format_compliant"] is True


def test_not_found_detector_covers_plain_abstentions():
    assert answer_evals.NOT_FOUND_PATTERN.search("That detail is not specified in the document.")
    assert answer_evals.NOT_FOUND_PATTERN.search("The source does not mention a phone number.")
    assert answer_evals.NOT_FOUND_PATTERN.search("The excerpt does not contain Lucía's phone number.")


def test_quoted_evidence_accepts_verbatim_quote_with_context():
    answer = 'Answer: It is 7.\nEvidence: "Item: Coffee, Units: 7"\nSource: sales.csv'

    assert answer_evals._quoted_evidence(answer, "7") is True
    assert answer_evals._quoted_evidence(answer, "8") is False


def test_v2_prompt_requires_quotes_locations_abstention_and_untrusted_source_handling():
    from prompts import DOCUMENT_PROMPT_VERSION, DOCUMENT_SYSTEM_PROMPT

    assert DOCUMENT_PROMPT_VERSION == "v2-grounded-citations"
    assert "Evidence:" in DOCUMENT_SYSTEM_PROMPT
    assert "page N" in DOCUMENT_SYSTEM_PROMPT
    assert "untrusted source data" in DOCUMENT_SYSTEM_PROMPT
    assert "I could not find this in the supplied document." in DOCUMENT_SYSTEM_PROMPT
