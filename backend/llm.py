import json
import logging
import time
from dataclasses import dataclass

from openai import APITimeoutError, APIStatusError, OpenAI

import config


logger = logging.getLogger(__name__)
RETRY_DELAY_SECONDS = 1
REQUEST_TIMEOUT_SECONDS = 30


class LLMProviderError(RuntimeError):
    """Raised when no configured LLM attempt can answer."""


@dataclass(frozen=True)
class ProviderAttempt:
    provider: str
    model: str
    api_key: str
    base_url: str
    key_id: str | None = None


_last_provider = None
_last_model = None


def _configured_entries():
    entries = []
    for raw_entry in config.PROVIDER_ORDER.split(","):
        entry = raw_entry.strip().lower()
        if not entry:
            continue
        if entry == "groq":
            entries.append(
                ("groq", "groq", config.GROQ_API_KEY,
                 config.GROQ_MODEL, config.GROQ_BASE_URL, None)
            )
            continue

        slot_id, _, fallback_entry = entry.partition(":")
        if slot_id not in {"alpha", "beta", "gamma"}:
            logger.warning("Skipping unknown provider order entry")
            continue
        slot = next(item for item in config.API_KEY_SLOTS if item["id"] == slot_id)
        if fallback_entry:
            if fallback_entry != "fallback":
                logger.warning("Skipping unknown provider order entry")
                continue
            model = slot["fallback_model"]
            label = f'{slot["name"]} fallback'
        else:
            model = slot["model"]
            label = slot["name"]
        entries.append((
            "gemini",
            label,
            slot["api_key"],
            model,
            slot["base_url"],
            slot["id"],
        ))
    return entries


def get_configured_attempts(preferred_provider=None):
    """Return attempts with credentials and models, preserving configured order."""
    entries = _configured_entries()
    if preferred_provider == "groq":
        entries.sort(key=lambda item: item[0] != preferred_provider)
    elif preferred_provider in {"alpha", "beta", "gamma"}:
        entries = [item for item in entries if item[5] == preferred_provider]
        if not entries:
            slot = next(
                (item for item in config.API_KEY_SLOTS if item["id"] == preferred_provider),
                None,
            )
            if slot is not None:
                entries = [(
                    "gemini",
                    slot["name"],
                    slot["api_key"],
                    slot["model"],
                    slot["base_url"],
                    slot["id"],
                )]

    attempts = []
    for provider, label, api_key, model, base_url, key_id in entries:
        if not api_key or not model:
            missing = []
            if not api_key:
                missing.append("API key")
            if not model:
                missing.append("model name")
            logger.warning(
                "Skipping %s:%s because %s is missing",
                provider,
                label,
                " and ".join(missing),
            )
            continue
        attempts.append(
            ProviderAttempt(provider, model, api_key, base_url, key_id)
        )
    return attempts


def _new_client(attempt):
    return OpenAI(
        api_key=attempt.api_key,
        base_url=attempt.base_url,
        timeout=REQUEST_TIMEOUT_SECONDS,
        max_retries=0,
    )


def _error_details(attempt, error):
    status_code = getattr(error, "status_code", None)
    response = getattr(error, "response", None)
    body = getattr(response, "text", None)
    if not body:
        body = str(error)
    body = str(body)
    for api_key in (
        *(slot["api_key"] for slot in config.API_KEY_SLOTS),
        config.GROQ_API_KEY,
    ):
        if api_key:
            body = body.replace(api_key, "[REDACTED]")
    body = body[:300]
    status = status_code if status_code is not None else (
        "timeout" if isinstance(error, APITimeoutError) else "none"
    )
    return (
        f"provider={attempt.provider}, model={attempt.model}, "
        f"status_code={status}, response_text={body}"
    )


def _is_retryable(error):
    if isinstance(error, APITimeoutError):
        return True
    if not isinstance(error, APIStatusError):
        return False
    status_code = getattr(error, "status_code", None)
    return status_code == 429 or (
        isinstance(status_code, int) and 500 <= status_code < 600
    )


def _call_model(client, attempt, messages, tools):
    request = {
        "model": attempt.model,
        "messages": messages,
    }
    if tools is not None:
        request["tools"] = tools

    logger.debug(
        "LLM tool schemas JSON: %s",
        json.dumps(tools, ensure_ascii=False, default=str),
    )
    logger.debug(
        "LLM messages JSON: %s",
        json.dumps(messages, ensure_ascii=False, default=str),
    )
    logger.info(
        "LLM call provider=%s model=%s",
        attempt.provider,
        attempt.model,
    )
    response = client.chat.completions.create(**request)
    return response.choices[0].message


def call_llm(messages, tools=None, preferred_provider=None):
    """Try configured providers in order, retrying transient failures once."""
    global _last_provider, _last_model

    _last_provider = None
    _last_model = None
    attempts = get_configured_attempts(preferred_provider)
    if not attempts:
        raise LLMProviderError(
            "No configured LLM attempts: check PROVIDER_ORDER, API keys, "
            "and model names."
        )

    failures = []
    for attempt in attempts:
        try:
            client = _new_client(attempt)
        except Exception as error:
            details = _error_details(attempt, error)
            failures.append(details)
            logger.error("LLM client setup failed: %s", details)
            continue
        for request_number in range(2):
            try:
                message = _call_model(client, attempt, messages, tools)
                _last_provider = attempt.provider
                _last_model = attempt.model
                return message
            except Exception as error:
                details = _error_details(attempt, error)
                failures.append(details)
                logger.error("LLM attempt failed: %s", details)
                if _is_retryable(error) and request_number == 0:
                    logger.warning(
                        "Retryable failure for provider=%s model=%s; "
                        "retrying once",
                        attempt.provider,
                        attempt.model,
                    )
                    time.sleep(RETRY_DELAY_SECONDS)
                    continue
                break

    raise LLMProviderError(
        "All configured LLM attempts failed: " + "; ".join(failures)
    )


def get_last_provider():
    """Return the provider that answered the most recent successful call."""
    return _last_provider


def get_last_model():
    """Return the model that answered the most recent successful call."""
    return _last_model
