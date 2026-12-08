"""Step 10: Simulate Time and Reset Demo.

Simulate Time moves the app's own calendar forward (real time is untouched):
1. today += N days, every car drives N x its miles-per-day
2. "safe until" promises whose date or mileage has passed expire, and a reminder is sent
3. bookings whose day has passed are completed, and their items count as done
4. declines that never came back are marked lost (30 days after the promise ended,
   or 60 days after a decline with no promise), same rules as the demo history
The health card needs no update: urgency is always computed from today and the odometer.
"""
import json
import sqlite3
from datetime import date, datetime, time, timedelta

from app import config, health_card, notify
from app.deferrals import nice_date

LOST_AFTER_EXPIRY_DAYS = 30
LOST_WITHOUT_PROMISE_DAYS = 60


def _stamp(d: date, hour: int = 9) -> str:
    return datetime.combine(d, time(hour, 0)).isoformat(timespec="seconds")


def clock(db: sqlite3.Connection) -> dict:
    row = db.execute("SELECT * FROM app_clock WHERE id = 1").fetchone()
    today = date.fromisoformat(row["today"])
    return {"today": row["today"], "label": nice_date(today),
            "daysAhead": (today - date.today()).days, "updatedAt": row["updated_at"]}


def _send_reminder(db, contract, customer, dealer, item, stamp) -> None:
    first = customer["name"].split()[0]
    body = (f"Hi {first}, your {item['name'].lower()} is now due. Your safe-until date "
            f"({nice_date(date.fromisoformat(contract['safe_until_date']))}) has passed. "
            f"Book at {dealer['name']} in one tap in the CarCare app.")
    sms = f"CarCare: {first}, your {item['name'].lower()} is now due. Book in one tap at {dealer['name']}."
    for channel, to, subject, text in (("email", customer["email"], f"Time for your {item['name'].lower()}", body),
                                       ("sms", customer["phone"], None, sms)):
        if to:
            cur = db.execute(
                "INSERT INTO outbox (customer_id, dealer_id, channel, to_addr, subject, body, urgency, kind, "
                "status, created_at) VALUES (?,?,?,?,?,?, 'high', 'reminder', 'recorded', ?)",
                (customer["id"], dealer["id"], channel, to, subject, text, stamp))
            notify.deliver(db, cur.lastrowid)


def _mark_done(db, booking, done_on: date, odo_then: int) -> None:
    """A finished booking: its items start a fresh cycle."""
    for item_id in json.loads(booking["item_ids"]):
        if item_id == "recall":            # recall repairs done: the car has no open recalls any more
            db.execute("DELETE FROM recalls WHERE vin = ?", (booking["vin"],))
            continue
        item = db.execute("SELECT * FROM service_catalog WHERE id = ?", (item_id,)).fetchone()
        if item is None:
            continue
        finding = f"Done on {nice_date(done_on)} (booking {booking['id']})."
        if item["wear_unit"]:
            db.execute(
                "UPDATE vehicle_items SET last_done_mi = ?, last_done_date = ?, measured_value = ?, "
                "measured_at_mi = ?, finding = ?, data_source = 'measured', checked_on = ?, checked_by = ? "
                "WHERE vin = ? AND item_id = ?",
                (odo_then, done_on.isoformat(), item["wear_new"], odo_then,
                 f"New pads fitted on {nice_date(done_on)} ({item['wear_new']:g} {item['wear_unit']}).",
                 done_on.isoformat(), booking["dealer_id"], booking["vin"], item_id))
        else:
            db.execute(
                "UPDATE vehicle_items SET last_done_mi = ?, last_done_date = ?, finding = ?, data_source = 'record', "
                "checked_on = ?, checked_by = ? WHERE vin = ? AND item_id = ?",
                (odo_then, done_on.isoformat(), finding, done_on.isoformat(), booking["dealer_id"],
                 booking["vin"], item_id))
    db.execute("UPDATE vehicles SET last_service_date = ? WHERE vin = ? "
               "AND (last_service_date IS NULL OR last_service_date < ?)",
               (done_on.isoformat(), booking["vin"], done_on.isoformat()))


