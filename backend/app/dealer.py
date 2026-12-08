"""Step 11: the dealer console's data (Tekion service director view).

Every function takes a store: 'apex', 'prime', or 'all' (All Regional Stores).
A store only sees rows with its own dealer_id.

Honesty score = of the "safe until" promises that have ended, how many customers came back.
    came back      = contract 'converted' (booked the item, before or after the reminder)
    didn't return  = contract 'expired'   (time ran out, not booked yet)
Active and cancelled promises haven't ended, so they don't count.
"""
import json
import sqlite3
from datetime import date, timedelta

from app import health_card
from app.deferrals import REASONS, nice_date

ROI_MONTHLY_ROS_DEFAULT = 1200      # typical mid-size dealer; an assumption the judges can change


def _where(store: str, column: str = "dealer_id") -> tuple[str, tuple]:
    return ("", ()) if store == "all" else (f" AND {column} = ?", (store,))


def _store_view(db, store):
    if store == "all":
        return {"id": "all", "name": "All Regional Stores"}
    d = db.execute("SELECT id, name, address FROM dealers WHERE id = ?", (store,)).fetchone()
    return dict(d)


def stores(db: sqlite3.Connection) -> list[dict]:
    rows = [{"id": r["id"], "name": r["name"]} for r in db.execute("SELECT id, name FROM dealers ORDER BY name")]
    return rows + [{"id": "all", "name": "All Regional Stores"}]


def honesty(db: sqlite3.Connection, store: str) -> dict:
    w, args = _where(store)
    row = db.execute(
        f"""SELECT SUM(status = 'converted') AS came_back, SUM(status = 'expired') AS not_back,
                   SUM(status = 'active') AS active
            FROM deferral_contracts WHERE 1=1{w}""", args).fetchone()
    came, gone = row["came_back"] or 0, row["not_back"] or 0
    ended = came + gone
    score = round(100 * came / ended) if ended else None
    return {
        "score": score,
        "cameBack": came,
        "didNotReturn": gone,
        "ended": ended,
        "active": row["active"] or 0,
        "text": (f"{came} of {ended} customers we told \"safe to wait\" came back ({score}%)."
                 if ended else "No promises have ended yet."),
    }


def _money(db, store):
    w, args = _where(store)
    rows = db.execute(f"SELECT outcome, COUNT(*) AS n, SUM(value_usd) AS v FROM declines WHERE 1=1{w} GROUP BY outcome",
                      args).fetchall()
    by = {r["outcome"]: {"count": r["n"], "value": r["v"] or 0} for r in rows}
    return {k: by.get(k, {"count": 0, "value": 0}) for k in ("pending", "recovered", "lost")}


def summary(db: sqlite3.Connection, store: str) -> dict:
    on = health_card.today(db)
    w, args = _where(store)
    upcoming = db.execute(f"SELECT COUNT(*), COALESCE(SUM(total_usd), 0) FROM bookings "
                          f"WHERE status = 'confirmed'{w}", args).fetchone()
    since = (on - timedelta(days=30)).isoformat()
    done30 = db.execute(f"SELECT COUNT(*), COALESCE(SUM(total_usd), 0) FROM bookings WHERE status = 'completed' "
                        f"AND substr(COALESCE(slot_at, created_at), 1, 10) >= ?{w}", (since, *args)).fetchone()
    money = _money(db, store)
    h = honesty(db, store)
    return {
        "store": _store_view(db, store),
        "today": on.isoformat(),
        "upcomingBookings": {"count": upcoming[0], "value": upcoming[1]},
        "completedLast30Days": {"count": done30[0], "value": done30[1]},
        "recoveredRevenue": money["recovered"]["value"],
        "recoverableRevenue": money["pending"]["value"],
        "lostRevenue": money["lost"]["value"],
        "declines": {k: v["count"] for k, v in money.items()},
        "honesty": h,
        "activePromises": h["active"],
    }


def _car(row) -> str:
    return " ".join(str(x) for x in (row["year"], row["make"], row["model"]) if x)


