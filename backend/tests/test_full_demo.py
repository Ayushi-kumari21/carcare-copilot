"""The whole 3-minute demo, start to finish, in the order it's shown on stage.

If this test fails, the live demo would break too.
"""
from app.seed import SARAH_VIN

URL = f"/api/vehicle/{SARAH_VIN}"


def test_full_demo_story(client):
    # 1. Public VIN lookup: car + recalls, owner's email masked.
    car = client.get(URL).json()
    assert (car["year"], car["model"], car["trim"]) == (2020, "Accord", "Sport")
    assert len(car["recalls"]) == 5 and car["hasOwner"] is True
    assert car["maskedEmail"] == "s***@example.com"

    # 2. Privacy lock: nothing private without the code.
    assert client.get(f"{URL}/health").status_code == 401
    assert client.post("/api/auth/send-otp", json={"vin": SARAH_VIN}).status_code == 200
    token = client.post("/api/auth/verify-otp", json={"vin": SARAH_VIN, "code": "1234"}).json()["token"]
    h = {"Authorization": f"Bearer {token}"}

    # 3. Health card: brakes critical and locked, tires can wait.
    items = {i["id"]: i for i in client.get(f"{URL}/health", headers=h).json()["items"]}
    assert items["brakes"]["urgency"] == "critical" and items["brakes"]["locked"] is True
    assert items["brakes"]["skipCost"]["6"]["max"] == 1100
    assert items["tires"]["canDefer"] is True

    # 4. Budget options: honest pick for a $200 budget.
    opts = client.get(f"{URL}/items/brakes/options?budget=200", headers=h).json()
    assert opts["recommendation"].startswith("Value pads fits your $200 budget")

    # 5. Safety floor: brakes can't be put off. Tires can.
    assert client.post(f"{URL}/items/brakes/decline", json={"reason": "cost"}, headers=h).status_code == 409
    deferral = client.post(f"{URL}/items/tires/decline", json={"reason": "time"}, headers=h).json()
    assert deferral["contract"]["safeUntilDate"] == "2026-12-22"
    apex_before = client.get("/api/dealer/honesty", params={"store": "apex"}).json()

    # 6. Simulate 10 days: still safe, no reminder.
    r = client.post("/api/demo/simulate-time", json={"days": 10}).json()
    assert any(s["vin"] == SARAH_VIN and s["daysLeft"] == 10 for s in r["stillSafe"])
    assert not any(m["kind"] == "reminder" for m in client.get(f"{URL}/outbox", headers=h).json())

    # 7. Simulate 35 more days: promise expires, reminder sent, tires overdue.
    r = client.post("/api/demo/simulate-time", json={"days": 35}).json()
    assert any(e["vin"] == SARAH_VIN for e in r["expired"])
    reminder = [m for m in client.get(f"{URL}/outbox", headers=h).json() if m["kind"] == "reminder"]
    assert len(reminder) == 2
    tires = {i["id"]: i for i in client.get(f"{URL}/health", headers=h).json()["items"]}["tires"]
    assert tires["urgency"] == "high" and tires["status"] is None

    # 8. Sarah comes back and books from the reminder.
    slot = client.get(f"{URL}/slots", headers=h).json()["days"][0]["slots"][0]["id"]
    b = client.post(f"{URL}/bookings", json={"slot": slot, "items": [{"itemId": "tires"}]}, headers=h)
    assert b.status_code == 201 and b.json()["afterDeferral"] is True

    # 9. Dealer console: Sarah in the inbox with the badge, honesty score went up.
    inbox = client.get("/api/dealer/bookings", params={"store": "apex"}).json()
    assert inbox[0]["customer"] == "Sarah Miller" and inbox[0]["badge"] == "Came back after reminder"
    apex_after = client.get("/api/dealer/honesty", params={"store": "apex"}).json()
    assert apex_after["score"] > apex_before["score"]
    summary = client.get("/api/dealer/summary", params={"store": "apex"}).json()
    assert summary["recoveredRevenue"] > 0

    # 10. Reset Demo: back to the start, logged out.
    client.post("/api/demo/reset")
    assert client.get(f"{URL}/health", headers=h).status_code == 401
    assert client.get("/api/dealer/honesty", params={"store": "apex"}).json()["score"] == apex_before["score"]


def test_frontends_are_allowed(client):
    """Customer app (5173) and dealer console (5174) can call the API from the browser."""
    for origin in ("http://localhost:5173", "http://localhost:5174"):
        res = client.options("/api/dealer/summary", headers={
            "Origin": origin, "Access-Control-Request-Method": "GET"})
        assert res.headers.get("access-control-allow-origin") == origin
    res = client.options("/api/dealer/summary", headers={
        "Origin": "http://evil.example", "Access-Control-Request-Method": "GET"})
    assert res.headers.get("access-control-allow-origin") is None
