from types import SimpleNamespace

from evals import run_evals


def test_cases_have_expected_structure():
    cases = run_evals.load_cases()

    assert len(cases) == 14
    assert sum(case["expected_tool"] is None for case in cases) == 2
    assert all(
        {"question", "expected_tool", "expected_answer_contains"}
        <= case.keys()
        for case in cases
    )


def test_evaluate_case_compares_actual_outputs(monkeypatch):
    result = SimpleNamespace(
        final_answer="The total quantity is 81.",
        tool_calls=[{"name": "query_data"}],
        rounds_used=2,
        provider="gemini",
        model="gemini-primary",
    )
    monkeypatch.setattr(run_evals, "run_agent", lambda *_args: result)

    evaluated = run_evals.evaluate_case(
        {
            "question": "Total quantity?",
            "expected_tool": "query_data",
            "expected_answer_contains": 81,
        },
        df=None,
    )

    assert evaluated["expected_tool_called"] is True
    assert evaluated["answer_contains_expected"] is True
    assert evaluated["rounds_used"] == 2
    assert evaluated["provider"] == "gemini"
    assert evaluated["model"] == "gemini-primary"


def test_evaluate_case_records_errors(monkeypatch):
    def fail(*_args):
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr(run_evals, "run_agent", fail)

    evaluated = run_evals.evaluate_case(
        {
            "question": "Describe the data",
            "expected_tool": "describe_dataset",
            "expected_answer_contains": "50",
        },
        df=None,
    )

    assert evaluated["error"] == "provider unavailable"
    assert evaluated["expected_tool_called"] is False
    assert evaluated["answer_contains_expected"] is False


def test_main_accepts_provider_option(monkeypatch):
    evaluation = {
        "model": "gemini-test",
        "cases_run": 1,
        "summary": {},
        "results": [],
    }
    captured = {}

    def fake_run_evaluation(model, limit, provider):
        captured["model"] = model
        captured["limit"] = limit
        captured["provider"] = provider
        return evaluation

    monkeypatch.setattr(
        run_evals,
        "run_evaluation",
        fake_run_evaluation,
    )
    monkeypatch.setattr(
        run_evals,
        "print_summary",
        lambda _evaluation: None,
    )
    monkeypatch.setattr(
        run_evals,
        "save_results",
        lambda _evaluation: "result.json",
    )

    run_evals.main(["--provider", "groq", "--limit", "1"])

    assert captured == {"model": None, "limit": 1, "provider": "groq"}
