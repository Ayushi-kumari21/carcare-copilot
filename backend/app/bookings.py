"""Step 9: one-tap booking, free time slots, and the on-screen outbox.

Rules:
- Slots: the next 7 open days at the owner's chosen service center (closed on Sundays),
  starting tomorrow on the app's calendar. One car per slot; taken slots are hidden.
- Prices always come from the dealer's price list, never from the app.
- Booking an item the customer had put off turns their promise into "converted" and the
  decline into "recovered" (this feeds the honesty score and recovered revenue).
- Cancelling a booking undoes that, so the numbers stay honest.
"""
import hashlib
import json
import sqlite3
from datetime import date, datetime, timedelta

from app import dms, health, health_card, notify
from app.seed import SLOT_TIMES, _slot_label, slot_at

OPEN_DAYS = 7
BOOK_AHEAD_DAYS = 30


class BookingError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def _stamp(db) -> str:
    return datetime.combine(health_card.today(db), datetime.now().time()).isoformat(timespec="seconds")


def _customer(db, vin):
    return db.execute("SELECT c.* FROM vehicles v JOIN customers c ON c.id = v.customer_id WHERE v.vin = ?",
                      (vin,)).fetchone()


BUSY_PER_DAY = 2   # times already taken each day by walk-ins and phone bookings (demo only); 3 on Saturdays


def _h(dealer_id: str, sid: str) -> int:
    return int(hashlib.sha1(f"{dealer_id}|{sid}".encode()).hexdigest(), 16)


def _busy(dealer_id: str, sid: str) -> bool:
    """A real service center is never empty: a few times each day are taken by customers
    outside the app. Which ones is fixed per dealer and day, so every screen agrees."""
    try:
        d = date.fromisoformat(sid[:10])
    except ValueError:
        return False
    day = [slot_at(d, t) for t in SLOT_TIMES]
    if sid not in day:
        return False
    n = BUSY_PER_DAY + (1 if d.weekday() == 5 else 0)
    return sid in sorted(day, key=lambda x: _h(dealer_id, x))[:n]


def _taken(db, dealer_id) -> set[str]:
    return {r["slot_at"] for r in db.execute(
        "SELECT slot_at FROM bookings WHERE dealer_id = ? AND status = 'confirmed' AND slot_at IS NOT NULL",
        (dealer_id,))}


def _unavailable(db, dealer_id, sid, taken) -> bool:
    return sid in taken or _busy(dealer_id, sid)


def _slots_on(d: date) -> list[tuple[str, str]]:
    """[(slot_at, label)] for one day; none on Sundays."""
    if d.weekday() == 6:
        return []
    return [(slot_at(d, t), _slot_label(d, t)) for t in SLOT_TIMES]


def free_slots(db: sqlite3.Connection, vin: str) -> dict:
    on = health_card.today(db)
    customer = _customer(db, vin)
    dealer = db.execute("SELECT * FROM dealers WHERE id = ?", (customer["dealer_id"],)).fetchone()
    taken = _taken(db, dealer["id"])
    days, d = [], on
    while len(days) < OPEN_DAYS:
        d += timedelta(days=1)
        slots = _slots_on(d)
        if not slots:
            continue
        days.append({
            "date": d.isoformat(),
            "label": f"{d:%a, %b} {d.day}",
            # free times (bookable) and booked ones (show greyed out)
            "slots": [{"id": sid, "label": label} for sid, label in slots
                      if not _unavailable(db, dealer["id"], sid, taken)],
            "booked": [{"id": sid, "label": label} for sid, label in slots
                       if _unavailable(db, dealer["id"], sid, taken)],
        })
    return {"serviceCenter": {"id": dealer["id"], "name": dealer["name"], "address": dealer["address"]},
            "days": days}


RECALL_ITEM = "recall"     # book all open safety recalls in one visit (always free)
RECALL_MINUTES = 60


