import pytest
from fastapi.testclient import TestClient

import api


@pytest.fixture
def client():
    api.app.dependency_overrides[api.require_session] = lambda: "test-session"
    with TestClient(api.app) as test_client:
        yield test_client
    api.app.dependency_overrides.clear()


def test_health_endpoint_returns_service_status(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_sample_dataset_and_table_endpoints(client):
    response = client.post("/api/datasets/sample", json={})

    assert response.status_code == 200
    dataset = response.json()
    assert dataset["rows"] > 0

    table = client.get(f"/api/datasets/{dataset['id']}/table?limit=3")

    assert table.status_code == 200
    assert table.json()["total"] == dataset["rows"]
    assert len(table.json()["rows"]) == 3


def test_conversation_delete_endpoint_uses_persistent_store(client, monkeypatch):
    deleted = []
    monkeypatch.setattr(api, "delete_conversation_record", lambda conversation_id: deleted.append(conversation_id))

    response = client.delete("/api/conversations/chat-id")

    assert response.status_code == 200
    assert response.json() == {"ok": True}
    assert deleted == ["chat-id"]
