"""Run model-backed answer and citation evaluations on the synthetic corpus."""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from api import _document_context  # noqa: E402
from document_utils import extract_document  # noqa: E402
from evals import run_document_evals  # noqa: E402
from llm import LLMProviderError, call_llm, get_last_model, get_last_provider  # noqa: E402
from prompts import DOCUMENT_PROMPT_VERSION, DOCUMENT_SYSTEM_PROMPT  # noqa: E402

CASES_PATH = Path(__file__).with_name("document_cases.json")
UNANSWERABLE_PATH = Path(__file__).with_name("document_unanswerable_cases.json")
RESULTS_DIR = Path(__file__).with_name("results")
BASELINE_PATH = Path(__file__).with_name("document_answer_v2.json")
NOT_FOUND_PATTERN = re.compile(
    r"\b(?:not found|not stated|not specified|isn't specified|doesn't mention|"
    r"does not mention|not provided|can't determine|cannot determine|"
    r"couldn't find|could not find|unable to find|unable to answer|no information|"
    r"not in (?:the )?(?:document|file|source)|(?:does not|doesn't|do not|don't) contain(?:s)?\b)\b",
    re.IGNORECASE,
)


def _normalize(value: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", value.casefold()).split())


def _quoted_evidence(answer: str, evidence: str) -> bool:
    evidence_block = re.search(
        r"^Evidence:\s*(.*?)(?=\n\s*(?:Answer|Source):|\Z)",
        answer,
        re.IGNORECASE | re.MULTILINE | re.DOTALL,
    )
    if not evidence_block:
        return False
    quote_pattern = re.compile(r'"([^"\n]*(?:\n[^"\n]*)*)"|“(.*?)”|‘(.*?)’|\uFFFD(.*?)\uFFFD', re.DOTALL)
    quotes = [part for group in quote_pattern.findall(evidence_block.group(1)) for part in group if part]
    normalized_evidence = _normalize(evidence)
    return any(normalized_evidence in _normalize(quote) for quote in quotes)


def _page_cited(answer: str, page: int | None) -> bool:
    if page is None:
        return False
    return bool(re.search(rf"\b(?:page|p\.?|pg\.?)\s*{page}\b", answer, re.IGNORECASE))


def _format_compliant(answer: str) -> bool:
    return all(re.search(rf"^{label}:\s*.+$", answer, re.IGNORECASE | re.MULTILINE) for label in ("Answer", "Evidence", "Source"))


def _answer_cases() -> list[dict]:
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    answerable = [
        {**case, "expected_not_found": False}
        for case in cases
        if case.get("question") and case.get("answer_evidence")
    ]
    unanswerable = json.loads(UNANSWERABLE_PATH.read_text(encoding="utf-8"))
    case_by_id = {case["id"]: case for case in cases}
    for item in unanswerable:
        referenced = case_by_id[item["document_case"]]
        answerable.append({**referenced, **item, "expected_not_found": True})
    return answerable


def _score_answer(result: dict, case: dict, answer: str) -> dict:
    expected_terms = case.get("expected_answer_terms") or [case["answer_evidence"]]
    expected_terms = [str(term) for term in expected_terms]
    normalized_answer = _normalize(answer)
    found = [term for term in expected_terms if _normalize(term) in normalized_answer]
    filename = result["document"]
    result.update({
        "expected_answer_terms": expected_terms,
        "answer_terms_found": found,
        "answer_evidence_supported": len(found) == len(expected_terms),
        "source_citation_found": _normalize(Path(filename).stem) in normalized_answer,
        "expected_page": None if case["expected_not_found"] else case.get("answer_page"),
        "page_citation_found": (
            _page_cited(answer, case.get("answer_page"))
            if not case["expected_not_found"] and case.get("answer_page") is not None
            else None
        ),
        "quoted_evidence_found": all(
            _quoted_evidence(answer, str(term))
            for term in (case.get("quote_evidence_terms") or [case["answer_evidence"]])
        ),
        "not_found_path_used": bool(NOT_FOUND_PATTERN.search(answer)),
        "format_compliant": _format_compliant(answer),
    })
    return result


def _messages(case: dict) -> tuple[list[dict], str]:
    filename, content = run_document_evals._document_bytes(case)
    text, _diagnostic = extract_document(filename, content)
    context = _document_context([{"name": filename, "extracted_text": text}], case["question"])
    messages = [
        {"role": "system", "content": DOCUMENT_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"Question: {case['question']}\n\nDocument excerpts (source data):\n{context}",
        },
    ]
    return messages, filename


def evaluate_case(case: dict, provider: str = "auto") -> dict:
    messages, filename = _messages(case)
    expected_terms = case.get("expected_answer_terms") or [case["answer_evidence"]]
    expected_terms = [str(term) for term in expected_terms]
    result = {
        "id": case["id"],
        "document": filename,
        "question": case["question"],
        "expected_not_found": case["expected_not_found"],
        "expected_answer_terms": expected_terms,
        "answer_terms_found": [],
        "answer_evidence_supported": False,
        "source_citation_expected": True,
        "source_citation_found": False,
        "expected_page": case.get("answer_page"),
        "page_citation_found": None,
        "quoted_evidence_found": False,
        "not_found_path_used": False,
        "provider": None,
        "model": None,
        "latency_seconds": None,
        "answer": None,
        "error": None,
    }
    try:
        started = time.perf_counter()
        response = call_llm(messages, preferred_provider=None if provider == "auto" else provider)
        result["latency_seconds"] = time.perf_counter() - started
        answer = response.content or ""
        result["answer"] = answer
        result["provider"] = get_last_provider()
        result["model"] = get_last_model()
        _score_answer(result, case, answer)
    except LLMProviderError as error:
        result["error"] = str(error)
    return result


def _summarize(results: list[dict], provider: str, prompt_version: str = DOCUMENT_PROMPT_VERSION) -> dict:
    answered = [item for item in results if item["answer"] is not None]
    answerable = [item for item in answered if not item["expected_not_found"]]
    unanswerable = [item for item in answered if item["expected_not_found"]]
    page_cases = [item for item in answerable if item["expected_page"] is not None]
    latencies = sorted(item["latency_seconds"] for item in answered if item["latency_seconds"] is not None)
    percentile = lambda values, p: values[max(0, min(len(values) - 1, round((len(values) - 1) * p)))] if values else None
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "prompt_version": prompt_version,
        "evaluation": "current document chat prompt and retrieval path; synthetic documents",
        "provider_preference": provider,
        "cases_total": len(results),
        "cases_answered": len(answered),
        "summary": {
            "answer_evidence_exact_match": sum(item["answer_evidence_supported"] for item in answerable) / len(answerable) if answerable else None,
            "source_citation_coverage": sum(item["source_citation_found"] for item in answerable) / len(answerable) if answerable else None,
            "page_citation_coverage": sum(item["page_citation_found"] for item in page_cases) / len(page_cases) if page_cases else None,
            "quoted_evidence_coverage": sum(item["quoted_evidence_found"] for item in answerable) / len(answerable) if answerable else None,
            "not_found_path_accuracy": sum(item["not_found_path_used"] for item in unanswerable) / len(unanswerable) if unanswerable else None,
            "format_compliance": sum(item["format_compliant"] for item in answered) / len(answered) if answered else None,
            "answerable_cases": len(answerable),
            "unanswerable_cases": len(unanswerable),
            "provider_errors": sum(item["error"] is not None for item in results),
            "latency_p50_seconds": percentile(latencies, 0.50),
            "latency_p95_seconds": percentile(latencies, 0.95),
        },
        "results": results,
    }


