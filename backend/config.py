import os
import logging
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
from streamlit.errors import StreamlitSecretNotFoundError


# Load local .env values into the environment before reading settings.
load_dotenv(Path(__file__).resolve().parent / ".env")
load_dotenv()


def _read_secret(name, default=None):
    try:
        return st.secrets.get(name, default)
    except StreamlitSecretNotFoundError:
        # Streamlit 1.68.0 raises this when no secrets.toml exists.
        # Setting lookup falls back to environment variables loaded from .env.
        return default


def _get_setting(name, default=None):
    # Environment values, including those loaded from .env, take precedence;
    # if none is set, try Streamlit secrets.
    value = os.getenv(name)
    if value is not None:
        return value
    return _read_secret(name, default)


GEMINI_API_KEY = _get_setting("GEMINI_API_KEY")
GEMINI_MODEL = _get_setting("GEMINI_MODEL")
GEMINI_FALLBACK_MODEL = _get_setting("GEMINI_FALLBACK_MODEL")
GEMINI_BASE_URL = _get_setting(
    "GEMINI_BASE_URL",
    "https://generativelanguage.googleapis.com/v1beta/openai/",
) or "https://generativelanguage.googleapis.com/v1beta/openai/"
GROQ_API_KEY = _get_setting("GROQ_API_KEY")
GROQ_MODEL = _get_setting("GROQ_MODEL")
GROQ_BASE_URL = _get_setting(
    "GROQ_BASE_URL",
    "https://api.groq.com/openai/v1",
) or (
    "https://api.groq.com/openai/v1"
)
PROVIDER_ORDER = _get_setting(
    "PROVIDER_ORDER",
    "gemini:primary,gemini:fallback,groq",
) or "gemini:primary,gemini:fallback,groq"
DATABASE_URL = _get_setting("DATABASE_URL")
APP_PASSWORD = _get_setting("APP_PASSWORD")
CORS_ORIGINS = _get_setting(
    "CORS_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173",
) or "http://localhost:5173,http://127.0.0.1:5173"
EMBEDDING_MODEL = _get_setting("EMBEDDING_MODEL")
MAX_AGENT_ITERATIONS = int(_get_setting("MAX_AGENT_ITERATIONS", "6") or "6")
LOG_LEVEL = _get_setting("LOG_LEVEL", "INFO") or "INFO"


def configure_logging():
    """Apply LOG_LEVEL to the process root logger."""
    level = getattr(logging, str(LOG_LEVEL).upper(), logging.INFO)
    if not isinstance(level, int):
        level = logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger().setLevel(level)
    return level


configure_logging()