def recall_line(db, vin) -> dict:
    n = db.execute("SELECT COUNT(*) FROM recalls WHERE vin = ?", (vin,)).fetchone()[0]
    if not n:
        raise BookingError(422, "This car has no open recalls.")
    booked = db.execute("SELECT id, slot FROM bookings WHERE vin = ? AND status = 'confirmed' AND item_ids LIKE ?",
                        (vin, f'%"{RECALL_ITEM}"%')).fetchone()
    if booked:
        raise BookingError(409, f"Recall repairs are already booked ({booked['slot']}).")
    return {"itemId": RECALL_ITEM, "name": "Safety recall repairs",
            "optionId": None, "optionLabel": f"{n} open recall{'s' if n != 1 else ''} · free", "price": 0}


def _line_view(db, dealer_id, item_id, option_id):
    """One booked item with its price at this dealer."""
    item = db.execute("SELECT * FROM service_catalog WHERE id = ?", (item_id,)).fetchone()
    options = db.execute("SELECT * FROM part_options WHERE dealer_id = ? AND item_id = ? ORDER BY sort_order",
                         (dealer_id, item_id)).fetchall()
    if not options:
        raise BookingError(422, f"{item['name']} can't be booked online yet. Please call the service center.")
    if option_id is None:
        chosen = options[0]                                   # default: best quality
    else:
        chosen = next((o for o in options if o["option_key"] == option_id), None)
        if chosen is None:
            raise BookingError(422, f"'{option_id}' is not an option for {item['name']}.")
    return {"itemId": item_id, "name": item["name"], "optionId": chosen["option_key"],
            "optionLabel": chosen["label"], "price": chosen["price"]}


PICKUP_LEAD = timedelta(minutes=30)   # the driver arrives this long before the slot


def pickup_time(slot_id: str) -> str:
    """'2026-12-08T09:00' -> '8:30 AM' (when the free pickup driver arrives)."""
    t = datetime.strptime(slot_id, "%Y-%m-%dT%H:%M") - PICKUP_LEAD
    return t.strftime("%I:%M %p").lstrip("0")


def booking_view(db, row) -> dict:
    dealer = db.execute("SELECT id, name, address FROM dealers WHERE id = ?", (row["dealer_id"],)).fetchone()
    if row["lines"]:
        lines = json.loads(row["lines"])
    else:   # older bookings (demo history) only know their items
        names = {r["id"]: r["name"] for r in db.execute("SELECT id, name FROM service_catalog")}
        lines = [{"itemId": i, "name": names.get(i, i), "optionId": None, "optionLabel": None, "price": None}
                 for i in json.loads(row["item_ids"])]
    return {
        "id": row["id"],
        "slot": row["slot"],
        "slotAt": row["slot_at"],
        "items": lines,
        "total": row["total_usd"],
        "status": row["status"],
        "source": row["source"],
        "afterDeferral": row["source"] == "reminder",   # came back for work they had put off
        "pickup": {"time": pickup_time(row["slot_at"]), "text": f"Free pickup from home at {pickup_time(row['slot_at'])}"}
                  if row["pickup"] and row["slot_at"] else None,
        "serviceCenter": dict(dealer),
        "createdAt": row["created_at"],
    }


def _next_id(db) -> str:
    n = db.execute("SELECT MAX(CAST(SUBSTR(id, 3) AS INTEGER)) FROM bookings WHERE id LIKE 'BK%'").fetchone()[0]
    return f"BK{(n or 1000) + 1}"


def _record(db, customer, dealer_id, channel, subject, body, urgency, kind, stamp):
    to = customer["email"] if channel == "email" else customer["phone"]
    if not to:
        return
    cur = db.execute(
        "INSERT INTO outbox (customer_id, dealer_id, channel, to_addr, subject, body, urgency, kind, status, created_at) "
        "VALUES (?,?,?,?,?,?,?,?, 'recorded', ?)",
        (customer["id"], dealer_id, channel, to, subject, body, urgency, kind, stamp))
    notify.deliver(db, cur.lastrowid)


