import logging

from openai import OpenAI

import config
from llm import get_configured_attempts


logging.basicConfig(level=logging.INFO)

attempts = get_configured_attempts()
for attempt in attempts:
    try:
        client = OpenAI(
            api_key=attempt.api_key,
            base_url=attempt.base_url,
            timeout=30,
            max_retries=0,
        )
        reply = client.chat.completions.create(
            model=attempt.model,
            messages=[
                {"role": "user", "content": "Reply with the single word: ok"}
            ],
        )
        content = reply.choices[0].message.content or ""
        print(f"{attempt.provider}:{attempt.model}: OK -> {content.strip()}")
    except Exception as error:
        details = str(error)
        api_keys = [slot["api_key"] for slot in config.API_KEY_SLOTS]
        api_keys.append(config.GROQ_API_KEY)
        for api_key in api_keys:
            if api_key:
                details = details.replace(api_key, "[REDACTED]")
        print(f"{attempt.provider}:{attempt.model}: FAILED -> {details}")

if not config.GROQ_API_KEY and any(
    entry.strip().lower() == "groq"
    for entry in config.PROVIDER_ORDER.split(",")
):
    print("groq: SKIPPED -> GROQ_API_KEY is empty")
