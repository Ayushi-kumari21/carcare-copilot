"""Urgency alerts: email + SMS by urgency, once per item and level."""
from app.seed import SARAH_VIN

from tests.test_auth import bearer, login


def _alerts(client, token):
    return [m for m in client.get(f"/api/vehicle/{SARAH_VIN}/outbox", headers=bearer(token)).json()
            if m["kind"] == "alert"]


def test_opening_the_health_card_sends_alerts_by_urgency(client):
    token = login(client).json()["token"]
    card = client.get(f"/api/vehicle/{SARAH_VIN}/health", headers=bearer(token)).json()
    sent = {(m["urgency"], m["channel"]) for m in _alerts(client, token)}
    # brakes: critical safety item -> email + SMS; oil: urgent -> email + SMS; tires: plan soon -> email only
    assert {("critical", "email"), ("critical", "sms"), ("high", "email"), ("high", "sms"),
            ("medium", "email")} == sent
    assert ("medium", "sms") not in sent and not any(u == "low" for u, _ in sent)
    brake = next(m for m in _alerts(client, token) if m["urgency"] == "critical" and m["channel"] == "email")
    assert "Front brake pads" in brake["subject"] and "will call you today" in brake["body"]
    # banner data: the urgent ones, most urgent first
    assert [a["itemId"] for a in card["alerts"]] == ["brakes", "oil"]
    assert card["alerts"][0]["tier"] == "Critical" and card["alerts"][0]["channels"] == ["email", "sms"]


def test_alerts_are_sent_once(client):
    token = login(client).json()["token"]
    for _ in range(3):
        client.get(f"/api/vehicle/{SARAH_VIN}/health", headers=bearer(token))
    assert len(_alerts(client, token)) == 5


def test_booked_items_dont_alert_and_leave_the_banner(client):
    token = login(client).json()["token"]
    slots = client.get(f"/api/vehicle/{SARAH_VIN}/slots", headers=bearer(token)).json()
    slot = slots["days"][0]["slots"][0]["id"]
    r = client.post(f"/api/vehicle/{SARAH_VIN}/bookings", headers=bearer(token),
                    json={"slot": slot, "items": [{"itemId": "brakes"}]})
    assert r.status_code == 201
    card = client.get(f"/api/vehicle/{SARAH_VIN}/health", headers=bearer(token)).json()
    assert not any(m["urgency"] == "critical" for m in _alerts(client, token))
    assert [a["itemId"] for a in card["alerts"]] == ["oil"]


def test_simulate_time_alerts_items_that_became_urgent(client):
    token = login(client).json()["token"]
    client.get(f"/api/vehicle/{SARAH_VIN}/health", headers=bearer(token))
    before = len(_alerts(client, token))
    r = client.post("/api/demo/simulate-time", json={"days": 30}).json()
    assert r["alertsSent"] > 0 and "urgency alert" in r["summary"]
    tires = [m for m in _alerts(client, token)[: len(_alerts(client, token)) - before] if "tire rotation" in m["body"].lower()]
    assert {m["channel"] for m in tires} == {"email", "sms"}      # moved from "plan soon" to urgent


def test_delivery_says_what_really_goes_out(client, monkeypatch):
    from app import config
    token = login(client).json()["token"]
    card = client.get(f"/api/vehicle/{SARAH_VIN}/health", headers=bearer(token)).json()
    assert card["delivery"] == {"email": False, "sms": False}     # tests never send anything
    monkeypatch.setattr(config, "SMTP_USER", "me@gmail.com")
    monkeypatch.setattr(config, "SMTP_PASSWORD", "pw")
    from app import notify
    owner = {"email": "me@example.com", "phone": "+1 555 0100"}
    monkeypatch.setattr(config, "DEMO_EMAIL", "me@example.com")
    assert notify.really_sends(owner) == {"email": True, "sms": False}   # Gmail set up, no Twilio


def test_follow_up_after_48_hours_if_still_not_booked(client):
    token = login(client).json()["token"]
    client.get(f"/api/vehicle/{SARAH_VIN}/health", headers=bearer(token))
    client.post("/api/demo/simulate-time", json={"days": 1})
    assert not any("follow-up" in m["body"] or "reminder:" in m["body"].lower() for m in _alerts(client, token))
    client.post("/api/demo/simulate-time", json={"days": 1})
    follow = [m for m in _alerts(client, token) if (m["subject"] or "").startswith("Reminder:")
              or m["body"].startswith("CarCare reminder:")]
    names = {m["body"].split("still")[0] for m in follow}
    assert len(follow) == 4 and any("brake pads" in n.lower() for n in names) and any("oil" in n.lower() for n in names)
    client.post("/api/demo/simulate-time", json={"days": 2})            # only once
    again = [m for m in _alerts(client, token) if (m["subject"] or "").startswith("Reminder:")]
    assert len(again) == 2
