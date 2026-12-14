from types import SimpleNamespace

import pytest

import llm


class StatusError(Exception):
    def __init__(self, status_code, response_text="status response"):
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code
        self.response = SimpleNamespace(text=response_text)


class FakeCompletions:
    def __init__(self, outcomes):
        self.outcomes = outcomes
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def make_client(completions):
    return SimpleNamespace(
        chat=SimpleNamespace(completions=completions)
    )


def make_response(message):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=message)]
    )


def configure_models(monkeypatch):
    monkeypatch.setattr(llm.config, "GEMINI_API_KEY", "gemini-key")
    monkeypatch.setattr(llm.config, "GEMINI_BASE_URL", "gemini-url")
    monkeypatch.setattr(llm.config, "GEMINI_MODEL", "gemini-primary")
    monkeypatch.setattr(
        llm.config,
        "GEMINI_FALLBACK_MODEL",
        "gemini-fallback",
    )
    monkeypatch.setattr(llm.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(llm, "APIStatusError", StatusError)


def test_fallback_retries_primary_then_uses_second_model(monkeypatch):
    configure_models(monkeypatch)

    completions = FakeCompletions(
        [
            StatusError(429),
            StatusError(500),
            make_response(
                SimpleNamespace(content="fallback answer")
            ),
        ]
    )
    client = make_client(completions)
    monkeypatch.setattr(
        llm,
        "OpenAI",
        lambda api_key, base_url: client,
    )

    tools = [{"type": "function", "function": {"name": "describe"}}]
    message = llm.call_llm(
        [{"role": "user", "content": "Describe the data"}],
        tools=tools,
    )

    assert message.content == "fallback answer"
    assert [call["model"] for call in completions.calls] == [
        "gemini-primary",
        "gemini-primary",
        "gemini-fallback",
    ]
    assert completions.calls[-1]["tools"] == tools
    assert llm.get_last_model() == "gemini-fallback"


def test_primary_model_is_used(monkeypatch):
    configure_models(monkeypatch)

    primary_message = SimpleNamespace(content="primary answer")
    completions = FakeCompletions([make_response(primary_message)])
    client = make_client(completions)
    client_settings = []

    def fake_openai(api_key, base_url):
        client_settings.append((api_key, base_url))
        return client

    monkeypatch.setattr(
        llm,
        "OpenAI",
        fake_openai,
    )

    message = llm.call_llm(
        [{"role": "user", "content": "Answer"}]
    )

    assert message is primary_message
    assert len(completions.calls) == 1
    assert completions.calls[0]["model"] == "gemini-primary"
    assert client_settings == [("gemini-key", "gemini-url")]
    assert llm.get_last_model() == "gemini-primary"


def test_both_models_fail_with_clear_error(monkeypatch, caplog):
    configure_models(monkeypatch)

    completions = FakeCompletions(
        [
            StatusError(500),
            StatusError(503),
            StatusError(429, "x" * 600),
        ]
    )
    client = make_client(completions)
    monkeypatch.setattr(
        llm,
        "OpenAI",
        lambda api_key, base_url: client,
    )

    with caplog.at_level("ERROR", logger="llm"):
        with pytest.raises(
            llm.LLMProviderError,
            match="Both Gemini models failed",
        ) as caught:
            llm.call_llm(
                [{"role": "user", "content": "Answer"}]
            )

    assert [call["model"] for call in completions.calls] == [
        "gemini-primary",
        "gemini-primary",
        "gemini-fallback",
    ]
    assert llm.get_last_model() is None
    assert "model=gemini-primary" in str(caught.value)
    assert "status_code=500" in str(caught.value)
    assert "response_text=status response" in str(caught.value)
    assert "model=gemini-fallback" in str(caught.value)
    assert "status_code=429" in str(caught.value)
    assert "response_text=" + ("x" * 500) in str(caught.value)
    assert "x" * 501 not in str(caught.value)
    assert caplog.text.count("APIStatusError") == 3


def test_debug_logs_messages_and_tool_schemas(monkeypatch, caplog):
    configure_models(monkeypatch)
    primary_message = SimpleNamespace(content="primary answer")
    completions = FakeCompletions([make_response(primary_message)])
    client = make_client(completions)
    monkeypatch.setattr(
        llm,
        "OpenAI",
        lambda api_key, base_url: client,
    )

    tools = [{"type": "function", "function": {"name": "describe"}}]
    messages = [{"role": "user", "content": "Describe"}]
    with caplog.at_level("DEBUG", logger="llm"):
        llm.call_llm(messages, tools=tools)

    assert "LLM messages JSON" in caplog.text
    assert "LLM tool schemas JSON" in caplog.text
    assert '"content": "Describe"' in caplog.text
    assert '"name": "describe"' in caplog.text
    assert "gemini-key" not in caplog.text
