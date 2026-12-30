from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi import HTTPException

import api
from llm import LLMProviderError


def test_csv_reference_uses_analysis_agent_and_persists_document_id(monkeypatch):
    dataset_id = "active-dataset"
    document_id = "12345678-1234-5678-1234-567812345678"
    api.DATASETS[dataset_id] = {
        "name": "unrelated.csv",
        "frame": pd.DataFrame({"old": [1]}),
        "fingerprint": "active-fingerprint",
    }
    monkeypatch.setattr(api, "get_conversation", lambda _conversation_id: None)
    monkeypatch.setattr(api, "get_documents", lambda _ids: [{"id": document_id, "name": "big.csv", "extracted_text": ""}])
    monkeypatch.setattr(api, "get_document_file", lambda _id: {
        "id": document_id,
        "name": "big.csv",
        "file_data": b"amount\n7\n8\n",
    })
    called = {}

    def fake_run_agent(question, frame, history=None, preferred_provider=None):
        called["question"] = question
        called["frame"] = frame
        return SimpleNamespace(final_answer="sum is 15", tool_calls=[], provider="mock", model="mock", rounds_used=1)

    saved = {}
    monkeypatch.setattr(api, "run_agent", fake_run_agent)
    monkeypatch.setattr(api, "save_turn", lambda **kwargs: saved.update(kwargs))

    response = api.chat(
        api.ChatRequest(
            dataset_id=dataset_id,
            dataset_document_id=document_id,
            document_ids=[document_id],
            question="What is the sum?",
        ),
        _token="test",
    )

    assert response["answer"] == "sum is 15"
    assert called["frame"]["amount"].tolist() == [7, 8]
    assert saved["dataset_document_id"] == document_id


def test_chat_does_not_return_provider_response_text(monkeypatch, caplog):
    dataset_id = "failed-provider-dataset"
    api.DATASETS[dataset_id] = {
        "name": "input.csv",
        "frame": pd.DataFrame({"value": [1]}),
        "fingerprint": "provider-error-fingerprint",
    }
    monkeypatch.setattr(api, "get_conversation", lambda _conversation_id: None)
    monkeypatch.setattr(
        api,
        "run_agent",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            LLMProviderError("provider=mock, response_text=secret upstream detail")
        ),
    )

    with caplog.at_level("ERROR", logger="api"):
        with pytest.raises(HTTPException) as caught:
            api.chat(
                api.ChatRequest(dataset_id=dataset_id, question="Analyze"),
                _token="test",
            )

    assert caught.value.detail == "The AI service could not complete this request. Please try again later."
    assert "secret upstream detail" in caplog.text
