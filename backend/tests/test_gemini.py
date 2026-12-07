"""Gemini as the free AI option. The HTTP call is mocked: tests never call Google."""
import base64
import json

import httpx
import pytest

from app import ai, config

PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG fake bytes").decode()


class FakeResponse:
    def __init__(self, status, body):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


@pytest.fixture
def gemini(monkeypatch):
    """Only a Gemini key is set. Returns the list of requests sent."""
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    sent, replies = [], []

    def post(url, json=None, headers=None, timeout=None):
        sent.append({"url": url, "json": json, "headers": headers})
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(httpx, "post", post)
    return sent, replies


def answer(obj, finish="STOP"):
    return FakeResponse(200, {"candidates": [{"finishReason": finish,
                                              "content": {"parts": [{"text": json.dumps(obj)}]}}]})


def test_provider_choice(monkeypatch):
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    assert ai.provider() is None and not ai.available()
    monkeypatch.setattr(config, "GEMINI_API_KEY", "g")
    assert ai.provider() == "gemini"
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "c")
    assert ai.provider() == "claude"          # Claude wins when both are set


def test_photo_read_by_gemini(client, gemini):
    sent, replies = gemini
    replies.append(answer({"light_id": "oil", "confidence": "high"}))
    r = client.post("/api/warning-light", json={"image": PNG})
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == "oil" and body["source"] == "photo" and body["confidence"] == "high"
    req = sent[0]
    assert ":generateContent" in req["url"] and req["headers"]["x-goog-api-key"] == "test-key"
    parts = req["json"]["contents"][0]["parts"]
    assert parts[0]["inline_data"]["mime_type"] == "image/png"
    assert req["json"]["generationConfig"]["responseMimeType"] == "application/json"


def test_light_outside_our_list_becomes_unknown(client, gemini):
    _, replies = gemini
    replies.append(answer({"light_id": "made-up-light", "confidence": "high"}))
    assert client.post("/api/warning-light", json={"image": PNG}).json()["id"] == "unknown"


@pytest.mark.parametrize("reply", [
    FakeResponse(429, {"error": {"message": "quota"}}),
    httpx.ConnectError("offline"),
    answer({"light_id": "oil", "confidence": "high"}, finish="SAFETY"),
    FakeResponse(200, {"candidates": []}),
])
def test_gemini_failure_falls_back(client, gemini, reply):
    _, replies = gemini
    replies.append(reply)
    r = client.post("/api/warning-light", json={"image": PNG})
    assert r.status_code == 503 and "samples" in r.json()["detail"]


def test_ask_copilot_with_gemini(client, gemini):
    from tests.test_auth import login, bearer
    from app.seed import SARAH_VIN
    sent, replies = gemini
    token = login(client).json()["token"]
    replies.append(answer({"answer": "Your brakes need attention soon.", "source_ids": [], "out_of_scope": False}))
    r = client.post(f"/api/vehicle/{SARAH_VIN}/ask", json={"question": "How are my brakes?"},
                    headers=bearer(token))
    assert r.status_code == 200, r.text
    assert r.json()["mode"] == "gemini"
    assert "FACTS" in sent[0]["json"]["systemInstruction"]["parts"][0]["text"]
