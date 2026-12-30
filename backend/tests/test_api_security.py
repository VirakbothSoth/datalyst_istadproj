from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from starlette.requests import Request

import api


def request_from_ip(ip):
    return Request({"type": "http", "method": "POST", "path": "/api/login", "headers": [], "client": (ip, 12345), "server": ("test", 80), "scheme": "http"})


def test_login_limits_failed_attempts_per_ip(monkeypatch):
    api.LOGIN_FAILURES.clear()
    monkeypatch.setattr(api.config, "APP_PASSWORD", "correct")
    request = request_from_ip("192.0.2.10")

    for _ in range(api.LOGIN_FAILURE_LIMIT):
        with pytest.raises(HTTPException) as error:
            api.login(api.LoginRequest(password="wrong"), request)
        assert error.value.status_code == 401

    with pytest.raises(HTTPException) as error:
        api.login(api.LoginRequest(password="correct"), request)

    assert error.value.status_code == 429


def test_expired_session_is_rejected(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(api.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(api, "SESSION_TTL_SECONDS", 10)
    api.SESSIONS.clear()
    api.SESSIONS["valid-at-first"] = now[0] + api.SESSION_TTL_SECONDS

    assert api.require_session("Bearer valid-at-first") == "valid-at-first"
    now[0] = 111.0
    with pytest.raises(HTTPException) as error:
        api.require_session("Bearer valid-at-first")

    assert error.value.status_code == 401
    assert "valid-at-first" not in api.SESSIONS


def test_dataset_store_evicts_oldest_entries(monkeypatch):
    monkeypatch.setattr(api, "MAX_DATASETS", 2)
    api.DATASETS.clear()

    api._store_dataset("first", {"name": "first"})
    api._store_dataset("second", {"name": "second"})
    api._store_dataset("third", {"name": "third"})

    assert list(api.DATASETS) == ["second", "third"]


def test_missing_dataset_reloads_from_document_id(monkeypatch):
    document_id = "12345678-1234-5678-1234-567812345678"
    monkeypatch.setattr(api, "get_document_file", lambda _id: {
        "id": document_id,
        "name": "saved.csv",
        "fingerprint": "saved-fingerprint",
        "file_data": b"amount\n3\n6\n",
    })
    api.DATASETS.clear()

    entry = api.get_dataset("missing", document_id)

    assert entry["frame"]["amount"].tolist() == [3, 6]
    assert entry["name"] == "saved.csv"


def test_chart_session_uses_authorization_header_only():
    api.SESSIONS.clear()
    api.SESSIONS["chart-token"] = api.time.monotonic() + 20

    assert api.require_chart_session("Bearer chart-token") == "chart-token"


def test_delete_routes_call_shared_store_deletes(monkeypatch):
    deleted = []
    monkeypatch.setattr(api, "delete_conversation_record", lambda item_id: deleted.append(("conversation", item_id)))
    monkeypatch.setattr(api, "delete_document_record", lambda item_id: deleted.append(("document", item_id)))

    assert api.remove_conversation("chat-id", _token="test") == {"ok": True}
    assert api.remove_document("doc-id", _token="test") == {"ok": True}
    assert deleted == [("conversation", "chat-id"), ("document", "doc-id")]


def test_document_upload_moves_blocking_work_to_threadpool(monkeypatch):
    import asyncio
    import pandas as pd

    calls = []

    async def fake_threadpool(function, *args, **kwargs):
        calls.append(function.__name__)
        return function(*args, **kwargs)

    class File:
        filename = "new.csv"
        content_type = "text/csv"

        async def read(self, _size):
            return b"value\n2\n"

    monkeypatch.setattr(api, "run_in_threadpool", fake_threadpool, raising=False)
    monkeypatch.setattr(api, "extract_document", lambda *_args: ("value: 2", {"detected_type": "csv"}))
    monkeypatch.setattr(api, "load_csv", lambda *_args: pd.DataFrame({"value": [2]}))
    monkeypatch.setattr(api, "save_document", lambda **kwargs: {
        "id": "12345678-1234-5678-1234-567812345678",
        "name": kwargs["name"],
    })

    result = asyncio.run(api.upload_document(File(), _token="test"))

    assert result["document"]["name"] == "new.csv"
    assert calls == ["<lambda>", "<lambda>", "<lambda>"]


def test_llm_history_is_bounded_by_count_and_total_characters(monkeypatch):
    monkeypatch.setattr(api, "MAX_HISTORY_MESSAGES", 3, raising=False)
    monkeypatch.setattr(api, "MAX_HISTORY_CHARACTERS", 8, raising=False)
    history = [
        {"role": "user", "content": "older"},
        {"role": "assistant", "content": "reply"},
        {"role": "user", "content": "recent question"},
        {"role": "assistant", "content": "ok"},
    ]

    limited = api._limit_history(history)

    assert len(limited) <= 3
    assert sum(len(message["content"]) for message in limited) <= 8
    assert limited[-1]["content"] == "ok"


def test_legacy_dataset_upload_route_is_not_registered():
    paths = {route.path for route in api.app.routes}

    assert "/api/datasets/upload" not in paths
