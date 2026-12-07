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


# ---------- booked times are shown, not hidden; visit length ----------

def test_days_list_free_and_booked_times(client, h):
    days = client.get(f"{URL}/slots", headers=h).json()["days"]
    booked = sum(len(d["booked"]) for d in days)
    total = sum(len(d["slots"]) + len(d["booked"]) for d in days)
    assert all(len(d["slots"]) + len(d["booked"]) == 7 for d in days)   # every time shown exactly once
    assert 0.05 * total <= booked <= 0.6 * total                          # the shop looks busy, not full
    assert all(not ({s["id"] for s in d["slots"]} & {s["id"] for s in d["booked"]}) for d in days)


def test_cannot_book_a_booked_time(client, h):
    day = next(d for d in client.get(f"{URL}/slots", headers=h).json()["days"] if d["booked"])
    res = book(client, h, [{"itemId": "brakes"}], day["booked"][0]["id"])
    assert res.status_code == 409


def test_booked_time_stays_the_same_between_calls(client, h):
    a = client.get(f"{URL}/slots", headers=h).json()["days"]
    b = client.get(f"{URL}/slots", headers=h).json()["days"]
    assert a == b


def test_items_say_how_long_the_job_takes(client, h):
    items = {i["id"]: i for i in client.get(f"{URL}/health", headers=h).json()["items"]}
    assert items["brakes"]["minutes"] == 90 and items["oil"]["minutes"] == 30


# ---------- free recall repairs can be booked ----------

def test_health_card_lists_recalls_in_full(client, h):
    r = client.get(f"{URL}/health", headers=h).json()["openRecalls"]
    assert r["count"] == len(r["items"]) == 5 and r["itemId"] == "recall" and r["price"] == 0
    assert all(i["campaign"] and i["remedy"] for i in r["items"]) and r["status"] is None


def test_book_recall_repairs_free(client, h):
    b = book(client, h, [{"itemId": "recall"}]).json()
    assert b["total"] == 0 and b["items"][0]["name"] == "Safety recall repairs"
    assert "5 open recalls" in b["items"][0]["optionLabel"]
    status = client.get(f"{URL}/health", headers=h).json()["openRecalls"]["status"]
    assert status["type"] == "booked" and status["bookingId"] == b["id"]
    assert book(client, h, [{"itemId": "recall"}]).status_code == 409          # can't book twice


def test_book_recall_with_other_work(client, h):
    b = book(client, h, [{"itemId": "brakes"}, {"itemId": "recall"}]).json()
    assert b["total"] == 289 and [l["itemId"] for l in b["items"]] == ["brakes", "recall"]


def test_recalls_gone_after_the_visit(client, h):
    book(client, h, [{"itemId": "recall"}])
    client.post("/api/demo/simulate-time", json={"days": 10})
    t = client.post("/api/auth/verify-otp", json={"vin": SARAH_VIN, "code": "1234"}).json()["token"]
    card = client.get(f"{URL}/health", headers={"Authorization": f"Bearer {t}"}).json()
    assert card["openRecalls"]["count"] == 0


def test_free_pickup(client):
    from app.seed import SARAH_VIN
    from tests.test_auth import bearer, login
    token = login(client).json()["token"]
    slot = client.get(f"/api/vehicle/{SARAH_VIN}/slots", headers=bearer(token)).json()["days"][0]["slots"][0]["id"]
    r = client.post(f"/api/vehicle/{SARAH_VIN}/bookings", headers=bearer(token),
                    json={"slot": slot, "items": [{"itemId": "brakes"}], "pickup": True})
    assert r.status_code == 201
    hh, mm = map(int, slot[11:].split(":"))
    assert r.json()["pickup"]["time"].endswith("AM") or r.json()["pickup"]["time"].endswith("PM")
    msgs = client.get(f"/api/vehicle/{SARAH_VIN}/outbox", headers=bearer(token)).json()
    assert any("Free pickup" in m["body"] for m in msgs if m["kind"] == "booking" and m["channel"] == "email")
    listed = client.get(f"/api/vehicle/{SARAH_VIN}/bookings", headers=bearer(token)).json()
    assert next(b for b in listed if b["id"] == r.json()["id"])["pickup"] is not None


def test_no_pickup_by_default(client):
    from app.seed import SARAH_VIN
    from tests.test_auth import bearer, login
    token = login(client).json()["token"]
    slot = client.get(f"/api/vehicle/{SARAH_VIN}/slots", headers=bearer(token)).json()["days"][0]["slots"][0]["id"]
    r = client.post(f"/api/vehicle/{SARAH_VIN}/bookings", headers=bearer(token),
                    json={"slot": slot, "items": [{"itemId": "oil"}]})
    assert r.status_code == 201 and r.json()["pickup"] is None


# ---------- changing the time ----------

def move(client, h, old_id, items, slot):
    return client.post(f"{URL}/bookings", headers=h, json={"slot": slot, "items": items, "replaces": old_id})


def test_move_booking_in_one_step(client, h):
    old = book(client, h, [{"itemId": "brakes"}], first_free(client, h, 0, 0)).json()
    new_slot = first_free(client, h, 1, 0)
    res = move(client, h, old["id"], [{"itemId": "brakes"}], new_slot)
    assert res.status_code == 201
    new = res.json()
    assert new["slotAt"] == new_slot and new["id"] != old["id"]
    assert one("SELECT status FROM bookings WHERE id = ?", old["id"])[0] == "cancelled"
    msgs = client.get(f"{URL}/outbox", headers=h).json()
    booking_msgs = [m for m in msgs if m["kind"] == "booking"]
    assert not any((m["subject"] or "").startswith("Cancelled") for m in booking_msgs)
    email = next(m for m in booking_msgs if (m["subject"] or "").startswith("Moved"))
    assert f"moved from {old['slot']}" in email["body"]
    assert any(m["channel"] == "sms" and "moved to" in m["body"] for m in booking_msgs)


def test_failed_move_keeps_the_old_booking(client, h):
    old = book(client, h, [{"itemId": "brakes"}], first_free(client, h, 0, 0)).json()
    res = move(client, h, old["id"], [{"itemId": "brakes"}], "2020-01-01T09:00")
    assert res.status_code == 422
    assert one("SELECT status FROM bookings WHERE id = ?", old["id"])[0] == "confirmed"


def test_move_needs_a_live_booking(client, h):
    assert move(client, h, "BK9999", [{"itemId": "brakes"}], first_free(client, h)).status_code == 404
    old = book(client, h, [{"itemId": "brakes"}]).json()
    client.delete(f"{URL}/bookings/{old['id']}", headers=h)
    assert move(client, h, old["id"], [{"itemId": "brakes"}], first_free(client, h)).status_code == 409
