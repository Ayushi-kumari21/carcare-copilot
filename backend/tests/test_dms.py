"""The dealer-system (DMS) connector: sample data, appointments sent back, and the data-sources panel."""
import pytest

from app.seed import SARAH_VIN

URL = f"/api/vehicle/{SARAH_VIN}"


@pytest.fixture
def h(client):
    t = client.post("/api/auth/verify-otp", json={"vin": SARAH_VIN, "code": "1234"}).json()["token"]
    return {"Authorization": f"Bearer {t}"}


def slot(client, h, day=0, n=0):
    return client.get(f"{URL}/slots", headers=h).json()["days"][day]["slots"][n]["id"]


def sources(client, store="all"):
    return client.get("/api/dealer/data-sources", params={"store": store}).json()


def test_sources_are_labelled_honestly(client):
    s = {x["id"]: x for x in sources(client)["sources"]}
    assert s["dms"]["mode"] == "sample" and s["dms"]["modeText"] == "Sample data"
    assert s["email"]["mode"] == "outbox"           # tests never send real email
    assert s["ai"]["mode"] == "rules"               # no AI key in tests
    assert s["nhtsa"]["mode"] in ("live", "cached")


def test_demo_bookings_were_sent_to_the_scheduler(client):
    sent = sources(client)["sent"]
    assert sent["count"] > 0
    assert all(r["status"] == "sample" for r in sent["latest"])


def test_booking_move_and_cancel_go_to_the_dealer_scheduler(client, h):
    before = sources(client, "apex")["sent"]["count"]
    b = client.post(f"{URL}/bookings", headers=h,
                    json={"slot": slot(client, h), "items": [{"itemId": "brakes"}], "pickup": True}).json()
    latest = sources(client, "apex")["sent"]["latest"][0]
    assert latest["action"] == "create" and latest["bookingId"] == b["id"]
    record = latest["record"]
    assert record["vin"] == SARAH_VIN and record["customer"] == "Sarah Miller"
    assert record["jobs"][0]["opCode"] == "BRK-FPAD" and record["transport"] == "pickup"
    assert record["estimateTotal"] == b["total"]

    moved = client.post(f"{URL}/bookings", headers=h,
                        json={"slot": slot(client, h, day=1), "items": [{"itemId": "brakes"}],
                              "replaces": b["id"]}).json()
    latest = sources(client, "apex")["sent"]["latest"][0]
    assert latest["action"] == "move" and latest["bookingId"] == moved["id"]

    client.delete(f"{URL}/bookings/{moved['id']}", headers=h)
    latest = sources(client, "apex")["sent"]["latest"][0]
    assert latest["action"] == "cancel" and latest["actionText"] == "Appointment cancelled"
    assert sources(client, "apex")["sent"]["count"] == before + 3
    assert all(r["dealer"] == "Prime Honda" for r in sources(client, "prime")["sent"]["latest"])
