import json
import logging
import time

from openai import APIStatusError, OpenAI

import config


logger = logging.getLogger(__name__)
RETRY_DELAY_SECONDS = 1


class LLMProviderError(RuntimeError):
    """Raised when the configured Gemini models cannot answer."""


_last_model = None


def _is_retryable(error):
    status_code = getattr(error, "status_code", None)
    return status_code == 429 or (
        isinstance(status_code, int) and 500 <= status_code < 600
    )


def _status_error_details(model, error):
    response_text = str(getattr(error.response, "text", "") or "")
    response_text = response_text[:500]
    return (
        f"model={model}, status_code={error.status_code}, "
        f"response_text={response_text}"
    )


def _call_model(client, model, messages, tools):
    request = {
        "model": model,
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
    logger.info("LLM call model=%s", model)
    response = client.chat.completions.create(**request)
    return response.choices[0].message


def call_llm(messages, tools=None):
    """Call the primary Gemini model, then the fallback model."""
    global _last_model

    _last_model = None
    failures = []
    client = OpenAI(
        api_key=config.GEMINI_API_KEY,
        base_url=config.GEMINI_BASE_URL,
    )
    primary_model = config.GEMINI_MODEL
    fallback_model = config.GEMINI_FALLBACK_MODEL

    for attempt in range(2):
        logger.info(
            "LLM call model=%s attempt=%d",
            primary_model,
            attempt + 1,
        )
        try:
            message = _call_model(
                client,
                primary_model,
                messages,
                tools,
            )
            _last_model = primary_model
            return message
        except APIStatusError as error:
            details = _status_error_details(primary_model, error)
            failures.append(details)
            logger.error(
                "APIStatusError %s",
                details,
            )
            if not _is_retryable(error):
                raise LLMProviderError(
                    f"Gemini model failed: {details}"
                ) from error

            if attempt == 0:
                logger.warning(
                    "Retryable error from model=%s; retrying once",
                    primary_model,
                )
                time.sleep(RETRY_DELAY_SECONDS)
        except Exception as error:
            failures.append(f"{primary_model}: {error}")
            if not _is_retryable(error):
                raise LLMProviderError(
                    f"Gemini model '{primary_model}' failed: {error}"
                ) from error

            if attempt == 0:
                logger.warning(
                    "Retryable error from model=%s; retrying once",
                    primary_model,
                )
                time.sleep(RETRY_DELAY_SECONDS)

    logger.warning(
        "Switching from primary model=%s to fallback model=%s",
        primary_model,
        fallback_model,
    )
    try:
        message = _call_model(
            client,
            fallback_model,
            messages,
            tools,
        )
        _last_model = fallback_model
        return message
    except APIStatusError as error:
        details = _status_error_details(fallback_model, error)
        failures.append(details)
        logger.error(
            "APIStatusError %s",
            details,
        )
        failure_details = "; ".join(failures)
        raise LLMProviderError(
            f"Both Gemini models failed: {failure_details}"
        ) from error
    except Exception as error:
        failures.append(f"{fallback_model}: {error}")
        failure_details = "; ".join(failures)
        raise LLMProviderError(
            f"Both Gemini models failed: {failure_details}"
        ) from error


def get_last_model():
    """Return the model that answered the most recent successful call."""
    return _last_model