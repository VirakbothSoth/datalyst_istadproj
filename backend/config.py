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


ALPHA_API_KEY = _get_setting("ALPHA_API_KEY")
ALPHA_MODEL = _get_setting("ALPHA_MODEL")
ALPHA_FALLBACK_MODEL = _get_setting("ALPHA_FALLBACK_MODEL")
ALPHA_BASE_URL = _get_setting(
    "ALPHA_BASE_URL",
    "https://generativelanguage.googleapis.com/v1beta/openai/",
) or (
    "https://generativelanguage.googleapis.com/v1beta/openai/"
)
BETA_API_KEY = _get_setting("BETA_API_KEY")
BETA_MODEL = _get_setting("BETA_MODEL")
BETA_FALLBACK_MODEL = _get_setting("BETA_FALLBACK_MODEL")
BETA_BASE_URL = _get_setting(
    "BETA_BASE_URL",
    "https://generativelanguage.googleapis.com/v1beta/openai/",
) or "https://generativelanguage.googleapis.com/v1beta/openai/"
GAMMA_API_KEY = _get_setting("GAMMA_API_KEY")
GAMMA_MODEL = _get_setting("GAMMA_MODEL")
GAMMA_FALLBACK_MODEL = _get_setting("GAMMA_FALLBACK_MODEL")
GAMMA_BASE_URL = _get_setting(
    "GAMMA_BASE_URL",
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
    "alpha,alpha:fallback,beta,beta:fallback,gamma,gamma:fallback,groq",
) or "alpha,alpha:fallback,beta,beta:fallback,gamma,gamma:fallback,groq"
DATABASE_URL = _get_setting("DATABASE_URL")
APP_PASSWORD = _get_setting("APP_PASSWORD")
CORS_ORIGINS = _get_setting(
    "CORS_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173",
) or "http://localhost:5173,http://127.0.0.1:5173"
EMBEDDING_MODEL = _get_setting("EMBEDDING_MODEL")
MAX_AGENT_ITERATIONS = int(_get_setting("MAX_AGENT_ITERATIONS", "6") or "6")
LOG_LEVEL = _get_setting("LOG_LEVEL", "INFO") or "INFO"


def _api_key_slot(letter):
    prefix = letter.upper()
    return {
        "id": letter.lower(),
        "name": letter.title(),
        "api_key": _get_setting(f"{prefix}_API_KEY"),
        "model": _get_setting(f"{prefix}_MODEL"),
        "fallback_model": _get_setting(f"{prefix}_FALLBACK_MODEL"),
        "base_url": _get_setting(
            f"{prefix}_BASE_URL",
            "https://generativelanguage.googleapis.com/v1beta/openai/",
        ) or "https://generativelanguage.googleapis.com/v1beta/openai/",
    }


API_KEY_SLOTS = [_api_key_slot(letter) for letter in ("alpha", "beta", "gamma")]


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
