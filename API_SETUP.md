# API Setup: Gemini Models and Environment Variables

This project uses Gemini through the OpenAI-compatible API. One API key is used
for both a primary model and a fallback model.

## 1. Get a Gemini API key

1. Go to https://aistudio.google.com/apikey
2. Sign in with a Google account.
3. Create an API key.
4. Copy the key.

The free tier has limits that change. Check the current model list and limits in
Google AI Studio. Use only public or sample data.

## 2. Environment variables

| Variable | Required | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | Yes | Authenticates both Gemini model calls |
| `GEMINI_MODEL` | Yes | Primary Gemini model |
| `GEMINI_FALLBACK_MODEL` | Yes | Gemini model used after primary retries fail |
| `GEMINI_BASE_URL` | No | OpenAI-compatible Gemini endpoint |
| `MAX_AGENT_ITERATIONS` | No (default `6`) | Tool-calling round limit |
| `LOG_LEVEL` | No (default `INFO`) | Logging verbosity |

Create `.env.example`:

```env
GEMINI_API_KEY=
GEMINI_MODEL=
GEMINI_FALLBACK_MODEL=
GEMINI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
MAX_AGENT_ITERATIONS=6
LOG_LEVEL=INFO
```

Create your real `.env`:

```powershell
Copy-Item .env.example .env
```

Fill in the API key and both model names. Never commit `.env`.

## 3. Load configuration

`config.py` loads `.env` with `python-dotenv` and exposes constants:

```python
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL")
GEMINI_FALLBACK_MODEL = os.getenv("GEMINI_FALLBACK_MODEL")
GEMINI_BASE_URL = os.getenv(
    "GEMINI_BASE_URL",
    "https://generativelanguage.googleapis.com/v1beta/openai/",
)
```

## 4. Check both models

Run:

```powershell
python check_keys.py
```

`check_keys.py` creates one OpenAI client with the Gemini key and calls both
configured model names.

## 5. Troubleshooting

- `401`: check the API key and remove extra spaces.
- `404`: confirm both model names are current and support function calling.
- `429` or `5xx`: `call_llm` retries the primary model once, then uses the
  fallback model.
- Variables are `None`: confirm `.env` exists in the project root and
  `load_dotenv()` is called.
