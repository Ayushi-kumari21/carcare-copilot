"""Urgency-based alerts: the app tells the owner when an item becomes urgent.

How loud the alert is depends on urgency (same tiers as the health card):
  critical (safety item due within a week, or anything due within a day) -> email + SMS now, advisor calls
  high     (due in 2-7 days)                                              -> email + SMS
  medium   (due in 8-30 days)                                             -> email
  low      (30+ days, "can wait")                                         -> health card only, no message

Each item alerts once per level, so nobody gets the same message twice. Items that are already
booked or put off with a "safe until" promise don't alert. Alerts are checked when the owner opens
the health card and when the demo clock moves forward (Simulate Time).
"""
import sqlite3

from app import bookings, health_card

CHANNELS = {"critical": ("email", "sms"), "high": ("email", "sms"), "medium": ("email",)}
TIER_NAME = {"critical": "Critical", "high": "Urgent", "medium": "Plan soon"}


def _lower(level: str) -> list[str]:
    """This level and every less urgent one (already alerted at a louder level = no new alert)."""
    order = ["critical", "high", "medium", "low"]
    return order[: order.index(level) + 1]


def _texts(item: dict, level: str, first: str, dealer: str) -> tuple[str, str, str]:
    name = item["name"]
    when = item["dueText"].rstrip(".")
    when = when[:1].lower() + when[1:]                 # "about 100 miles left (about 4 days)" / "overdue by 1,200 miles"
    state = f"is {when}" if when.startswith("overdue") else f"is due soon: {when}"
    if level == "critical":
        subject = f"Urgent: {name}"
        verb = "need" if name.lower().endswith("s") else "needs"
        email = (f"Hi {first}, your {name.lower()} {verb} attention now: {when}. This is a safety item, so please "
                 f"don't wait. Book a time in the CarCare app, or reply and your advisor at {dealer} will call you today.")
        sms = f"CarCare URGENT: {name}, {when}. Please book now in the app. {dealer} will call you today."
    elif level == "high":
        subject = f"{name}: {'overdue' if when.startswith('overdue') else 'due this week'}"
        email = (f"Hi {first}, your {name.lower()} {state}. Booking this week avoids extra cost. "
                 "Open the CarCare app to see your options and book.")
        sms = f"CarCare: {name} {state}. See options and book in the app."
    else:
        subject = f"Plan ahead: {name}"
        email = (f"Hi {first}, your {name.lower()} will be due in the next few weeks: {when}. "
                 "No rush, but it's a good time to plan it. Your options and prices are in the CarCare app.")
        sms = ""
    return subject, email, sms


def send_due(db: sqlite3.Connection, vin: str, card: dict | None = None) -> list[dict]:
    """Send any alerts this car is owed now. Returns the alerts sent in this call."""
    customer = bookings._customer(db, vin)
    if customer is None:
        return []
    card = card or health_card.build(db, vin)
    dealer = db.execute("SELECT name FROM dealers WHERE id = ?", (customer["dealer_id"],)).fetchone()["name"]
    first = customer["name"].split()[0]
    stamp = bookings._stamp(db)
    sent = []
    for item in card["items"]:
        level = item["urgency"]
        if level not in CHANNELS or item["status"] is not None:
            continue
        marks = ",".join("?" * len(_lower(level)))
        done = db.execute(f"SELECT 1 FROM alerts_sent WHERE vin = ? AND item_id = ? AND level IN ({marks})",
                          (vin, item["id"], *_lower(level))).fetchone()
        if done:
            continue
        subject, email, sms = _texts(item, level, first, dealer)
        for channel in CHANNELS[level]:
            bookings._record(db, customer, customer["dealer_id"], channel,
                             subject if channel == "email" else None,
                             email if channel == "email" else sms, level, "alert", stamp)
        db.execute("INSERT OR IGNORE INTO alerts_sent (vin, item_id, level, sent_at) VALUES (?,?,?,?)",
                   (vin, item["id"], level, stamp))
        sent.append({"itemId": item["id"], "level": level, "channels": list(CHANNELS[level])})
    return sent


def recent(db: sqlite3.Connection, vin: str, card: dict) -> list[dict]:
    """Alerts behind the items that still need action, for the banner on the health card."""
    open_items = {i["id"]: i for i in card["items"] if i["status"] is None and i["urgency"] in ("critical", "high")}
    out = []
    for r in db.execute("SELECT * FROM alerts_sent WHERE vin = ? AND level IN ('critical', 'high') "
                        "ORDER BY CASE level WHEN 'critical' THEN 0 ELSE 1 END, sent_at DESC", (vin,)):
        item = open_items.get(r["item_id"])
        if not item or item["urgency"] != r["level"] or any(a["itemId"] == item["id"] for a in out):
            continue
        out.append({"itemId": item["id"], "name": item["name"], "level": r["level"],
                    "tier": TIER_NAME[r["level"]], "dueText": item["dueText"],
                    "channels": list(CHANNELS[r["level"]]), "sentAt": r["sent_at"]})
    return out


def send_all(db: sqlite3.Connection) -> int:
    """Simulate Time: check every car that has an owner."""
    n = 0
    for v in db.execute("SELECT vin FROM vehicles WHERE customer_id IS NOT NULL").fetchall():
        n += len(send_due(db, v["vin"]))
    return n
