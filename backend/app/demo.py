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

from app import config, health_card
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
            db.execute(
                "INSERT INTO outbox (customer_id, dealer_id, channel, to_addr, subject, body, urgency, kind, "
                "status, created_at) VALUES (?,?,?,?,?,?, 'high', 'reminder', 'recorded', ?)",
                (customer["id"], dealer["id"], channel, to, subject, text, stamp))


def _mark_done(db, booking, done_on: date, odo_then: int) -> None:
    """A finished booking: its items start a fresh cycle."""
    for item_id in json.loads(booking["item_ids"]):
        item = db.execute("SELECT * FROM service_catalog WHERE id = ?", (item_id,)).fetchone()
        if item is None:
            continue
        finding = f"Done on {nice_date(done_on)} (booking {booking['id']})."
        if item["wear_unit"]:
            db.execute(
                "UPDATE vehicle_items SET last_done_mi = ?, last_done_date = ?, measured_value = ?, "
                "measured_at_mi = ?, finding = ? WHERE vin = ? AND item_id = ?",
                (odo_then, done_on.isoformat(), item["wear_new"], odo_then,
                 f"New pads fitted on {nice_date(done_on)} ({item['wear_new']:g} {item['wear_unit']}).",
                 booking["vin"], item_id))
        else:
            db.execute(
                "UPDATE vehicle_items SET last_done_mi = ?, last_done_date = ?, finding = ? WHERE vin = ? AND item_id = ?",
                (odo_then, done_on.isoformat(), finding, booking["vin"], item_id))
    db.execute("UPDATE vehicles SET last_service_date = ? WHERE vin = ? "
               "AND (last_service_date IS NULL OR last_service_date < ?)",
               (done_on.isoformat(), booking["vin"], done_on.isoformat()))


def simulate(db: sqlite3.Connection, days: int) -> dict:
    old = health_card.today(db)
    new = old + timedelta(days=days)
    stamp = _stamp(new)

    # 1. Calendar and odometers.
    db.execute("UPDATE app_clock SET today = ?, updated_at = ? WHERE id = 1",
               (new.isoformat(), datetime.now().isoformat(timespec="seconds")))
    db.execute("UPDATE vehicles SET odometer_mi = odometer_mi + CAST(ROUND(? * COALESCE(miles_per_day, 0)) AS INTEGER)",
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

    parts = [f"Moved to {nice_date(new)}."]
    parts.append(f"{len(expired)} promise{'s' if len(expired) != 1 else ''} expired, "
                 f"{len(expired)} reminder{'s' if len(expired) != 1 else ''} sent.")
    if completed:
        parts.append(f"{len(completed)} booking{'s' if len(completed) != 1 else ''} completed.")
    return {
        "from": old.isoformat(),
        "today": new.isoformat(),
        "days": days,
        "expired": expired,
        "remindersSent": len(expired),
        "stillSafe": still_safe,
        "bookingsCompleted": completed,
        "declinesLost": lost,
        "summary": " ".join(parts),
    }


def reset_demo() -> dict:
    """Rebuild the demo database with today's real date."""
    from app import auth, nhtsa
    from app.seed import reset
    reset(config.DATABASE_PATH, date.today())
    auth._wrong_codes.clear()
    nhtsa._last_failure = None
    return {"today": date.today().isoformat(),
            "message": "Demo reset. Everyone is logged out; log in again with code 1234."}
