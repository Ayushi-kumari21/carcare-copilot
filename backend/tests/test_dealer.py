"""Step 11: dealer console data."""
import pytest

from app.seed import SARAH_VIN

URL = f"/api/vehicle/{SARAH_VIN}"


def get(client, path, store="all", **params):
    return client.get(f"/api/dealer/{path}", params={"store": store, **params}).json()


@pytest.fixture
def h(client):
    t = client.post("/api/auth/verify-otp", json={"vin": SARAH_VIN, "code": "1234"}).json()["token"]
    return {"Authorization": f"Bearer {t}"}


def test_stores(client):
    assert [s["id"] for s in client.get("/api/dealer/stores").json()] == ["apex", "prime", "all"]


def test_bad_store(client):
    assert client.get("/api/dealer/summary", params={"store": "nope"}).status_code == 422


def test_honesty_score_from_demo_history(client):
    hs = get(client, "honesty")
    assert (hs["cameBack"], hs["didNotReturn"], hs["active"], hs["score"]) == (12, 6, 7, 67)
    assert hs["text"] == '12 of 18 customers we told "safe to wait" came back (67%).'


def test_stores_add_up_to_all(client):
    a, p, al = (get(client, "summary", s) for s in ("apex", "prime", "all"))
    for key in ("recoveredRevenue", "recoverableRevenue", "lostRevenue", "activePromises"):
        assert a[key] + p[key] == al[key]
    assert a["upcomingBookings"]["count"] + p["upcomingBookings"]["count"] == al["upcomingBookings"]["count"]
    assert al["store"]["name"] == "All Regional Stores"


def test_store_only_sees_its_own_rows(client):
    assert all(b["serviceCenter"]["id"] == "apex" for b in get(client, "bookings", "apex"))
    assert all(b["serviceCenter"]["id"] == "prime" for b in get(client, "bookings", "prime"))


def test_inbox_upcoming_first(client):
    rows = get(client, "bookings", "all")
    statuses = [r["status"] for r in rows]
    n = statuses.count("confirmed")
    assert n == 6 and statuses[:n] == ["confirmed"] * n
    upcoming = [r["slotAt"] for r in rows[:n]]
    assert upcoming == sorted(upcoming)
    assert all(r["createdAt"][:10] <= "2026-12-02" for r in rows)        # nothing booked "in the future"
    assert get(client, "bookings", "all", status="completed")[0]["status"] == "completed"


def test_declines_breakdown(client):
    d = get(client, "declines")
    assert d["total"] == 60
    assert [r["label"] for r in d["byReason"]] == ["Too costly", "Not sure it's needed", "Bad timing"]
    assert sum(r["count"] for r in d["byReason"]) == 60
    assert sum(r["count"] for r in d["byItem"]) == 60
    assert sum(v["count"] for v in d["outcomes"].values()) == 60
    assert len(d["recent"]) == 10


def test_sarah_shows_up_live(client, h):
    before = get(client, "summary", "apex")
    client.post(f"{URL}/items/tires/decline", json={"reason": "cost"}, headers=h)
    mid = get(client, "summary", "apex")
    assert mid["recoverableRevenue"] == before["recoverableRevenue"] + 59
    assert mid["activePromises"] == before["activePromises"] + 1
    assert any(p["customer"] == "Sarah Miller" for p in get(client, "promises", "apex"))
    assert not any(p["customer"] == "Sarah Miller" for p in get(client, "promises", "prime"))

    client.post("/api/demo/simulate-time", json={"days": 45})
    expired = get(client, "honesty", "apex")
    slot = client.get(f"{URL}/slots", headers=h).json()["days"][0]["slots"][0]["id"]
    b = client.post(f"{URL}/bookings", json={"slot": slot, "items": [{"itemId": "tires"}]}, headers=h).json()

    after = get(client, "honesty", "apex")
    assert after["cameBack"] == expired["cameBack"] + 1
    assert after["didNotReturn"] == expired["didNotReturn"] - 1
    inbox = get(client, "bookings", "apex")
    mine = [r for r in inbox if r["id"] == b["id"]][0]
    assert mine["badge"] == "Came back after reminder" and mine["customer"] == "Sarah Miller"
    assert mine["items"] == ["Tire rotation (Rotation + balance)"]


def test_promises_soonest_first(client):
    ps = get(client, "promises")
    assert len(ps) == 7
    assert [p["safeUntilDate"] for p in ps] == sorted(p["safeUntilDate"] for p in ps)


def test_roi_defaults(client):
    r = get(client, "roi-defaults")
    d = r["defaults"]
    assert d["recoveryRatePercent"] == 38 and d["monthlyRepairOrders"] == 1200   # 23 of 60 declines won back
    assert 0 < d["declineRatePercent"] < 100 and d["averageRepairValue"] > 0
    assert r["exampleAnnualAddedRevenue"] == round(1200 * 12 * d["declineRatePercent"] / 100
                                                   * d["averageRepairValue"] * 38 / 100)