def book(db: sqlite3.Connection, vin: str, slot_id: str, items: list[dict], pickup: bool = False,
         replaces: str | None = None) -> dict:
    """replaces = the id of a booking to move. The old one is cancelled in the same transaction, so if
    the new time fails the old booking stays as it was, and the customer gets one "Moved" message."""
    on = health_card.today(db)
    customer = _customer(db, vin)
    old = _cancel_row(db, vin, replaces) if replaces else None
    dealer = db.execute("SELECT * FROM dealers WHERE id = ?", (customer["dealer_id"],)).fetchone()
    car = db.execute("SELECT * FROM vehicles WHERE vin = ?", (vin,)).fetchone()

    # ---- the slot ----
    try:
        slot_dt = datetime.strptime(slot_id, "%Y-%m-%dT%H:%M")
    except ValueError:
        raise BookingError(422, "Slot should look like 2026-12-04T09:00.")
    valid = dict(_slots_on(slot_dt.date()))
    if slot_dt.date() <= on or slot_dt.date() > on + timedelta(days=BOOK_AHEAD_DAYS) or slot_id not in valid:
        raise BookingError(422, "That time isn't available. Pick one from the free slots.")
    if _unavailable(db, dealer["id"], slot_id, _taken(db, dealer["id"])):
        raise BookingError(409, "Sorry, someone just took that slot. Please pick another time.")

    # ---- the items ----
    ids = [i["itemId"] for i in items]
    if not ids:
        raise BookingError(422, "Pick at least one item to book.")
    if len(set(ids)) != len(ids):
        raise BookingError(422, "Each item can only be booked once.")
    rows = {r["item_id"]: r for r in db.execute(
        """SELECT vi.*, sc.* FROM vehicle_items vi JOIN service_catalog sc ON sc.id = vi.item_id
           WHERE vi.vin = ?""", (vin,))}
    lines, levels = [], []
    for i in items:
        if i["itemId"] == RECALL_ITEM:
            lines.append(recall_line(db, vin))
            levels.append("high")
            continue
        row = rows.get(i["itemId"])
        if row is None:
            raise BookingError(404, f"This car has no service item '{i['itemId']}'.")
        view = health_card.item_view(db, car, row, on)
        if view["status"] and view["status"]["type"] == "booked":
            raise BookingError(409, f"{view['name']} is already booked ({view['status']['slot']}).")
        levels.append(view["urgency"])
        lines.append(_line_view(db, dealer["id"], i["itemId"], i.get("optionId")))
    total = sum(l["price"] for l in lines)
    stamp = _stamp(db)
    bid = _next_id(db)

    # ---- promises kept: put-off items that are now booked ----
    pending = db.execute(
        f"""SELECT d.id AS decline_id, dc.id AS contract_id FROM declines d
            LEFT JOIN deferral_contracts dc ON dc.decline_id = d.id
            WHERE d.vin = ? AND d.outcome = 'pending' AND d.item_id IN ({",".join("?" * len(ids))})""",
        (vin, *ids)).fetchall()
    kept = [p for p in pending if p["contract_id"] is not None and db.execute(
        "SELECT status FROM deferral_contracts WHERE id = ?", (p["contract_id"],)).fetchone()["status"]
        in ("active", "expired")]
    source = "reminder" if kept else "app"

    label = valid[slot_id]
    db.execute(
        "INSERT INTO bookings (id, vin, customer_id, dealer_id, slot, slot_at, item_ids, option_key, lines, "
        "total_usd, status, source, pickup, created_at) VALUES (?,?,?,?,?,?,?,?,?,?, 'confirmed', ?, ?, ?)",
        (bid, vin, customer["id"], dealer["id"], label, slot_id, json.dumps(ids),
         lines[0]["optionId"] if len(lines) == 1 else None, json.dumps(lines), total, source, int(pickup), stamp))
    for p in pending:
        db.execute("UPDATE declines SET outcome = 'recovered', resolved_at = ?, booking_id = ? WHERE id = ?",
                   (stamp, bid, p["decline_id"]))
    for p in kept:
        db.execute("UPDATE deferral_contracts SET status = 'converted' WHERE id = ?", (p["contract_id"],))

    # ---- confirmation (email + SMS) ----
    urgency = min(levels, key=lambda l: health.URGENCY_ORDER[l])
    what = ", ".join(f"{l['name']} ({l['optionLabel']})" for l in lines)
    first = customer["name"].split()[0]
    moved = f" (moved from {old['slot']})" if old else ""
    _record(db, customer, dealer["id"], "email",
            f"{'Moved' if old else 'Booked'}: {label} at {dealer['name']}",
            f"Hi {first}, you're booked at {dealer['name']}, {dealer['address']}, on {label}{moved}. "
            f"Work: {what}. Total ${total}. Booking {bid}."
            + (f" Free pickup: our driver collects your car from home at {pickup_time(slot_id)} and brings it back "
               "when it's done." if pickup else ""), urgency, "booking", stamp)
    _record(db, customer, dealer["id"], "sms", None,
            f"CarCare: {'moved to' if old else 'booked'} {label} at {dealer['name']}. Total ${total}. Ref {bid}."
            + (f" Free pickup at {pickup_time(slot_id)}." if pickup else ""), urgency, "booking", stamp)

    dms.send_appointment(db, bid, "move" if old else "create", stamp)
    view = booking_view(db, db.execute("SELECT * FROM bookings WHERE id = ?", (bid,)).fetchone())
    view["promisesKept"] = len(kept)
    return view


