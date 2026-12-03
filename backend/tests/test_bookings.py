"""Step 9: slots, booking, cancelling and the outbox."""
import pytest

from app.db import connect
from app.seed import SARAH_VIN

URL = f"/api/vehicle/{SARAH_VIN}"


@pytest.fixture
def h(client):
    t = client.post("/api/auth/verify-otp", json={"vin": SARAH_VIN, "code": "1234"}).json()["token"]
    return {"Authorization": f"Bearer {t}"}


def first_free(client, h, day=0, n=0):
    return client.get(f"{URL}/slots", headers=h).json()["days"][day]["slots"][n]["id"]


def book(client, h, items, slot=None):
    return client.post(f"{URL}/bookings", headers=h,
                       json={"slot": slot or first_free(client, h), "items": items})


def one(sql, *args):
    with connect() as db:
        return db.execute(sql, args).fetchone()


# ---------- slots ----------

def test_slots_next_seven_open_days(client, h):
    s = client.get(f"{URL}/slots", headers=h).json()
    assert s["serviceCenter"]["name"] == "Apex Honda"
    days = [d["date"] for d in s["days"]]
    assert len(days) == 7
    assert days[0] == "2026-12-03"                     # starts tomorrow (today is Dec 2)
    assert "2026-12-06" not in days                    # Sunday: closed
    assert s["days"][0]["slots"][0] == {"id": "2026-12-03T08:00", "label": "Thu, Dec 3 · 8:00 AM"}


def test_taken_slot_disappears(client, h):
    slot = first_free(client, h)
    assert book(client, h, [{"itemId": "brakes"}], slot).status_code == 201
    ids = [x["id"] for d in client.get(f"{URL}/slots", headers=h).json()["days"] for x in d["slots"]]
    assert slot not in ids


# ---------- booking ----------

def test_book_brakes_with_chosen_option(client, h):
    res = book(client, h, [{"itemId": "brakes", "optionId": "after"}])
    assert res.status_code == 201
    b = res.json()
    assert b["id"].startswith("BK") and b["status"] == "confirmed"
    assert b["items"] == [{"itemId": "brakes", "name": "Front brake pads", "optionId": "after",
                           "optionLabel": "Premium aftermarket", "price": 219}]
    assert b["total"] == 219 and b["source"] == "app" and b["afterDeferral"] is False
    assert b["slot"] == "Thu, Dec 3 · 8:00 AM"
    brakes = {i["id"]: i for i in client.get(f"{URL}/health", headers=h).json()["items"]}["brakes"]
    assert brakes["status"] == {"type": "booked", "slot": "Thu, Dec 3 · 8:00 AM", "bookingId": b["id"]}


def test_no_option_means_best_quality_and_total_adds_up(client, h):
    b = book(client, h, [{"itemId": "brakes"}, {"itemId": "oil", "optionId": "after"}]).json()
    assert [i["price"] for i in b["items"]] == [289, 74]
    assert b["total"] == 363


def test_prices_come_from_chosen_dealer(client, h):
    client.put(f"{URL}/service-center", json={"dealerId": "prime"}, headers=h)
    b = book(client, h, [{"itemId": "brakes", "optionId": "value"}]).json()
    assert b["total"] == 159 and b["serviceCenter"]["name"] == "Prime Honda"


def test_booking_put_off_item_keeps_the_promise(client, h):
    d = client.post(f"{URL}/items/tires/decline", json={"reason": "time"}, headers=h).json()
    b = book(client, h, [{"itemId": "tires"}]).json()
    assert b["source"] == "reminder" and b["afterDeferral"] is True and b["promisesKept"] == 1
    assert one("SELECT status FROM deferral_contracts WHERE id = ?", d["contract"]["id"])[0] == "converted"
    dec = one("SELECT outcome, booking_id FROM declines WHERE id = ?", d["declineId"])
    assert tuple(dec) == ("recovered", b["id"])


def test_cancel_undoes_the_promise_and_frees_slot(client, h):
    d = client.post(f"{URL}/items/tires/decline", json={"reason": "time"}, headers=h).json()
    slot = first_free(client, h)
    b = book(client, h, [{"itemId": "tires"}], slot).json()
    res = client.delete(f"{URL}/bookings/{b['id']}", headers=h)
    assert res.status_code == 200 and res.json()["status"] == "cancelled"
    assert one("SELECT status FROM deferral_contracts WHERE id = ?", d["contract"]["id"])[0] == "active"
    assert one("SELECT outcome FROM declines WHERE id = ?", d["declineId"])[0] == "pending"
    assert book(client, h, [{"itemId": "oil"}], slot).status_code == 201          # slot is free again
    assert client.delete(f"{URL}/bookings/{b['id']}", headers=h).status_code == 409
    assert client.delete(f"{URL}/bookings/BK0001", headers=h).status_code == 404


def test_list_bookings(client, h):
    b = book(client, h, [{"itemId": "brakes"}]).json()
    listed = client.get(f"{URL}/bookings", headers=h).json()
    assert listed[0]["id"] == b["id"]


# ---------- refusals ----------

@pytest.mark.parametrize("slot", ["tomorrow 9am", "2026-12-02T09:00", "2026-12-06T09:00",
                                  "2026-12-03T09:15", "2027-03-01T09:00"])
def test_bad_slots(client, h, slot):
    assert book(client, h, [{"itemId": "brakes"}], slot).status_code == 422


def test_slot_already_taken(client, h):
    slot = first_free(client, h)
    book(client, h, [{"itemId": "brakes"}], slot)
    res = book(client, h, [{"itemId": "oil"}], slot)
    assert res.status_code == 409 and "took that slot" in res.json()["detail"]


def test_item_already_booked(client, h):
    book(client, h, [{"itemId": "brakes"}])
    res = book(client, h, [{"itemId": "brakes"}], first_free(client, h, 1))
    assert res.status_code == 409 and "already booked" in res.json()["detail"]


def test_bad_items(client, h):
    assert book(client, h, []).status_code == 422
    assert book(client, h, [{"itemId": "brakes"}, {"itemId": "brakes"}]).status_code == 422
    assert book(client, h, [{"itemId": "wipers"}]).status_code == 404
    assert book(client, h, [{"itemId": "brakes", "optionId": "gold"}]).status_code == 422


def test_booking_needs_owner(client):
    assert client.post(f"{URL}/bookings", json={"slot": "2026-12-03T09:00", "items": [{"itemId": "brakes"}]}
                       ).status_code == 401
    assert client.get(f"{URL}/slots").status_code == 401


# ---------- outbox ----------

def test_booking_sends_email_and_sms(client, h):
    b = book(client, h, [{"itemId": "brakes", "optionId": "after"}]).json()
    msgs = client.get(f"{URL}/outbox", headers=h).json()
    sms, email = msgs[0], msgs[1]
    assert sms["channel"] == "sms" and sms["kind"] == "booking"
    assert sms["body"] == f"CarCare: booked Thu, Dec 3 · 8:00 AM at Apex Honda. Total $219. Ref {b['id']}."
    assert email["channel"] == "email" and email["urgency"] == "critical"
    assert "Front brake pads (Premium aftermarket)" in email["body"]
    assert all(m["status"] == "recorded" for m in msgs)
