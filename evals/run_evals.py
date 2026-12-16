import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import config
from agent import run_agent
from tools import load_csv


EVALS_DIR = Path(__file__).resolve().parent
CASES_PATH = EVALS_DIR / "cases.json"
RESULTS_DIR = EVALS_DIR / "results"


def load_cases():
    with CASES_PATH.open(encoding="utf-8") as case_file:
        cases = json.load(case_file)

    if not isinstance(cases, list):
        raise ValueError("cases.json must contain a JSON list")

    required_keys = {
        "question",
        "expected_tool",
        "expected_answer_contains",
    }
    for index, case in enumerate(cases, start=1):
        missing = required_keys - case.keys()
        if missing:
            raise ValueError(
                f"Case {index} is missing keys: "
                f"{', '.join(sorted(missing))}"
            )
    return cases


def evaluate_case(case, df, provider="auto"):
    """Run one case and compare actual outputs to its expectations."""
    try:
        options = (
            {} if provider == "auto"
            else {"preferred_provider": provider}
        )
        result = run_agent(case["question"], df, **options)
        actual_tool_names = [
            call["name"] for call in result.tool_calls
        ]
        expected_tool = case["expected_tool"]

        if expected_tool is None:
            expected_tool_called = len(actual_tool_names) == 0
        else:
            expected_tool_called = expected_tool in actual_tool_names

        expected_text = str(case["expected_answer_contains"])
        answer_contains_expected = expected_text in result.final_answer

        return {
            "question": case["question"],
            "expected_tool": expected_tool,
            "expected_answer_contains": case[
                "expected_answer_contains"
            ],
            "actual_tool_names": actual_tool_names,
            "expected_tool_called": expected_tool_called,
            "answer_contains_expected": answer_contains_expected,
            "final_answer": result.final_answer,
            "rounds_used": result.rounds_used,
            "provider": result.provider,
            "model": result.model,
            "error": None,
        }
    except Exception as error:
        return {
            "question": case["question"],
            "expected_tool": case["expected_tool"],
            "expected_answer_contains": case[
                "expected_answer_contains"
            ],
            "actual_tool_names": [],
            "expected_tool_called": False,
            "answer_contains_expected": False,
            "final_answer": "",
            "rounds_used": 0,
            "provider": None,
            "model": None,
            "error": str(error),
        }


def run_evaluation(model=None, limit=None, provider="auto"):
    """Run cases and return summary values for the selected provider order."""
    if model:
        config.GEMINI_MODEL = model
    cases = load_cases()
    if limit is not None:
        cases = cases[:limit]

    df = load_csv(PROJECT_ROOT / "sample_data" / "sample_sales.csv")
    results = [evaluate_case(case, df, provider) for case in cases]

    total = len(results)
    tool_correct = sum(
        result["expected_tool_called"] for result in results
    )
    answer_correct = sum(
        result["answer_contains_expected"] for result in results
    )
    errors = sum(result["error"] is not None for result in results)
    average_rounds = (
        sum(result["rounds_used"] for result in results) / total
        if total
        else 0
    )

    return {
        "provider": provider,
        "model": model or config.GEMINI_MODEL,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "cases_total": len(load_cases()),
        "cases_run": total,
        "summary": {
            "tool_selection_accuracy": tool_correct / total if total else 0,
            "answer_accuracy": answer_correct / total if total else 0,
            "average_rounds": round(average_rounds, 2),
            "errors": errors,
        },
        "results": results,
    }


def print_summary(evaluation):
    print(
        f"Preferred provider: {evaluation['provider']} | "
        f"Configured Gemini primary model: {evaluation['model']} "
        f"({evaluation['cases_run']} cases)"
    )
    print("Case | Provider | Model | Tool OK | Answer OK | Rounds | Error")
    print("-" * 100)

    for index, result in enumerate(evaluation["results"], start=1):
        error = "yes" if result["error"] else "no"
        print(
            f"{index:4} | "
            f"{(result['provider'] or 'unknown'):8} | "
            f"{(result['model'] or 'unknown'):24.24} | "
            f"{str(result['expected_tool_called']).lower():7} | "
            f"{str(result['answer_contains_expected']).lower():9} | "
            f"{result['rounds_used']:6} | "
            f"{error}"
        )

    summary = evaluation["summary"]
    print("-" * 100)
    print(
        f"Tool selection accuracy: "
        f"{summary['tool_selection_accuracy']:.0%}"
    )
    print(f"Answer accuracy: {summary['answer_accuracy']:.0%}")
    print(f"Average rounds: {summary['average_rounds']:.2f}")
    print(f"Errors: {summary['errors']}")


def save_results(evaluation):
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output_path = RESULTS_DIR / f"{evaluation['provider']}_{timestamp}.json"
    with output_path.open("w", encoding="utf-8") as output_file:
        json.dump(evaluation, output_file, indent=2)
    return output_path


def positive_int(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("limit must be at least 1")
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Run the Data Analyst Agent evaluation cases."
    )
    parser.add_argument(
        "--model",
        help="Override the configured Gemini primary model.",
    )
    parser.add_argument(
        "--provider",
        choices=["gemini", "groq", "auto"],
        default="auto",
        help="Preferred provider; auto uses PROVIDER_ORDER as configured.",
    )
    parser.add_argument(
        "--limit",
        type=positive_int,
        help="Run only the first N cases.",
    )
    args = parser.parse_args(argv)

    evaluation = run_evaluation(args.model, args.limit, args.provider)
    print_summary(evaluation)
    output_path = save_results(evaluation)
    print(f"Saved results to {output_path}")


if __name__ == "__main__":
    main()