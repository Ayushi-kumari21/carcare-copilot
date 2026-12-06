"""Step 8: "Not now" -> a decline (why) + a deferral contract (safe until when).

Rules:
- Safety items that are locked can never be deferred (same lock as the health card).
- An item that already has an active contract or a confirmed booking can't be deferred again.
- "Safe until" comes from the same due calculation as the health card, so the numbers match.
  If the item is due very soon or overdue (non-safety only), we give a short grace period
  and remind sooner. Contracts never run longer than 6 months.
"""
import sqlite3
from datetime import date, datetime, timedelta

from app import health, health_card, notify

MIN_GRACE_DAYS = 14
MAX_DAYS = 180

REASONS = {
    "cost": "Too costly",
    "trust": "Not sure it's needed",
    "time": "Bad timing",
}

# Typical time in the shop, used for the "Bad timing" answer.
JOB_MINUTES = {"brakes": 90, "oil": 30, "tires": 20, "cabin": 15, "battery": 30,
               "alignment": 60, "coolant": 60, "spark_plugs": 90}


class DeferError(Exception):
    """Raised with a message the customer can read; status is the HTTP code."""
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def nice_date(d: date) -> str:
    return f"{d:%b} {d.day}, {d.year}"


def _stamp(db) -> str:
    """Now, on the app's (possibly simulated) calendar."""
    return datetime.combine(health_card.today(db), datetime.now().time()).isoformat(timespec="seconds")


def _duration(minutes: int) -> str:
    if minutes < 60:
        return f"about {minutes} minutes"
    hours = minutes / 60
    return f"about {hours:g} hour{'s' if hours != 1 else ''}"


def safe_until(days_left: int | None, odometer: int, miles_per_day: float, on: date) -> tuple[date, int, bool]:
    """(date, odometer, short_grace) for a new contract."""
    days = days_left if days_left is not None else MAX_DAYS
    short = days < MIN_GRACE_DAYS
    days = min(max(days, MIN_GRACE_DAYS), MAX_DAYS)
    return on + timedelta(days=days), odometer + round(days * (miles_per_day or 0)), short


def _fix(reason: str, item: dict) -> dict:
    """The answer that matches the customer's reason."""
    if reason == "cost":
        cheapest = min(item["options"], key=lambda o: o["price"]) if item["options"] else None
        later = item["skipCost"].get("3")
        text = (f"The lowest safe option is {cheapest['label']} at ${cheapest['price']}."
                if cheapest else "You can safely wait until the date below.")
        if later:
            cost = (f"${later['min']}" if later["min"] == later["max"]
                    else f"${later['min']}–${later['max']}")
            text += f" Waiting 3 months could cost {cost}."
        return {"type": "cheaper_option", "text": text,
                "option": cheapest and {"id": cheapest["id"], "label": cheapest["label"], "price": cheapest["price"]}}
    if reason == "trust":
        text = f"{item['finding']} {item['why']}".strip() if item["finding"] else item["why"]
        return {"type": "evidence", "text": text, "finding": item["finding"], "why": item["why"],
                "dueText": item["dueText"]}
    minutes = JOB_MINUTES.get(item["id"], 60)
    return {"type": "quick_visit", "minutes": minutes,
            "text": f"{item['name']} takes {_duration(minutes)}. Book a time that suits you before the date below."}


def contract_view(row) -> dict:
    until = date.fromisoformat(row["safe_until_date"])
    return {
        "id": row["id"],
        "itemId": row["item_id"],
        "itemName": row["item_name"],
        "reason": row["reason"],
        "reasonLabel": REASONS[row["reason"]],
        "safeUntilDate": row["safe_until_date"],
        "safeUntilMiles": row["safe_until_mi"],
        "text": f"Safe until {nice_date(until)} or {row['safe_until_mi']:,} mi, whichever comes first.",
        "status": row["status"],
        "serviceCenter": {"id": row["dealer_id"], "name": row["dealer_name"]},
        "createdAt": row["created_at"],
    }


_CONTRACT_SQL = """
    SELECT dc.*, d.reason, sc.name AS item_name, dl.name AS dealer_name
    FROM deferral_contracts dc
    JOIN declines d ON d.id = dc.decline_id
    JOIN service_catalog sc ON sc.id = dc.item_id
    JOIN dealers dl ON dl.id = dc.dealer_id
"""