COMEBACK_PERCENT = 70


def _background_comebacks(db, new: date) -> int:
    """Background demo customers (not Sarah, not real sign-ups) whose promise expired:
    about 70% book within 1-7 days of the reminder."""
    from app.seed import BACKGROUND_PRICES, SARAH_VIN
    rows = db.execute(
        """SELECT dc.*, d.id AS decline_id, d.customer_id FROM deferral_contracts dc
           JOIN declines d ON d.id = dc.decline_id JOIN customers c ON c.id = d.customer_id
           WHERE dc.status = 'expired' AND d.outcome = 'pending' AND dc.vin != ?
             AND c.email LIKE '%@example.com'""", (SARAH_VIN,)).fetchall()
    n = 0
    for c in rows:
        if (c["id"] * 37) % 100 >= COMEBACK_PERCENT:
            continue
        back_on = date.fromisoformat(c["expired_at"][:10]) + timedelta(days=c["id"] % 7 + 1)
        if back_on.weekday() == 6:                # closed on Sundays: they come on Monday
            back_on += timedelta(days=1)
        if back_on >= new:
            continue
        num = db.execute("SELECT MAX(CAST(SUBSTR(id, 3) AS INTEGER)) FROM bookings").fetchone()[0] or 1000
        bid = f"BK{num + 1}"
        db.execute(
            "INSERT INTO bookings (id, vin, customer_id, dealer_id, slot, slot_at, item_ids, total_usd, status, "
            "source, created_at) VALUES (?,?,?,?,?,?,?,?, 'completed', 'reminder', ?)",
            (bid, c["vin"], c["customer_id"], c["dealer_id"], f"{back_on:%a, %b} {back_on.day} · 10:30 AM",
             f"{back_on.isoformat()}T10:30", json.dumps([c["item_id"]]),
             BACKGROUND_PRICES.get(c["item_id"], 150), _stamp(back_on)))
        db.execute("UPDATE deferral_contracts SET status = 'converted' WHERE id = ?", (c["id"],))
        db.execute("UPDATE declines SET outcome = 'recovered', resolved_at = ?, booking_id = ? WHERE id = ?",
                   (_stamp(back_on, 12), bid, c["decline_id"]))
        n += 1
    return n


