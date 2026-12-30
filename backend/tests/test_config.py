import config
import logging


def test_environment_value_takes_precedence_over_secret(monkeypatch):
    monkeypatch.setenv("GROQ_MODEL", "environment-model")
    monkeypatch.setattr(
        config,
        "_read_secret",
        lambda _name, _default=None: "secret-model",
    )

    assert config._get_setting("GROQ_MODEL") == "environment-model"


def test_streamlit_secret_is_used_when_environment_is_missing(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(
        config,
        "_read_secret",
        lambda name, default=None: (
            "postgresql://example" if name == "DATABASE_URL" else default
        ),
    )

    assert config._get_setting("DATABASE_URL") == "postgresql://example"


def test_parse_cors_origins_strips_whitespace_and_trailing_slash():
    import api

    assert api._parse_cors_origins(
        " https://app.example.com/ , http://localhost:5173 "
    ) == ["https://app.example.com", "http://localhost:5173"]


def test_log_level_configures_root_logger(monkeypatch):
    root = logging.getLogger()
    original_level = root.level
    monkeypatch.setattr(config, "LOG_LEVEL", "WARNING")

    try:
        config.configure_logging()
        assert root.level == logging.WARNING
    finally:
        root.setLevel(original_level)

