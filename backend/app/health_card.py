"""Builds the private health card for one car (steps 6 and 7).

Shape matches the customer app's mock data (owner, odometer, items with urgency,
safety, finding, why, costNow, skipCost, options) plus the new honesty fields.
"""
import json
import sqlite3
from datetime import date

from app import dms, health, nhtsa
from app.privacy import mask_email, mask_phone

COST_NOTE = ("Prices come from the service center's price list in the dealer system (DMS). "
             "This prototype uses sample DMS data.")


def today(db: sqlite3.Connection) -> date:
    return date.fromisoformat(db.execute("SELECT today FROM app_clock").fetchone()["today"])


def _costs(db, item_id):
    rows = db.execute("SELECT * FROM skip_costs WHERE item_id = ? ORDER BY months", (item_id,)).fetchall()
    by_month = {r["months"]: r for r in rows}
    skip = {str(m): {"min": r["cost_min"], "max": r["cost_max"], "risk": r["risk"]}
            for m, r in by_month.items() if m > 0}
    now = by_month[0]["cost_min"] if 0 in by_month else None
    return now, skip


def dealer_of(db, vin) -> str:
    """The car owner's chosen service center; its price list is the one we show."""
    return db.execute("SELECT c.dealer_id FROM vehicles v JOIN customers c ON c.id = v.customer_id "
                      "WHERE v.vin = ?", (vin,)).fetchone()["dealer_id"]


def _options(db, dealer_id, item_id):
    """All options at this dealer, best quality first, labelled so customers can compare."""
    rows = dms.price_list(db, dealer_id, item_id)
    if not rows:
        return []
    cheapest = min(r["price"] for r in rows)
    options = []
    for n, r in enumerate(rows):
        tags = []
        if n == 0 and len(rows) > 1:
            tags.append("Best quality")
        if r["price"] == cheapest and len(rows) > 1:
            tags.append("Lowest price")
        options.append({"id": r["option_key"], "label": r["label"], "partsType": r["parts_type"],
                        "price": r["price"], "warranty": r["warranty"], "note": r["note"],
                        "bestQuality": "Best quality" in tags,
                        "lowestPrice": "Lowest price" in tags, "tags": tags})
    return options


def _price_range(options):
    if not options:
        return None
    lo, hi = min(o["price"] for o in options), max(o["price"] for o in options)
    return {"from": lo, "to": hi, "text": f"${lo}" if lo == hi else f"From ${lo} to ${hi}"}


def _status(db, vin, item_id):
    contract = db.execute(
        "SELECT * FROM deferral_contracts WHERE vin = ? AND item_id = ? AND status = 'active' ORDER BY id DESC",
        (vin, item_id)).fetchone()
    if contract:
        return {"type": "deferred", "untilDate": contract["safe_until_date"],
                "untilMiles": contract["safe_until_mi"], "contractId": contract["id"]}
    for b in db.execute("SELECT * FROM bookings WHERE vin = ? AND status = 'confirmed' ORDER BY created_at DESC", (vin,)):
        if item_id in json.loads(b["item_ids"]):
            return {"type": "booked", "slot": b["slot"], "bookingId": b["id"]}
    return None


def source_view(db, row) -> dict:
    """Where this item's finding comes from, so the customer knows what is measured and what is a guess."""
    kind = row["data_source"] or ("estimate" if (row["finding"] or "").startswith("Estimated") else "record")
    dealer = None
    if row["checked_by"]:
        d = db.execute("SELECT name FROM dealers WHERE id = ?", (row["checked_by"],)).fetchone()
        dealer = d["name"] if d else None
    when = date.fromisoformat(row["checked_on"]) if row["checked_on"] else None
    when_text = f"{when:%b} {when.day}, {when.year}" if when else None
    at = " ".join(x for x in (f"at {dealer}" if dealer else None, f"on {when_text}" if when_text else None) if x)
    if kind == "measured":
        label = f"Measured {at}".strip() if at else "Measured at your last visit"
    elif kind == "record":
        label = f"From your service record {at}".strip() if at else "From your service record"
    else:
        label = "Estimate from your mileage. We'll check it at your next visit."
    ro = dms.repair_order(row["vin"], row["checked_by"], row["checked_on"]) if kind != "estimate" else None
    return {"type": kind, "label": label, "dealer": dealer, "date": row["checked_on"],
            "repairOrder": ro, "system": dms.CONNECTOR["name"] + " · " + dms.CONNECTOR["modeText"] if ro else None}


def item_view(db, car, row, on: date) -> dict:
    """One service item, with urgency and the safety lock applied."""
    d = health.due(row, car["odometer_mi"], car["miles_per_day"], on)
    level = health.urgency(d.days_left, row["is_safety"])
    locked = health.is_locked(d.days_left, row["is_safety"])
    status = _status(db, car["vin"], row["item_id"])
    cost_now, skip = _costs(db, row["item_id"])
    opts = _options(db, dealer_of(db, car["vin"]), row["item_id"])
    if opts:
        cost_now = opts[0]["price"]       # today's price at the chosen dealer
        # Waiting never costs less than fixing today at this dealer.
        skip = {m: {**c, "min": max(c["min"], cost_now), "max": max(c["max"], cost_now)} for m, c in skip.items()}
    return {
        "id": row["item_id"],
        "name": row["name"],
        "icon": row["icon"],
        "urgency": level,
        "safety": bool(row["is_safety"]),
        "locked": locked,
        "lockReason": "Safety item due within 30 days: we never suggest waiting on it." if locked else None,
        "canDefer": not locked and status is None,
        "finding": row["finding"],
        "source": source_view(db, row),
        "why": row["why"],
        "milesLeft": d.miles_left,
        "daysLeft": d.days_left,
        "dueText": health.due_text(d),
        "advice": health.advice(level, locked, d.days_left),
        "status": status,
        "minutes": health.JOB_MINUTES.get(row["item_id"], 60),   # how long the job takes at the shop
        "costNow": cost_now,
        "skipCost": skip,
        "options": opts,
        "priceRange": _price_range(opts),
    }


