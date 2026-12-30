from types import SimpleNamespace

import pandas as pd

import agent


def tool_call_message(
    name="describe_dataset",
    arguments="{}",
    extra_content=None,
):
    function = SimpleNamespace(name=name, arguments=arguments)
    tool_call = SimpleNamespace(
        id="call_1",
        type="function",
        function=function,
        extra_content=extra_content,
    )
    return SimpleNamespace(
        role="assistant",
        content=None,
        tool_calls=[tool_call],
    )


def final_message(content="The dataset has 50 rows."):
    return SimpleNamespace(
        role="assistant",
        content=content,
        tool_calls=None,
    )


def test_agent_runs_tool_then_returns_final_answer(monkeypatch):
    responses = [
        tool_call_message(
            extra_content={
                "google": {
                    "thought_signature": "signature-value"
                }
            }
        ),
        final_message(),
    ]
    seen_messages = []

    def fake_call_llm(messages, tools):
        seen_messages.append(messages.copy())
        return responses.pop(0)

    monkeypatch.setattr(agent, "call_llm", fake_call_llm)
    monkeypatch.setattr(agent, "get_last_model", lambda: "gemini-primary")
    monkeypatch.setattr(agent, "get_last_provider", lambda: "gemini")

    df = pd.DataFrame(
        {"price": [10.0, 20.0], "region": ["North", "South"]}
    )
    result = agent.run_agent(
        "Describe the data",
        df,
        history=[{"role": "user", "content": "Earlier question"}],
    )

    assert result.final_answer == "The dataset has 50 rows."
    assert result.rounds_used == 2
    assert result.provider == "gemini"
    assert result.model == "gemini-primary"
    assert result.tool_calls[0]["name"] == "describe_dataset"
    assert seen_messages[0][0]["content"].startswith(agent.SYSTEM_PROMPT)
    assert "Dataset schema: 2 rows" in seen_messages[0][0]["content"]
    assert "price (float64)" in seen_messages[0][0]["content"]
    assert seen_messages[0][1]["content"] == "Earlier question"
    assert seen_messages[1][-1]["role"] == "tool"
    assert seen_messages[1][-1]["tool_call_id"] == "call_1"
    assert seen_messages[1][-2]["content"] == ""
    assert seen_messages[1][-2]["tool_calls"][0]["extra_content"] == {
        "google": {
            "thought_signature": "signature-value"
        }
    }


def test_agent_returns_tool_error_to_llm(monkeypatch):
    responses = [
        tool_call_message(
            name="query_data",
            arguments='{"column":"price","operation":"median"}',
        ),
        final_message("I used a valid operation."),
    ]
    seen_messages = []

    def fake_call_llm(messages, tools):
        seen_messages.append(messages.copy())
        return responses.pop(0)

    monkeypatch.setattr(agent, "call_llm", fake_call_llm)
    monkeypatch.setattr(agent, "get_last_model", lambda: "gemini-primary")
    monkeypatch.setattr(agent, "get_last_provider", lambda: "gemini")

    df = pd.DataFrame({"price": [10.0, 20.0]})
    result = agent.run_agent("Calculate the median", df)

    assert result.final_answer == "I used a valid operation."
    assert "operation" in result.tool_calls[0]["result"]
    assert seen_messages[1][-1]["role"] == "tool"
    assert "operation" in seen_messages[1][-1]["content"]


def test_agent_info_logs_do_not_include_tool_values(monkeypatch, caplog):
    responses = [
        tool_call_message(
            name="get_rows",
            arguments='{"limit":1,"filters":[{"column":"note","comparator":"contains","value":"private-marker"}]}',
        ),
        final_message("One row matched."),
    ]
    monkeypatch.setattr(agent, "call_llm", lambda *_args, **_kwargs: responses.pop(0))
    monkeypatch.setattr(agent, "get_last_model", lambda: "test-model")
    monkeypatch.setattr(agent, "get_last_provider", lambda: "test")

    with caplog.at_level("INFO", logger="agent"):
        agent.run_agent("Find the private value", pd.DataFrame({"note": ["private-marker"]}))

    assert "private-marker" not in caplog.text


def test_agent_accepts_groq_style_tool_message(monkeypatch):
    responses = [
        tool_call_message(
            name="query_data",
            arguments='{"column":"price","operation":"mean"}',
        ),
        final_message("The average price is 15."),
    ]
    seen_provider = []

    def fake_call_llm(messages, tools, preferred_provider=None):
        seen_provider.append(preferred_provider)
        return responses.pop(0)

    monkeypatch.setattr(agent, "call_llm", fake_call_llm)
    monkeypatch.setattr(agent, "get_last_model", lambda: "groq-model")
    monkeypatch.setattr(agent, "get_last_provider", lambda: "groq")

    result = agent.run_agent(
        "What is the average price?",
        pd.DataFrame({"price": [10.0, 20.0]}),
        preferred_provider="groq",
    )

    assert result.final_answer == "The average price is 15."
    assert result.provider == "groq"
    assert result.model == "groq-model"
    assert result.tool_calls[0]["arguments"] == {
        "column": "price",
        "operation": "mean",
    }
    assert seen_provider == ["groq", "groq"]


def test_agent_stops_at_iteration_limit(monkeypatch):
    monkeypatch.setattr(agent.config, "MAX_AGENT_ITERATIONS", 2)
    monkeypatch.setattr(
        agent,
        "call_llm",
        lambda messages, tools: tool_call_message(),
    )
    monkeypatch.setattr(agent, "get_last_model", lambda: "gemini-primary")
    monkeypatch.setattr(agent, "get_last_provider", lambda: "gemini")

    df = pd.DataFrame({"price": [10.0, 20.0]})
    result = agent.run_agent("Keep calling tools", df)

    assert result.rounds_used == 2
    assert len(result.tool_calls) == 2
    assert "could not finish" in result.final_answer


def test_agent_collects_chart_paths(monkeypatch):
    responses = [
        tool_call_message(
            name="plot_chart",
            arguments=(
                '{"x":"region","y":"price","kind":"bar"}'
            ),
        ),
        final_message("Chart created."),
    ]
    monkeypatch.setattr(
        agent,
        "call_llm",
        lambda messages, tools: responses.pop(0),
    )
    monkeypatch.setattr(
        agent,
        "get_last_model",
        lambda: "gemini-primary",
    )
    monkeypatch.setattr(agent, "get_last_provider", lambda: "gemini")
    monkeypatch.setattr(
        agent,
        "plot_chart",
        lambda context, **kwargs: {
            "file_path": "outputs/chart_test.png"
        },
    )

    result = agent.run_agent(
        "Create a chart",
        pd.DataFrame({"region": ["North"], "price": [10.0]}),
    )

    assert result.chart_paths == ["outputs/chart_test.png"]