def decline(db: sqlite3.Connection, vin: str, item_id: str, reason: str) -> dict:
    """Record a 'Not now', create the contract, and answer with a matching fix."""
    on = health_card.today(db)
    car = db.execute("SELECT * FROM vehicles WHERE vin = ?", (vin,)).fetchone()
    row = db.execute(
        """SELECT vi.*, sc.* FROM vehicle_items vi JOIN service_catalog sc ON sc.id = vi.item_id
           WHERE vi.vin = ? AND vi.item_id = ?""", (vin, item_id)).fetchone()
    if row is None:
        raise DeferError(404, "This car has no such service item.")
    item = health_card.item_view(db, car, row, on)
    if item["locked"]:
        raise DeferError(409, f"{item['name']} is a safety item due soon, so it can't be put off. "
                              "We'll help you find an option that fits your budget instead.")
    if item["status"]:
        what = "already put off" if item["status"]["type"] == "deferred" else "already booked"
        raise DeferError(409, f"{item['name']} is {what}.")

    customer = db.execute("SELECT * FROM customers WHERE id = ?", (car["customer_id"],)).fetchone()
    dealer_id = customer["dealer_id"]
    stamp = _stamp(db)
    until, until_mi, short = safe_until(item["daysLeft"], car["odometer_mi"], car["miles_per_day"], on)

    cur = db.execute(
        "INSERT INTO declines (vin, customer_id, dealer_id, item_id, reason, value_usd, created_at) "
        "VALUES (?,?,?,?,?,?,?)",
        (vin, customer["id"], dealer_id, item_id, reason, item["costNow"] or 0, stamp))
    decline_id = cur.lastrowid
    cur = db.execute(
        "INSERT INTO deferral_contracts (decline_id, vin, dealer_id, item_id, safe_until_date, safe_until_mi, created_at) "
        "VALUES (?,?,?,?,?,?,?)",
        (decline_id, vin, dealer_id, item_id, until.isoformat(), until_mi, stamp))
    contract = contract_view(db.execute(_CONTRACT_SQL + " WHERE dc.id = ?", (cur.lastrowid,)).fetchone())

    note = ("This was already due, so we can only give you a short extra window."
            if short else "We'll remind you before then.")
    cur = db.execute(
        "INSERT INTO outbox (customer_id, dealer_id, channel, to_addr, subject, body, urgency, kind, status, created_at) "
        "VALUES (?,?, 'email', ?, ?, ?, ?, 'deferral', 'recorded', ?)",
        (customer["id"], dealer_id, customer["email"],
         f"{item['name']}: safe until {nice_date(until)}",
         f"Hi {customer['name'].split()[0]}, no problem. {contract['text']} {note}",
         item["urgency"], stamp))
    notify.deliver(db, cur.lastrowid)

    return {
        "declineId": decline_id,
        "itemId": item_id,
        "reason": reason,
        "reasonLabel": REASONS[reason],
        "fix": _fix(reason, item),
        "contract": contract,
        "shortGrace": short,
        "message": f"{contract['text']} {note}",
    }


def list_contracts(db: sqlite3.Connection, vin: str) -> list[dict]:
    rows = db.execute(_CONTRACT_SQL + " WHERE dc.vin = ? ORDER BY dc.status = 'active' DESC, dc.id DESC",
                      (vin,)).fetchall()
    return [contract_view(r) for r in rows]


def cancel(db: sqlite3.Connection, vin: str, contract_id: int) -> dict:
    row = db.execute(_CONTRACT_SQL + " WHERE dc.id = ? AND dc.vin = ?", (contract_id, vin)).fetchone()
    if row is None:
        raise DeferError(404, "No such deferral for this car.")
    if row["status"] != "active":
        raise DeferError(409, f"This deferral is already {row['status']}.")
    db.execute("UPDATE deferral_contracts SET status = 'cancelled' WHERE id = ?", (contract_id,))
    return contract_view(db.execute(_CONTRACT_SQL + " WHERE dc.id = ?", (contract_id,)).fetchone())