def build(db: sqlite3.Connection, vin: str) -> dict:
    on = today(db)
    car = db.execute("SELECT * FROM vehicles WHERE vin = ?", (vin,)).fetchone()
    owner = db.execute(
        "SELECT c.*, d.name AS dealer_name FROM customers c JOIN dealers d ON d.id = c.dealer_id WHERE c.id = ?",
        (car["customer_id"],)).fetchone()
    rows = db.execute(
        """SELECT vi.*, sc.* FROM vehicle_items vi JOIN service_catalog sc ON sc.id = vi.item_id
           WHERE vi.vin = ? ORDER BY sc.sort_order""", (vin,)).fetchall()
    items = [item_view(db, car, r, on) for r in rows]
    items.sort(key=lambda i: (health.URGENCY_ORDER[i["urgency"]], i["daysLeft"] if i["daysLeft"] is not None else 10**6))

    counts = {lvl: sum(1 for i in items if i["urgency"] == lvl) for lvl in health.URGENCY_ORDER}
    labels = {"critical": "critical", "high": "high", "medium": "medium", "low": "can wait"}
    summary_text = " · ".join(f"{n} {labels[lvl]}" for lvl, n in counts.items() if n)

    recalls = db.execute("SELECT * FROM recalls WHERE vin = ? ORDER BY id", (vin,)).fetchall()
    return {
        "vin": vin,
        "today": on.isoformat(),
        "owner": {"name": owner["name"], "email": mask_email(owner["email"]), "phone": mask_phone(owner["phone"])},
        "serviceCenter": {"id": owner["dealer_id"], "name": owner["dealer_name"]},
        "odometer": car["odometer_mi"],
        "odometerEstimated": bool(car["odometer_estimated"]),
        "lastService": car["last_service_date"],
        "summary": {**counts, "text": summary_text},
        "openRecalls": {
            "count": len(recalls),
            "text": f"{len(recalls)} free recall repair{'s' if len(recalls) != 1 else ''} available" if recalls else None,
            "headlines": [nhtsa.headline(r["summary"]) for r in recalls],
            # full details for the recall screen; book them with itemId "recall" (free, about 1 hour)
            "items": [{"campaign": r["campaign"], "component": r["component"],
                       "headline": nhtsa.headline(r["summary"]), "summary": r["summary"], "remedy": r["remedy"]}
                      for r in recalls],
            "itemId": "recall",
            "minutes": 60,
            "price": 0,
            "status": _status(db, vin, "recall") if recalls else None,
        },
        "items": items,
        "costNote": COST_NOTE,
    }


def budget_options(db: sqlite3.Connection, vin: str, item_id: str, budget: int | None) -> dict | None:
    """Budget-smart options for one item: what fits, what doesn't, and an honest pick."""
    on = today(db)
    car = db.execute("SELECT * FROM vehicles WHERE vin = ?", (vin,)).fetchone()
    row = db.execute(
        """SELECT vi.*, sc.* FROM vehicle_items vi JOIN service_catalog sc ON sc.id = vi.item_id
           WHERE vi.vin = ? AND vi.item_id = ?""", (vin, item_id)).fetchone()
    if row is None:
        return None
    item = item_view(db, car, row, on)
    options = item["options"]
    for o in options:
        o["withinBudget"] = budget is None or o["price"] <= budget
        o["overBudgetBy"] = 0 if o["withinBudget"] else o["price"] - budget

    fits = [o for o in options if o["withinBudget"]]
    price_range = _price_range(options)
    if budget is None:
        # No budget yet: show everything with labels and let the customer choose.
        for o in options:
            o["recommended"] = False
        return {"itemId": item_id, "name": item["name"], "budget": None, "locked": item["locked"],
                "canDefer": item["canDefer"], "priceRange": price_range, "options": options,
                "recommendation": f"Prices start at ${price_range['from']}. Pick what suits you, "
                                  "or tell us your budget and we'll suggest the best fit."}
    if fits:
        # Best option that fits: the most complete one within the budget.
        pick = max(fits, key=lambda o: o["price"])
        note = f"{pick['label']} fits your ${budget} budget."
        if pick is not options[0]:
            note += f" {options[0]['label']} would cost ${options[0]['price'] - pick['price']} more."
    else:
        pick = min(options, key=lambda o: o["price"])
        note = (f"Nothing fits ${budget}. The cheapest safe option is {pick['label']} at ${pick['price']}, "
                f"${pick['price'] - budget} over your budget.")
        if item["locked"]:
            note += " Because this is a safety item, we don't suggest waiting to save money."
        elif item["canDefer"]:
            note += " If that's too much right now, you can safely defer it and we'll remind you."
    for o in options:
        o["recommended"] = o is pick
    return {"itemId": item_id, "name": item["name"], "budget": budget, "locked": item["locked"],
            "canDefer": item["canDefer"], "priceRange": price_range, "options": options, "recommendation": note}
