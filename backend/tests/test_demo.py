"""Step 10: Simulate Time and Reset Demo."""
from datetime import date

import pytest

from app.db import connect
from app.seed import SARAH_VIN

URL = f"/api/vehicle/{SARAH_VIN}"


@pytest.fixture
def h(client):
    t = client.post("/api/auth/verify-otp", json={"vin": SARAH_VIN, "code": "1234"}).json()["token"]
    return {"Authorization": f"Bearer {t}"}


def simulate(client, days=None):
    return client.post("/api/demo/simulate-time", json={} if days is None else {"days": days}).json()


def items(client, h):
    return {i["id"]: i for i in client.get(f"{URL}/health", headers=h).json()["items"]}


def defer_tires(client, h):
    # Today is 2026-12-02: tires are safe until Dec 22 (20 days).
    return client.post(f"{URL}/items/tires/decline", json={"reason": "time"}, headers=h).json()


def test_clock(client):
    c = client.get("/api/demo/clock").json()
    assert c["today"] == "2026-12-02" and c["label"] == "Dec 2, 2026"


def test_default_jump_is_45_days_and_cars_drive(client, h):
    r = simulate(client)
    assert r["today"] == "2027-01-16" and r["days"] == 45
    assert client.get(f"{URL}/owner", headers=h).json()["odometer"] == 48230 + 990     # 45 x 22 mi/day
    assert client.get("/api/demo/clock").json()["today"] == "2027-01-16"


def test_short_jump_promise_still_safe(client, h):
    d = defer_tires(client, h)
    r = simulate(client, 10)
    mine = [s for s in r["stillSafe"] if s["contractId"] == d["contract"]["id"]][0]
    assert mine["daysLeft"] == 10 and mine["text"] == "Tire rotation: still safe for 10 more days."
    assert all(e["vin"] != SARAH_VIN for e in r["expired"])
    assert items(client, h)["tires"]["status"]["type"] == "deferred"


def test_long_jump_promise_expires_and_reminds(client, h):
    d = defer_tires(client, h)
    r = simulate(client, 45)
    assert any(e["contractId"] == d["contract"]["id"] for e in r["expired"])
    with connect() as db:
        c = db.execute("SELECT * FROM deferral_contracts WHERE id = ?", (d["contract"]["id"],)).fetchone()
        assert (c["status"], c["reminder_sent"], c["expired_at"][:10]) == ("expired", 1, "2026-12-23")
    msgs = client.get(f"{URL}/outbox", headers=h).json()
    reminder = [m for m in msgs if m["kind"] == "reminder"]
    assert {m["channel"] for m in reminder} == {"email", "sms"}
    assert "tire rotation is now due" in reminder[0]["body"]
    tires = items(client, h)["tires"]
    assert tires["status"] is None and tires["canDefer"] is True and tires["urgency"] == "high"


def test_booking_after_reminder_counts_as_came_back(client, h):
    d = defer_tires(client, h)
    simulate(client, 45)
    slot = client.get(f"{URL}/slots", headers=h).json()["days"][0]["slots"][0]["id"]
    b = client.post(f"{URL}/bookings", json={"slot": slot, "items": [{"itemId": "tires"}]}, headers=h).json()
    assert b["afterDeferral"] is True and b["promisesKept"] == 1
    with connect() as db:
        assert db.execute("SELECT status FROM deferral_contracts WHERE id = ?",
                          (d["contract"]["id"],)).fetchone()[0] == "converted"
        assert db.execute("SELECT outcome FROM declines WHERE id = ?", (d["declineId"],)).fetchone()[0] == "recovered"


def test_past_booking_completes_and_resets_item(client, h):
    slot = client.get(f"{URL}/slots", headers=h).json()["days"][0]["slots"][0]["id"]   # Dec 3
    b = client.post(f"{URL}/bookings", json={"slot": slot, "items": [{"itemId": "brakes"}]}, headers=h).json()
    r = simulate(client, 5)
    assert b["id"] in r["bookingsCompleted"]
    brakes = items(client, h)["brakes"]
    assert brakes["urgency"] == "low" and brakes["locked"] is False and brakes["status"] is None
    assert brakes["finding"].startswith("New pads fitted on Dec 3, 2026")
    assert brakes["source"]["label"] == "Measured at Apex Honda on Dec 3, 2026"
    assert client.get(f"{URL}/bookings", headers=h).json()[0]["status"] == "completed"


def test_never_came_back_becomes_lost(client, h):
    d = defer_tires(client, h)
    simulate(client, 45)                     # expired Dec 23, only ~24 days ago
    with connect() as db:
        assert db.execute("SELECT outcome FROM declines WHERE id = ?", (d["declineId"],)).fetchone()[0] == "pending"
    simulate(client, 10)                     # now more than 30 days after it ended
    with connect() as db:
        assert db.execute("SELECT outcome FROM declines WHERE id = ?", (d["declineId"],)).fetchone()[0] == "lost"


def test_days_must_be_sensible(client):
    assert client.post("/api/demo/simulate-time", json={"days": 0}).status_code == 422
    assert client.post("/api/demo/simulate-time", json={"days": 400}).status_code == 422


def test_reset_puts_everything_back(client, h):
    defer_tires(client, h)
    simulate(client, 45)
    r = client.post("/api/demo/reset").json()
    assert r["today"] == date.today().isoformat()
    assert client.get(f"{URL}/health", headers=h).status_code == 401           # logged out
    t = client.post("/api/auth/verify-otp", json={"vin": SARAH_VIN, "code": "1234"}).json()["token"]
    h2 = {"Authorization": f"Bearer {t}"}
    assert client.get(f"{URL}/owner", headers=h2).json()["odometer"] == 48230
    assert client.get(f"{URL}/deferrals", headers=h2).json() == []


def test_other_customers_come_back_after_reminders(client):
    before = client.get("/api/dealer/honesty", params={"store": "all"}).json()
    r = simulate(client, 45)
    assert r["otherCustomersCameBack"] > 0
    after = client.get("/api/dealer/honesty", params={"store": "all"}).json()
    assert after["cameBack"] == before["cameBack"] + r["otherCustomersCameBack"]
    # Same result every run.
    client.post("/api/demo/reset")
    from app.seed import reset
    reset(today=date(2026, 12, 2))
    assert simulate(client, 45)["otherCustomersCameBack"] == r["otherCustomersCameBack"]


def test_simulated_visits_never_on_sundays(client):
    """Service centers are closed on Sundays, also for visits made while time is simulated."""
    from datetime import datetime
    from app.db import connect
    for days in (10, 30, 45, 90):
        client.post("/api/demo/simulate-time", json={"days": days})
    with connect() as db:
        days = [datetime.fromisoformat(r[0]).weekday() for r in db.execute("SELECT slot_at FROM bookings")]
    assert days and 6 not in days