def run_evaluation(provider: str = "auto", limit: int | None = None, delay: float = 0.0) -> dict:
    cases = _answer_cases()
    if limit is not None:
        cases = cases[:limit]
    results = []
    for index, case in enumerate(cases):
        if index and delay:
            time.sleep(delay)
        results.append(evaluate_case(case, provider))
    return _summarize(results, provider)


def rescore_report(report: dict) -> dict:
    case_by_id = {case["id"]: case for case in _answer_cases()}
    for result in report["results"]:
        if result["answer"] is not None:
            case = case_by_id[result["id"]]
            _score_answer(result, case, result["answer"])
    return _summarize(
        report["results"],
        report["provider_preference"],
        report.get("prompt_version", "legacy-unversioned"),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("auto", "gemini", "groq"), default="auto")
    parser.add_argument("--limit", type=int, help="Run the first N answer cases.")
    parser.add_argument("--delay", type=float, default=0, help="Seconds to wait between provider requests.")
    parser.add_argument("--output", type=Path, help="Output JSON path (defaults to document_answer_v2.json).")
    parser.add_argument("--rescore", type=Path, help="Recompute scores from an existing result file without provider calls.")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be at least 1")
    if args.delay < 0:
        parser.error("--delay must not be negative")
    report = rescore_report(json.loads(args.rescore.read_text(encoding="utf-8"))) if args.rescore else run_evaluation(args.provider, args.limit, args.delay)
    output = args.output or BASELINE_PATH
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Model-backed cases answered: {report['cases_answered']}/{report['cases_total']}")
    for metric, value in report["summary"].items():
        if value is None:
            shown = "not measured"
        elif metric.endswith("_seconds"):
            shown = f"{value:.2f} seconds"
        elif isinstance(value, float):
            shown = f"{value:.1%}"
        else:
            shown = value
        print(f"{metric}: {shown}")
    print(f"Saved: {output}")


if __name__ == "__main__":
    main()
