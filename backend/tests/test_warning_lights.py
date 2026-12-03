"""Warning-light lookup. Claude is always mocked: tests never call the API."""
import base64
import json

import pytest

from app import ai

PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG fake bytes").decode()


def fake_claude(monkeypatch, answer=None, error=False):
    calls = []

    def ask_json(content, schema, system=None, max_tokens=2000):
        calls.append({"content": content, "schema": schema, "system": system})
        if error:
            raise ai.AiError("down")
        return json.dumps(answer)

    monkeypatch.setattr(ai, "available", lambda: True)
    monkeypatch.setattr(ai, "ask_json", ask_json)
    return calls


# ---------- warning lights ----------

def test_catalog_lists_all_lights_with_samples_marked(client):
    lights = client.get("/api/warning-lights").json()
    assert len(lights) == 12
    with_img = [l["id"] for l in lights if l["img"]]
    assert with_img == ["check-engine", "oil", "tpms"]
    assert all(l["meaning"] and l["action"] for l in lights)


def test_sample_light(client):
    r = client.post("/api/warning-light", json={"sampleId": "oil"})
    assert r.status_code == 200
    body = r.json()
    assert body["name"] == "Oil pressure" and body["severity"] == "critical"
    assert body["source"] == "sample" and body["img"] == "/samples/oil.svg"


def test_unknown_sample_is_404(client):
    assert client.post("/api/warning-light", json={"sampleId": "disco"}).status_code == 404


def test_empty_body_is_422(client):
    assert client.post("/api/warning-light", json={}).status_code == 422


def test_photo_without_key_is_503(client):
    r = client.post("/api/warning-light", json={"image": PNG})
    assert r.status_code == 503 and "sample" in r.json()["detail"]


def test_photo_bad_format_is_422(client, monkeypatch):
    fake_claude(monkeypatch, {"light_id": "oil", "confidence": "high"})
    assert client.post("/api/warning-light", json={"image": "hello"}).status_code == 422
    pdf = "data:application/pdf;base64," + base64.b64encode(b"x").decode()
    assert client.post("/api/warning-light", json={"image": pdf}).status_code == 422


def test_photo_read_by_claude_uses_our_text(client, monkeypatch):
    calls = fake_claude(monkeypatch, {"light_id": "tpms", "confidence": "high"})
    body = client.post("/api/warning-light", json={"image": PNG}).json()
    assert body["id"] == "tpms" and body["source"] == "photo" and body["confidence"] == "high"
    assert body["meaning"] == "One or more tires are under-inflated."
    image_block = calls[0]["content"][0]
    assert image_block["type"] == "image" and image_block["source"]["media_type"] == "image/png"
    assert "unknown" in calls[0]["schema"]["properties"]["light_id"]["enum"]


def test_photo_claude_unsure(client, monkeypatch):
    fake_claude(monkeypatch, {"light_id": "unknown", "confidence": "low"})
    body = client.post("/api/warning-light", json={"image": PNG}).json()
    assert body["id"] == "unknown" and body["costRange"] is None


def test_photo_claude_down_is_503(client, monkeypatch):
    fake_claude(monkeypatch, error=True)
    assert client.post("/api/warning-light", json={"image": PNG}).status_code == 503
