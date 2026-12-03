"""Step 8: declines and deferral contracts."""
from datetime import date

import pytest

from app.db import connect
from app.deferrals import safe_until
from app.seed import SARAH_VIN


def auth(client, vin=SARAH_VIN):
    t = client.post("/api/auth/verify-otp", json={"vin": vin, "code": "1234"}).json()["token"]
    return {"Authorization": f"Bearer {t}"}


def decline(client, item, reason, h=None):
    return client.post(f"/api/vehicle/{SARAH_VIN}/items/{item}/decline", json={"reason": reason},
                       headers=h or auth(client))


def card_item(client, item, h):
    return {i["id"]: i for i in client.get(f"/api/vehicle/{SARAH_VIN}/health", headers=h).json()["items"]}[item]


def test_decline_tires_creates_contract(client):
    h = auth(client)
    res = decline(client, "tires", "time", h)
    assert res.status_code == 201
    body = res.json()
    c = body["contract"]
    # Tires: 20 days / 460 miles left on 2026-12-02, Sarah drives 22 mi/day.
    assert c["safeUntilDate"] == "2026-12-22"
    assert c["safeUntilMiles"] == 48230 + 440
    assert c["text"] == "Safe until Dec 22, 2026 or 48,670 mi, whichever comes first."
    assert c["status"] == "active" and c["serviceCenter"]["name"] == "Apex Honda"
    assert body["reasonLabel"] == "Bad timing"
    assert body["fix"]["type"] == "quick_visit" and "20 minutes" in body["fix"]["text"]
    assert body["shortGrace"] is False

    tires = card_item(client, "tires", h)
    assert tires["status"]["type"] == "deferred" and tires["canDefer"] is False

    with connect() as db:
        d = db.execute("SELECT * FROM declines WHERE id = ?", (body["declineId"],)).fetchone()
        assert (d["reason"], d["value_usd"], d["outcome"], d["dealer_id"]) == ("time", 59, "pending", "apex")
        mail = db.execute("SELECT * FROM outbox WHERE kind = 'deferral' ORDER BY id DESC").fetchone()
        assert mail["subject"] == "Tire rotation: safe until Dec 22, 2026"
        assert mail["body"].startswith("Hi Sarah, no problem. Safe until Dec 22, 2026")


def test_cost_reason_offers_cheapest_option(client):
    body = decline(client, "battery", "cost").json()
    assert body["fix"]["type"] == "cheaper_option"
    assert body["fix"]["option"] == {"id": "value", "label": "Value battery", "price": 140}
    assert body["fix"]["text"] == "The lowest safe option is Value battery at $140. Waiting 3 months could cost $210."


def test_trust_reason_shows_evidence(client):
    body = decline(client, "cabin", "trust").json()
    assert body["fix"]["type"] == "evidence"
    assert body["fix"]["why"]


def test_overdue_item_gets_short_grace(client):
    body = decline(client, "oil", "cost").json()
    assert body["shortGrace"] is True
    assert body["contract"]["safeUntilDate"] == "2026-12-16"         # 14 days, not "55 days ago"
    assert "short extra window" in body["message"]


def test_brakes_cannot_be_declined(client):
    res = decline(client, "brakes", "cost")
    assert res.status_code == 409
    assert "safety item" in res.json()["detail"]
    with connect() as db:
        assert db.execute("SELECT COUNT(*) FROM declines WHERE vin = ?", (SARAH_VIN,)).fetchone()[0] == 0


def test_cannot_defer_twice(client):
    h = auth(client)
    assert decline(client, "tires", "time", h).status_code == 201
    res = decline(client, "tires", "cost", h)
    assert res.status_code == 409 and "already put off" in res.json()["detail"]


def test_bad_reason_and_unknown_item(client):
    assert decline(client, "tires", "lazy").status_code == 422
    assert decline(client, "wipers", "time").status_code == 404


def test_decline_needs_owner(client):
    assert client.post(f"/api/vehicle/{SARAH_VIN}/items/tires/decline", json={"reason": "time"}).status_code == 401


def test_list_and_cancel(client):
    h = auth(client)
    cid = decline(client, "tires", "time", h).json()["contract"]["id"]
    listed = client.get(f"/api/vehicle/{SARAH_VIN}/deferrals", headers=h).json()
    assert [c["itemId"] for c in listed] == ["tires"]

    res = client.delete(f"/api/vehicle/{SARAH_VIN}/deferrals/{cid}", headers=h)
    assert res.status_code == 200 and res.json()["status"] == "cancelled"
    assert card_item(client, "tires", h)["status"] is None          # back to normal
    assert card_item(client, "tires", h)["canDefer"] is True
    assert client.delete(f"/api/vehicle/{SARAH_VIN}/deferrals/{cid}", headers=h).status_code == 409
    assert client.delete(f"/api/vehicle/{SARAH_VIN}/deferrals/99999", headers=h).status_code == 404
    # Can be deferred again after cancelling.
    assert decline(client, "tires", "cost", h).status_code == 201


def test_contract_follows_chosen_dealer(client):
    h = auth(client)
    client.put(f"/api/vehicle/{SARAH_VIN}/service-center", json={"dealerId": "prime"}, headers=h)
    body = decline(client, "tires", "cost", h).json()
    assert body["contract"]["serviceCenter"]["id"] == "prime"
    with connect() as db:
        assert db.execute("SELECT value_usd FROM declines WHERE id = ?", (body["declineId"],)).fetchone()[0] == 49


@pytest.mark.parametrize("days, expected_days, short", [(20, 20, False), (3, 14, True), (-55, 14, True),
                                                        (400, 180, False), (None, 180, False)])
def test_safe_until_rule(days, expected_days, short):
    until, miles, was_short = safe_until(days, 1000, 10, date(2026, 1, 1))
    assert (until - date(2026, 1, 1)).days == expected_days
    assert miles == 1000 + expected_days * 10
    assert was_short is short
