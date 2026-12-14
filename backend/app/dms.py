"""The dealer's system of record (a DMS, such as Tekion).

Everything CarCare Copilot needs from the dealer's own system goes through this one module:
  * service history: which repair order (RO) a finding or a past service came from
  * the dealer's price list (menu pricing per service, OEM and aftermarket)
  * appointments: every booking, move and cancel is sent back to the dealer's scheduler

In this prototype the connector is SAMPLE data: records shaped like a DMS's, kept in our own
database. We have no access to Tekion's APIs. Going live means writing one connector with the
same functions (repair_order, price_list, send_appointment) that calls the DMS instead; the rest
of the app does not change.
"""
import hashlib
import json
import sqlite3

from app import ai, nhtsa, notify

CONNECTOR = {
    "id": "sample",
    "name": "Dealer system (DMS)",
    "mode": "sample",
    "modeText": "Sample data",
    "detail": "Service history, price list and appointments. Sample records shaped like a DMS's; "
              "ready for a Tekion connector.",
}

# Labor operation codes, the way a DMS names each job on a repair order (sample codes).
OP_CODES = {
    "brakes": "BRK-FPAD", "oil": "LOF-SYN", "tires": "TIR-ROT", "cabin": "FLT-CAB",
    "battery": "ELE-BAT12", "alignment": "ALN-4WH", "coolant": "COL-FLSH",
    "spark_plugs": "IGN-PLUG", "recall": "RCL-CAMP",
}


def repair_order(vin: str, dealer_id: str | None, on: str | None) -> str | None:
    """The repair order a finding came from. One visit (car, dealer, day) is one RO, so items
    checked on the same visit share a number, as they would in a real DMS."""
    if not dealer_id or not on:
        return None
    n = int(hashlib.sha1(f"{vin}|{dealer_id}|{on}".encode()).hexdigest(), 16) % 90000 + 10000
    return f"RO-{n}"


def price_list(db: sqlite3.Connection, dealer_id: str, item_id: str) -> list[sqlite3.Row]:
    """The dealer's menu prices for one service, best quality first."""
    return db.execute("SELECT * FROM part_options WHERE dealer_id = ? AND item_id = ? ORDER BY sort_order",
                      (dealer_id, item_id)).fetchall()


def appointment(db: sqlite3.Connection, booking: sqlite3.Row) -> dict:
    """A booking as the appointment record the dealer's scheduler would receive."""
    customer = db.execute("SELECT name FROM customers WHERE id = ?", (booking["customer_id"],)).fetchone()
    lines = json.loads(booking["lines"]) if booking["lines"] else [
        {"itemId": i} for i in json.loads(booking["item_ids"])]
    return {
        "appointmentId": booking["id"],
        "dealerId": booking["dealer_id"],
        "vin": booking["vin"],
        "customer": customer["name"] if customer else None,
        "start": booking["slot_at"],
        "jobs": [{"opCode": OP_CODES.get(l["itemId"], "GEN-SVC"), "itemId": l["itemId"],
                  **({"option": l["optionLabel"]} if l.get("optionLabel") else {}),
                  **({"price": l["price"]} if "price" in l else {})} for l in lines],
        "estimateTotal": booking["total_usd"],
        "transport": "pickup" if booking["pickup"] else "customer drop-off",
        "source": "CarCare Copilot" + (" (reminder)" if booking["source"] == "reminder" else ""),
    }


def send_appointment(db: sqlite3.Connection, booking_id: str, action: str, stamp: str) -> dict:
    """Send a new, moved or cancelled booking to the dealer's scheduler.
    With sample data it is logged (status 'sample'), so the dealer console can show what would be sent."""
    booking = db.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
    record = appointment(db, booking)
    db.execute("INSERT INTO dms_sync (dealer_id, booking_id, action, payload, status, created_at) "
               "VALUES (?,?,?,?, 'sample', ?)", (booking["dealer_id"], booking_id, action, json.dumps(record), stamp))
    return record


def backfill(db: sqlite3.Connection) -> None:
    """Demo data: upcoming bookings were sent to the scheduler when they were made."""
    for b in db.execute("SELECT id, created_at FROM bookings WHERE status = 'confirmed' ORDER BY created_at, id").fetchall():
        send_appointment(db, b["id"], "create", b["created_at"])


ACTION_TEXT = {"create": "New appointment", "move": "Appointment moved", "cancel": "Appointment cancelled"}


def sources(db: sqlite3.Connection, store: str) -> dict:
    """Where every number in the app comes from, and what was last sent to the dealer's scheduler."""
    nhtsa_ok = nhtsa._last_failure is None
    email = notify.email_ready()
    provider = ai.provider()
    w, args = ("", ()) if store == "all" else (" AND s.dealer_id = ?", (store,))
    rows = db.execute(
        f"""SELECT s.*, d.name AS dealer_name FROM dms_sync s JOIN dealers d ON d.id = s.dealer_id
            WHERE 1 = 1{w} ORDER BY s.id DESC LIMIT 5""", args).fetchall()
    total = db.execute(f"SELECT COUNT(*) FROM dms_sync s WHERE 1 = 1{w}", args).fetchone()[0]
    return {
        "sources": [
            {**CONNECTOR, "id": "dms"},
            {"id": "nhtsa", "name": "Safety recalls (NHTSA)", "mode": "live" if nhtsa_ok else "cached",
             "modeText": "Live" if nhtsa_ok else "Saved copy",
             "detail": "Public US government data: car specs and open recalls by VIN."},
            {"id": "email", "name": "Email", "mode": "live" if email else "outbox",
             "modeText": "Live" if email else "In-app Outbox",
             "detail": "Booking confirmations, alerts and reminders." if email
                       else "Messages are saved to the in-app Outbox; real email is off on this server."},
            {"id": "ai", "name": "AI assistant", "mode": "live" if provider else "rules",
             "modeText": {"claude": "Live · Claude", "gemini": "Live · Gemini"}.get(provider, "Rules only"),
             "detail": "Techy answers only from this car's record, and photo reading for warning lights."},
        ],
        "sent": {
            "count": total,
            "latest": [{"id": r["id"], "action": r["action"], "actionText": ACTION_TEXT.get(r["action"], r["action"]),
                        "bookingId": r["booking_id"], "dealer": r["dealer_name"], "status": r["status"],
                        "at": r["created_at"], "record": json.loads(r["payload"])} for r in rows],
        },
    }
