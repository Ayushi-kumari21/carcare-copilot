"""Ask Copilot. Claude is always mocked: tests never call the API."""
import json

from app import ai, copilot
from app.seed import SARAH_VIN


def auth(client, vin=SARAH_VIN):
    t = client.post("/api/auth/verify-otp", json={"vin": vin, "code": "1234"}).json()["token"]
    return {"Authorization": f"Bearer {t}"}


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


# ---------- Ask Copilot ----------

def ask(client, q, vin=SARAH_VIN):
    return client.post(f"/api/vehicle/{vin}/ask", json={"question": q}, headers=auth(client, vin))


def test_ask_needs_login(client):
    assert client.post(f"/api/vehicle/{SARAH_VIN}/ask", json={"question": "hi"}).status_code in (401, 403)


def test_ask_rules_brakes_without_key(client):
    body = ask(client, "Can I wait on my brakes?").json()
    assert body["mode"] == "rules" and body["note"] is None
    assert "brake" in body["answer"].lower()
    assert body["sources"][0]["id"] == "item:brakes"


def test_ask_rules_recalls(client):
    body = ask(client, "Do I have any recalls?").json()
    assert "recall" in body["answer"].lower()
    assert body["sources"][0]["id"] == "recalls"


def test_ask_rules_out_of_scope(client):
    body = ask(client, "What's the weather tomorrow?").json()
    assert body["outOfScope"] is True and body["sources"] == []


def test_facts_cover_card_and_prices(client):
    from app.db import connect
    db = connect()
    facts, card = copilot.build_facts(db, SARAH_VIN)
    ids = {f["id"] for f in facts}
    assert {"car", "recalls"} <= ids
    assert {f"item:{i['id']}" for i in card["items"]} <= ids
    brakes = next(f for f in facts if f["id"] == "item:brakes")
    assert f"${card['items'][[i['id'] for i in card['items']].index('brakes')]['costNow']}" in brakes["text"]


def test_ask_claude_answer_with_sources(client, monkeypatch):
    calls = fake_claude(monkeypatch, {"answer": "Your brakes should be done soon; it's a safety item.",
                                      "source_ids": ["item:brakes", "made-up"], "out_of_scope": False})
    body = ask(client, "Are my brakes ok?").json()
    assert body["mode"] == "claude"
    assert [s["id"] for s in body["sources"]] == ["item:brakes"]      # unknown ids dropped
    assert "item:brakes:" in calls[0]["system"]                        # facts were sent


def test_ask_claude_invented_number_falls_back(client, monkeypatch):
    fake_claude(monkeypatch, {"answer": "Brakes cost $12345 here.", "source_ids": ["item:brakes"],
                              "out_of_scope": False})
    body = ask(client, "How much are brakes?").json()
    assert body["mode"] == "rules" and "12345" not in body["answer"]
    assert "couldn't verify" in body["note"]


def test_ask_claude_down_falls_back(client, monkeypatch):
    fake_claude(monkeypatch, error=True)
    body = ask(client, "oil change?").json()
    assert body["mode"] == "rules" and "Oil" in body["answer"] and body["note"]


def test_unverified_numbers():
    facts = [{"text": "Brakes $320, 4,200 miles left"}]
    assert copilot.unverified_numbers("It's $320 and 4,200 miles", facts) == set()
    assert copilot.unverified_numbers("It's $999", facts) == {"999"}
