from contextlib import contextmanager

import chat_store


def test_run_initializes_schema_once_and_reuses_pool(monkeypatch):
    calls = {"pools": 0, "leases": 0, "schema": 0, "commits": 0, "queries": 0}

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def execute(self, statement):
            if statement in chat_store._SCHEMA:
                calls["schema"] += 1

    class Connection:
        def cursor(self):
            return Cursor()

        def commit(self):
            calls["commits"] += 1

    class Pool:
        def __init__(self, *_args, **_kwargs):
            calls["pools"] += 1

        @contextmanager
        def connection(self):
            calls["leases"] += 1
            yield Connection()

    monkeypatch.setattr(chat_store.config, "DATABASE_URL", "postgresql://test")
    monkeypatch.setattr(chat_store, "ConnectionPool", Pool, raising=False)
    monkeypatch.setattr(chat_store, "_pool", None, raising=False)
    monkeypatch.setattr(chat_store, "_pool_url", None, raising=False)
    monkeypatch.setattr(chat_store, "_schema_ready", False, raising=False)

    def operation(_cursor):
        calls["queries"] += 1
        return calls["queries"]

    assert chat_store._run(operation) == 1
    assert chat_store._run(operation) == 2

    assert calls == {
        "pools": 1,
        "leases": 2,
        "schema": len(chat_store._SCHEMA),
        "commits": 1,
        "queries": 2,
    }
