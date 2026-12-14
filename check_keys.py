from openai import OpenAI

import config


client = OpenAI(
    api_key=config.GEMINI_API_KEY,
    base_url=config.GEMINI_BASE_URL,
)

models = {
    "primary": config.GEMINI_MODEL,
    "fallback": config.GEMINI_FALLBACK_MODEL,
}

for name, model in models.items():
    try:
        reply = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "user", "content": "Reply with the single word: ok"}
            ],
        )
        print(f"{name}: OK -> {reply.choices[0].message.content.strip()}")
    except Exception as error:
        print(f"{name}: FAILED -> {error}")
