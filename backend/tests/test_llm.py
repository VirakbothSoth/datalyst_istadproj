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
        self.outcomes = list(outcomes)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def make_response(message):
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def configure(monkeypatch, groq_key="groq-key"):
    monkeypatch.setattr(
        llm.config,
        "API_KEY_SLOTS",
        [{
            "id": "alpha",
            "name": "Alpha",
            "api_key": "gemini-key",
            "model": "gemini-primary",
            "fallback_model": "gemini-fallback",
            "base_url": "gemini-url",
        }],
    )
    monkeypatch.setattr(llm.config, "GROQ_API_KEY", groq_key)
    monkeypatch.setattr(llm.config, "GROQ_MODEL", "groq-model")
    monkeypatch.setattr(llm.config, "GROQ_BASE_URL", "groq-url")
    monkeypatch.setattr(
        llm.config,
        "PROVIDER_ORDER",
        "alpha,alpha:fallback,groq",
    )
    monkeypatch.setattr(llm.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(llm, "APIStatusError", StatusError)


def test_selected_key_slot_uses_only_its_own_api_key(monkeypatch):
    configure(monkeypatch)
    monkeypatch.setattr(
        llm.config,
        "API_KEY_SLOTS",
        [
            {
                "id": "alpha",
                "name": "Alpha",
                "api_key": "alpha-key",
                "model": "alpha-model",
                "fallback_model": None,
                "base_url": "alpha-url",
            },
            {
                "id": "beta",
                "name": "Beta",
                "api_key": "beta-key",
                "model": "beta-model",
                "fallback_model": None,
                "base_url": "beta-url",
            },
        ],
    )

    attempts = llm.get_configured_attempts(preferred_provider="beta")

    assert len(attempts) == 1
    assert attempts[0].key_id == "beta"
    assert attempts[0].api_key == "beta-key"
    assert attempts[0].provider == "gemini"


def fake_client_factory(monkeypatch, by_key):
    settings = []

    def create_client(**kwargs):
        settings.append(kwargs)
        return by_key[kwargs["api_key"]]

    monkeypatch.setattr(llm, "OpenAI", create_client)
    return settings


def test_gemini_primary_succeeds(monkeypatch):
    configure(monkeypatch)
    message = SimpleNamespace(content="primary answer")
    gemini = FakeCompletions([make_response(message)])
    groq = FakeCompletions([])
    settings = fake_client_factory(
        monkeypatch,
        {
            "gemini-key": SimpleNamespace(
                chat=SimpleNamespace(completions=gemini)
            ),
            "groq-key": SimpleNamespace(
                chat=SimpleNamespace(completions=groq)
            ),
        },
    )

    assert llm.call_llm([{"role": "user", "content": "Answer"}]) is message
    assert llm.get_last_provider() == "gemini"
    assert llm.get_last_model() == "gemini-primary"
    assert [call["model"] for call in gemini.calls] == ["gemini-primary"]
    assert settings[0]["timeout"] == 30
    assert settings[0]["max_retries"] == 0


def test_gemini_primary_429_then_fallback_succeeds(monkeypatch):
    configure(monkeypatch)
    gemini = FakeCompletions(
        [StatusError(429), StatusError(429), make_response(
            SimpleNamespace(content="fallback answer")
        )]
    )
    fake_client_factory(
        monkeypatch,
        {
            "gemini-key": SimpleNamespace(
                chat=SimpleNamespace(completions=gemini)
            ),
            "groq-key": SimpleNamespace(
                chat=SimpleNamespace(completions=FakeCompletions([]))
            ),
        },
    )

    message = llm.call_llm([{"role": "user", "content": "Answer"}])

    assert message.content == "fallback answer"
    assert [call["model"] for call in gemini.calls] == [
        "gemini-primary",
        "gemini-primary",
        "gemini-fallback",
    ]
    assert llm.get_last_provider() == "gemini"
    assert llm.get_last_model() == "gemini-fallback"


def test_groq_succeeds_after_both_gemini_attempts_fail(monkeypatch):
    configure(monkeypatch)
    gemini = FakeCompletions(
        [StatusError(429), StatusError(429), StatusError(500), StatusError(500)]
    )
    groq = FakeCompletions(
        [make_response(SimpleNamespace(content="Groq answer"))]
    )
    fake_client_factory(
        monkeypatch,
        {
            "gemini-key": SimpleNamespace(
                chat=SimpleNamespace(completions=gemini)
            ),
            "groq-key": SimpleNamespace(
                chat=SimpleNamespace(completions=groq)
            ),
        },
    )

    message = llm.call_llm([{"role": "user", "content": "Answer"}])

    assert message.content == "Groq answer"
    assert len(gemini.calls) == 4
    assert groq.calls[0]["model"] == "groq-model"
    assert llm.get_last_provider() == "groq"


def test_missing_groq_key_is_skipped(monkeypatch, caplog):
    configure(monkeypatch, groq_key="")
    gemini = FakeCompletions(
        [make_response(SimpleNamespace(content="Gemini answer"))]
    )
    fake_client_factory(
        monkeypatch,
        {
            "gemini-key": SimpleNamespace(
                chat=SimpleNamespace(completions=gemini)
            )
        },
    )

    with caplog.at_level("WARNING", logger="llm"):
        llm.call_llm([{"role": "user", "content": "Answer"}])

    assert "Skipping groq:groq because API key is missing" in caplog.text
    assert len(gemini.calls) == 1


def test_all_attempts_fail_with_details_without_keys(monkeypatch):
    configure(monkeypatch)
    gemini = FakeCompletions(
        [
            StatusError(429, "x" * 400),
            StatusError(429, "primary retry"),
            StatusError(401, "unauthorized"),
        ]
    )
    groq = FakeCompletions(
        [StatusError(429, "groq busy"), StatusError(429, "groq busy")]
    )
    fake_client_factory(
        monkeypatch,
        {
            "gemini-key": SimpleNamespace(
                chat=SimpleNamespace(completions=gemini)
            ),
            "groq-key": SimpleNamespace(
                chat=SimpleNamespace(completions=groq)
            ),
        },
    )

    with pytest.raises(llm.LLMProviderError) as caught:
        llm.call_llm([{"role": "user", "content": "Answer"}])

    text = str(caught.value)
    assert "provider=gemini, model=gemini-primary, status_code=429" in text
    assert "provider=gemini, model=gemini-fallback, status_code=401" in text
    assert "provider=groq, model=groq-model, status_code=429" in text
    assert "x" * 300 in text
    assert "x" * 301 not in text
    assert "gemini-key" not in text
    assert "groq-key" not in text
    assert llm.get_last_provider() is None


def test_400_is_not_retried(monkeypatch):
    configure(monkeypatch)
    gemini = FakeCompletions(
        [
            StatusError(400, "invalid request"),
            make_response(SimpleNamespace(content="fallback answer")),
        ]
    )
    fake_client_factory(
        monkeypatch,
        {
            "gemini-key": SimpleNamespace(
                chat=SimpleNamespace(completions=gemini)
            ),
            "groq-key": SimpleNamespace(
                chat=SimpleNamespace(completions=FakeCompletions([]))
            ),
        },
    )

    message = llm.call_llm([{"role": "user", "content": "Answer"}])

    assert message.content == "fallback answer"
    assert [call["model"] for call in gemini.calls] == [
        "gemini-primary",
        "gemini-fallback",
    ]


def test_timeout_is_retried_once(monkeypatch):
    configure(monkeypatch)
    timeout_error = llm.APITimeoutError.__new__(llm.APITimeoutError)
    Exception.__init__(timeout_error, "timed out")
    gemini = FakeCompletions(
        [
            timeout_error,
            make_response(SimpleNamespace(content="recovered")),
        ]
    )
    fake_client_factory(
        monkeypatch,
        {
            "gemini-key": SimpleNamespace(
                chat=SimpleNamespace(completions=gemini)
            ),
            "groq-key": SimpleNamespace(
                chat=SimpleNamespace(completions=FakeCompletions([]))
            ),
        },
    )

    message = llm.call_llm([{"role": "user", "content": "Answer"}])

    assert message.content == "recovered"
    assert len(gemini.calls) == 2


def test_preferred_provider_is_tried_first(monkeypatch):
    configure(monkeypatch)
    gemini = FakeCompletions(
        [make_response(SimpleNamespace(content="Gemini answer"))]
    )
    groq = FakeCompletions(
        [make_response(SimpleNamespace(content="Groq answer"))]
    )
    fake_client_factory(
        monkeypatch,
        {
            "gemini-key": SimpleNamespace(
                chat=SimpleNamespace(completions=gemini)
            ),
            "groq-key": SimpleNamespace(
                chat=SimpleNamespace(completions=groq)
            ),
        },
    )

    message = llm.call_llm(
        [{"role": "user", "content": "Answer"}],
        preferred_provider="groq",
    )

    assert message.content == "Groq answer"
    assert len(groq.calls) == 1
    assert not gemini.calls


def test_debug_logs_messages_and_tool_schemas(monkeypatch, caplog):
    configure(monkeypatch)
    gemini = FakeCompletions(
        [make_response(SimpleNamespace(content="answer"))]
    )
    fake_client_factory(
        monkeypatch,
        {
            "gemini-key": SimpleNamespace(
                chat=SimpleNamespace(completions=gemini)
            ),
            "groq-key": SimpleNamespace(
                chat=SimpleNamespace(completions=FakeCompletions([]))
            ),
        },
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