def inbox(db: sqlite3.Connection, store: str, status: str = "all", limit: int = 50) -> list[dict]:
    w, args = _where(store, "b.dealer_id")
    s_sql, s_args = ("", ()) if status == "all" else (" AND b.status = ?", (status,))
    names = {r["id"]: r["name"] for r in db.execute("SELECT id, name FROM service_catalog")}
    rows = db.execute(
        f"""SELECT b.*, c.name AS customer, c.phone, v.year, v.make, v.model, d.name AS dealer_name
            FROM bookings b JOIN customers c ON c.id = b.customer_id JOIN vehicles v ON v.vin = b.vin
            JOIN dealers d ON d.id = b.dealer_id
            WHERE 1=1{w}{s_sql}
            ORDER BY b.status = 'confirmed' DESC,
                     CASE WHEN b.status = 'confirmed' THEN COALESCE(b.slot_at, b.created_at) END ASC,
                     COALESCE(b.slot_at, b.created_at) DESC
            LIMIT ?""", (*args, *s_args, limit)).fetchall()
    out = []
    for r in rows:
        lines = json.loads(r["lines"]) if r["lines"] else None
        items = ([f"{l['name']} ({l['optionLabel']})" for l in lines] if lines
                 else [names.get(i, i) for i in json.loads(r["item_ids"])])
        out.append({
            "id": r["id"], "customer": r["customer"], "phone": r["phone"], "vin": r["vin"], "car": _car(r),
            "items": items, "slot": r["slot"], "slotAt": r["slot_at"], "total": r["total_usd"],
            "status": r["status"], "source": r["source"],
            "badge": "Came back after reminder" if r["source"] == "reminder" else None,
            "pickup": bool(r["pickup"]),
            "serviceCenter": {"id": r["dealer_id"], "name": r["dealer_name"]},
            "createdAt": r["created_at"],
        })
    return out


def declines(db: sqlite3.Connection, store: str) -> dict:
    w, args = _where(store, "d.dealer_id")
    by_reason = {r["reason"]: r for r in db.execute(
        f"SELECT reason, COUNT(*) AS n, SUM(value_usd) AS v FROM declines d WHERE 1=1{w} GROUP BY reason", args)}
    total = sum(r["n"] for r in by_reason.values())
    reasons = [{"reason": k, "label": label, "count": by_reason[k]["n"] if k in by_reason else 0,
                "value": (by_reason[k]["v"] or 0) if k in by_reason else 0,
                "percent": round(100 * by_reason[k]["n"] / total) if k in by_reason and total else 0}
               for k, label in REASONS.items()]
    items = [{"itemId": r["item_id"], "name": r["name"], "count": r["n"], "value": r["v"] or 0,
              "recovered": r["rec"] or 0}
             for r in db.execute(
                 f"""SELECT d.item_id, sc.name, COUNT(*) AS n, SUM(d.value_usd) AS v,
                            SUM(d.outcome = 'recovered') AS rec
                     FROM declines d JOIN service_catalog sc ON sc.id = d.item_id
                     WHERE 1=1{w} GROUP BY d.item_id ORDER BY n DESC, v DESC""", args)]
    recent = [{"id": r["id"], "customer": r["customer"], "car": _car(r), "item": r["item_name"],
               "reason": r["reason"], "reasonLabel": REASONS[r["reason"]], "value": r["value_usd"],
               "outcome": r["outcome"], "createdAt": r["created_at"]}
              for r in db.execute(
                  f"""SELECT d.*, c.name AS customer, v.year, v.make, v.model, sc.name AS item_name
                      FROM declines d JOIN customers c ON c.id = d.customer_id JOIN vehicles v ON v.vin = d.vin
                      JOIN service_catalog sc ON sc.id = d.item_id
                      WHERE 1=1{w} ORDER BY d.created_at DESC, d.id DESC LIMIT 10""", args)]
    return {"store": _store_view(db, store), "total": total, "byReason": reasons, "byItem": items,
            "outcomes": _money(db, store), "recent": recent}


def promises(db: sqlite3.Connection, store: str) -> list[dict]:
    on = health_card.today(db)
    w, args = _where(store, "dc.dealer_id")
    rows = db.execute(
        f"""SELECT dc.*, d.reason, d.value_usd, c.name AS customer, v.year, v.make, v.model,
                   v.odometer_mi, sc.name AS item_name
            FROM deferral_contracts dc JOIN declines d ON d.id = dc.decline_id
            JOIN vehicles v ON v.vin = dc.vin JOIN customers c ON c.id = v.customer_id
            JOIN service_catalog sc ON sc.id = dc.item_id
            WHERE dc.status = 'active'{w} ORDER BY dc.safe_until_date""", args).fetchall()
    out = []
    for r in rows:
        until = date.fromisoformat(r["safe_until_date"])
        left = (until - on).days
        out.append({"contractId": r["id"], "customer": r["customer"], "vin": r["vin"], "car": _car(r),
                    "item": r["item_name"], "reason": r["reason"], "reasonLabel": REASONS[r["reason"]],
                    "value": r["value_usd"], "safeUntilDate": r["safe_until_date"],
                    "safeUntilMiles": r["safe_until_mi"], "daysLeft": left,
                    "text": f"Safe until {nice_date(until)} ({left} day{'s' if left != 1 else ''} left).",
                    "dueSoon": left <= 7})
    return out