def simulate(db: sqlite3.Connection, days: int) -> dict:
    old = health_card.today(db)
    new = old + timedelta(days=days)
    stamp = _stamp(new)

    # 1. Calendar and odometers.
    db.execute("UPDATE app_clock SET today = ?, updated_at = ? WHERE id = 1",
               (new.isoformat(), datetime.now().isoformat(timespec="seconds")))
    db.execute("UPDATE vehicles SET odometer_before = NULL, odometer_mi = odometer_mi + CAST(ROUND(? * COALESCE(miles_per_day, 0)) AS INTEGER)",
               (days,))

    # 2. Finished bookings (before promises, so a booking on the last safe day still counts).
    completed = []
    for b in db.execute("SELECT * FROM bookings WHERE status = 'confirmed' AND slot_at IS NOT NULL "
                        "AND substr(slot_at, 1, 10) < ?", (new.isoformat(),)).fetchall():
        done_on = date.fromisoformat(b["slot_at"][:10])
        car = db.execute("SELECT * FROM vehicles WHERE vin = ?", (b["vin"],)).fetchone()
        odo_then = car["odometer_mi"] - round((new - done_on).days * (car["miles_per_day"] or 0))
        db.execute("UPDATE bookings SET status = 'completed' WHERE id = ?", (b["id"],))
        _mark_done(db, b, done_on, odo_then)
        completed.append(b["id"])

    # 3. Promises that ran out -> expired + reminder.
    expired = []
    for c in db.execute(
            """SELECT dc.*, v.odometer_mi FROM deferral_contracts dc JOIN vehicles v ON v.vin = dc.vin
               WHERE dc.status = 'active' AND (dc.safe_until_date < ? OR v.odometer_mi >= dc.safe_until_mi)""",
            (new.isoformat(),)).fetchall():
        until = date.fromisoformat(c["safe_until_date"])
        ended = min(until + timedelta(days=1), new)
        db.execute("UPDATE deferral_contracts SET status = 'expired', expired_at = ?, reminder_sent = 1 WHERE id = ?",
                   (_stamp(ended), c["id"]))
        customer = db.execute("SELECT c.* FROM vehicles v JOIN customers c ON c.id = v.customer_id WHERE v.vin = ?",
                              (c["vin"],)).fetchone()
        dealer = db.execute("SELECT * FROM dealers WHERE id = ?", (c["dealer_id"],)).fetchone()
        item = db.execute("SELECT * FROM service_catalog WHERE id = ?", (c["item_id"],)).fetchone()
        _send_reminder(db, c, customer, dealer, item, stamp)
        expired.append({"contractId": c["id"], "vin": c["vin"], "itemId": c["item_id"], "customer": customer["name"]})

    # 3b. Other demo customers react to their reminders like real people: most come back
    #     within a week (fixed pattern, so every run of the demo looks the same).
    comebacks = _background_comebacks(db, new)

    # 4. Customers who never came back.
    lost = db.execute(
        """UPDATE declines SET outcome = 'lost', resolved_at = ?
           WHERE outcome = 'pending' AND (
             id IN (SELECT decline_id FROM deferral_contracts
                    WHERE status = 'expired' AND substr(expired_at, 1, 10) <= ?)
             OR (id NOT IN (SELECT decline_id FROM deferral_contracts)
                 AND substr(created_at, 1, 10) <= ?))""",
        (stamp, (new - timedelta(days=LOST_AFTER_EXPIRY_DAYS)).isoformat(),
         (new - timedelta(days=LOST_WITHOUT_PROMISE_DAYS)).isoformat())).rowcount

    # Promises that are still within their window (to show "time is still left" in the demo).
    still_safe = []
    for c in db.execute(
            """SELECT dc.*, v.odometer_mi, sc.name AS item_name, cu.name AS customer
               FROM deferral_contracts dc JOIN vehicles v ON v.vin = dc.vin
               JOIN service_catalog sc ON sc.id = dc.item_id JOIN customers cu ON cu.id = v.customer_id
               WHERE dc.status = 'active' ORDER BY dc.safe_until_date""").fetchall():
        left = (date.fromisoformat(c["safe_until_date"]) - new).days
        still_safe.append({"contractId": c["id"], "vin": c["vin"], "itemId": c["item_id"], "customer": c["customer"],
                           "daysLeft": left, "milesLeft": c["safe_until_mi"] - c["odometer_mi"],
                           "text": f"{c['item_name']}: still safe for {left} more day{'s' if left != 1 else ''}."})

    # 4. Items that became urgent on the new date -> email/SMS alerts by urgency.
    from app import alerts
    alerts_sent = alerts.send_all(db)

    parts = [f"Moved to {nice_date(new)}."]
    parts.append(f"{len(expired)} promise{'s' if len(expired) != 1 else ''} expired, "
                 f"{len(expired)} reminder{'s' if len(expired) != 1 else ''} sent.")
    if alerts_sent:
        parts.append(f"{alerts_sent} urgency alert{'s' if alerts_sent != 1 else ''} sent.")
    if completed:
        parts.append(f"{len(completed)} booking{'s' if len(completed) != 1 else ''} completed.")
    return {
        "from": old.isoformat(),
        "today": new.isoformat(),
        "days": days,
        "expired": expired,
        "remindersSent": len(expired),
        "alertsSent": alerts_sent,
        "stillSafe": still_safe,
        "bookingsCompleted": completed,
        "otherCustomersCameBack": comebacks,
        "declinesLost": lost,
        "summary": " ".join(parts),
    }


def reset_demo() -> dict:
    """Rebuild the demo database with today's real date."""
    from app import nhtsa
    from app.seed import reset
    reset(config.DATABASE_PATH, date.today())
    # The OTP lockout is kept on purpose: Reset Demo must not be a way around it.
    nhtsa._last_failure = None
    return {"today": date.today().isoformat(),
            "message": "Demo reset. Everyone is logged out; log in again with code 1234."}