def list_bookings(db: sqlite3.Connection, vin: str) -> list[dict]:
    rows = db.execute(
        "SELECT * FROM bookings WHERE vin = ? ORDER BY status = 'confirmed' DESC, COALESCE(slot_at, created_at) DESC",
        (vin,)).fetchall()
    return [booking_view(db, r) for r in rows]


def cancel(db: sqlite3.Connection, vin: str, booking_id: str) -> dict:
    row = _cancel_row(db, vin, booking_id)
    customer = _customer(db, vin)
    _record(db, customer, row["dealer_id"], "email", f"Cancelled: {row['slot']}",
            f"Your booking {booking_id} on {row['slot']} is cancelled.", None, "booking", _stamp(db))
    dms.send_appointment(db, booking_id, "cancel", _stamp(db))
    return booking_view(db, db.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone())


def _cancel_row(db, vin, booking_id):
    """Mark a confirmed booking cancelled and undo its "came back". Sends nothing."""
    row = db.execute("SELECT * FROM bookings WHERE id = ? AND vin = ?", (booking_id, vin)).fetchone()
    if row is None:
        raise BookingError(404, "No such booking for this car.")
    if row["status"] != "confirmed":
        raise BookingError(409, f"This booking is already {row['status']}.")
    on = health_card.today(db)
    db.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,))
    # Undo "came back": the decline is open again, and its promise goes back to where it was.
    for d in db.execute("SELECT id FROM declines WHERE booking_id = ?", (booking_id,)).fetchall():
        db.execute("UPDATE declines SET outcome = 'pending', resolved_at = NULL, booking_id = NULL WHERE id = ?",
                   (d["id"],))
        c = db.execute("SELECT * FROM deferral_contracts WHERE decline_id = ? AND status = 'converted'",
                       (d["id"],)).fetchone()
        if c:
            back = "active" if date.fromisoformat(c["safe_until_date"]) >= on else "expired"
            db.execute("UPDATE deferral_contracts SET status = ? WHERE id = ?", (back, c["id"]))
    return row


def outbox(db: sqlite3.Connection, vin: str) -> list[dict]:
    customer = _customer(db, vin)
    return [{"id": r["id"], "channel": r["channel"], "to": r["to_addr"], "subject": r["subject"],
             "body": r["body"], "urgency": r["urgency"], "kind": r["kind"], "status": r["status"],
             "createdAt": r["created_at"]}
            for r in db.execute("SELECT * FROM outbox WHERE customer_id = ? ORDER BY id DESC", (customer["id"],))]