def roi_defaults(db: sqlite3.Connection, store: str) -> dict:
    """Starting values for the ROI calculator sliders, from our own data where we have it."""
    w, args = _where(store)
    avg = db.execute(f"SELECT AVG(total_usd) FROM bookings WHERE status = 'completed'{w}", args).fetchone()[0]
    n_book = db.execute(f"SELECT COUNT(*) FROM bookings WHERE status != 'cancelled'{w}", args).fetchone()[0]
    n_decl = db.execute(f"SELECT COUNT(*) FROM declines WHERE 1=1{w}", args).fetchone()[0]
    decline_rate = round(100 * n_decl / (n_decl + n_book)) if (n_decl + n_book) else 30
    # Share of declined jobs that came back and were booked (open ones count as not won back yet).
    # Not the honesty score: that only counts customers told "safe to wait", so it would overstate this.
    won = db.execute(f"SELECT COUNT(*) FROM declines WHERE outcome = 'recovered'{w}", args).fetchone()[0]
    recovery = round(100 * won / n_decl) if n_decl else 30
    defaults = {"monthlyRepairOrders": ROI_MONTHLY_ROS_DEFAULT,
                "declineRatePercent": decline_rate,
                "averageRepairValue": round(avg or 200),
                "recoveryRatePercent": recovery}
    return {
        "store": _store_view(db, store),
        "defaults": defaults,
        "formula": "monthlyRepairOrders x 12 x declineRate x averageRepairValue x recoveryRate",
        "exampleAnnualAddedRevenue": round(defaults["monthlyRepairOrders"] * 12 * decline_rate / 100
                                           * defaults["averageRepairValue"] * recovery / 100),
        "sources": {"monthlyRepairOrders": "assumption (typical mid-size dealer)",
                    "declineRatePercent": "demo data", "averageRepairValue": "demo data",
                    "recoveryRatePercent": "declined jobs won back so far (demo data)"},
    }


# ---------- Call today: critical alerts the service advisor should phone about ----------

CALL_OUTCOMES = {
    "booked": "Booked by phone",
    "call_back": "Asked us to call back",
    "no_answer": "No answer",
    "declined": "Doesn't want it now",
}
_DONE = ("booked", "declined")     # these leave the list; the others stay so the advisor tries again


def call_list(db: sqlite3.Connection, store: str) -> list[dict]:
    """Owners with a critical (safety) alert whose item still isn't booked or put off: the advisor calls them today."""
    w, args = _where(store, "c.dealer_id")
    rows = db.execute(
        f"""SELECT a.*, c.name AS customer, c.phone, c.dealer_id, v.year, v.make, v.model
            FROM alerts_sent a JOIN vehicles v ON v.vin = a.vin JOIN customers c ON c.id = v.customer_id
            WHERE a.level = 'critical' AND (a.call_outcome IS NULL OR a.call_outcome NOT IN ('booked', 'declined')){w}
            ORDER BY a.sent_at""", args).fetchall()
    cards = {}
    out = []
    for r in rows:
        card = cards.get(r["vin"]) or cards.setdefault(r["vin"], health_card.build(db, r["vin"]))
        item = next((i for i in card["items"] if i["id"] == r["item_id"]), None)
        if item is None or item["status"] is not None or item["urgency"] != "critical":
            continue        # booked in the app, put off, or no longer critical: no call needed
        out.append({
            "alertId": r["id"], "customer": r["customer"], "phone": r["phone"], "vin": r["vin"], "car": _car(r),
            "item": item["name"], "dueText": item["dueText"], "safety": item["safety"],
            "alertSentAt": r["sent_at"], "calledAt": r["called_at"],
            "lastOutcome": r["call_outcome"], "lastOutcomeLabel": CALL_OUTCOMES.get(r["call_outcome"]),
        })
    return out


def record_call(db: sqlite3.Connection, alert_id: int, outcome: str) -> dict | None:
    row = db.execute("SELECT * FROM alerts_sent WHERE id = ? AND level = 'critical'", (alert_id,)).fetchone()
    if row is None:
        return None
    from app import bookings
    stamp = bookings._stamp(db)
    booking = None
    if outcome == "booked":
        # The advisor books it on the call: the first free time at the owner's service center, with free pickup.
        free = bookings.free_slots(db, row["vin"])
        slot = next((s["id"] for d in free["days"] for s in d["slots"]), None)
        if slot is None:
            raise bookings.BookingError(409, "No free times in the next two weeks.")
        booking = bookings.book(db, row["vin"], slot, [{"itemId": row["item_id"]}], pickup=True)
    db.execute("UPDATE alerts_sent SET called_at = ?, call_outcome = ? WHERE id = ?", (stamp, outcome, alert_id))
    return {"alertId": alert_id, "calledAt": stamp, "outcome": outcome, "outcomeLabel": CALL_OUTCOMES[outcome],
            "stillOnList": outcome not in _DONE, "booking": booking}
