"""Ask Copilot (the "Techy" chat): answers an owner's question from their own car's record only.

Grounding rules:
- Claude sees only a list of FACTS built from our database (health card, recalls,
  bookings, promises, prices at the owner's service center) and must cite them by id.
- Every number in the answer must appear in those facts; otherwise we don't show it
  and answer from simple rules instead. So the chat can't invent a price or a date.
- Without a Claude API key (or if Claude is unreachable) the same rules answer directly.
"""
import json
import logging
import re
import sqlite3
from datetime import date

from app import ai, bookings, deferrals, health_card, nhtsa
from app.deferrals import nice_date

log = logging.getLogger("uvicorn.error")

ALWAYS_OK_NUMBERS = {"0", "1", "2", "3"}       # "one or two", "3 options" style counting
MAX_QUESTION = 500


def _fact(fid, ftype, label, text):
    return {"id": fid, "type": ftype, "label": label, "text": text}


def build_facts(db: sqlite3.Connection, vin: str) -> tuple[list[dict], dict]:
    card = health_card.build(db, vin)
    car = db.execute("SELECT * FROM vehicles WHERE vin = ?", (vin,)).fetchone()
    dealer = card["serviceCenter"]["name"]
    facts = [_fact("car", "car", "Your car",
                   f"{car['year']} {car['make']} {car['model']} {car['trim'] or ''}, {card['odometer']:,} miles"
                   f"{' (estimated)' if card['odometerEstimated'] else ''}. Service center: {dealer}. "
                   f"Today is {nice_date(health_card.today(db))}. "
                   f"Service items on the card: {len(card['items'])}. {card['summary']['text']}.")]
    for i in card["items"]:
        parts = [f"{i['name']}: urgency {i['urgency']}.", i["finding"] or "", i["dueText"], i["advice"],
                 f"Data: {i['source']['label']}."]
        if i["locked"]:
            parts.append("Safety item: cannot be put off.")
        if i["status"]:
            s = i["status"]
            parts.append(f"Put off until {nice_date(date.fromisoformat(s['untilDate']))}."
                         if s["type"] == "deferred" else f"Booked for {s['slot']} ({s['bookingId']}).")
        if i["options"]:
            parts.append(f"Options at {dealer}: " + "; ".join(
                f"{o['label']} ${o['price']} (warranty {o['warranty']})" for o in i["options"]) + ".")
        if i["skipCost"]:
            parts.append("Cost if you wait: " + "; ".join(
                f"{m} month{'s' if m != '1' else ''}: ${c['min']}-${c['max']} ({c['risk']})"
                for m, c in sorted(i["skipCost"].items(), key=lambda kv: int(kv[0]))) + ".")
        parts.append(f"Why it matters: {i['why']}")
        facts.append(_fact(f"item:{i['id']}", "item", i["name"], " ".join(p for p in parts if p)))
    recalls = db.execute("SELECT * FROM recalls WHERE vin = ? ORDER BY id", (vin,)).fetchall()
    facts.append(_fact("recalls", "recall", "Open recalls",
                       f"Open safety recalls: {len(recalls)}. Recall repairs are free at any {car['make']} dealer."))
    for r in recalls:
        facts.append(_fact(f"recall:{r['campaign']}", "recall", f"Recall {r['campaign']}",
                           f"Recall {r['campaign']} ({r['component']}): {nhtsa.headline(r['summary'])} "
                           f"Fix: {r['remedy']}"))
    for c in deferrals.list_contracts(db, vin):
        if c["status"] == "active":
            facts.append(_fact(f"promise:{c['id']}", "promise", f"{c['itemName']} put off",
                               f"{c['itemName']} put off ({c['reasonLabel']}). {c['text']}"))
    for row in db.execute("SELECT * FROM bookings WHERE vin = ? AND status = 'confirmed' ORDER BY slot_at",
                          (vin,)).fetchall():
        b = bookings.booking_view(db, row)
        what = ", ".join(f"{l['name']}" + (f" ({l['optionLabel']})" if l["optionLabel"] else "") for l in b["items"])
        facts.append(_fact(f"booking:{b['id']}", "booking", f"Booking {b['id']}",
                           f"Booking {b['id']}: {what} on {b['slot']} at {b['serviceCenter']['name']}, "
                           f"total ${b['total']}."))
    return facts, card


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def unverified_numbers(answer: str, facts: list[dict]) -> set[str]:
    allowed = set().union(*(_numbers(f["text"]) for f in facts)) | ALWAYS_OK_NUMBERS
    return _numbers(answer) - allowed


# ---------- simple rules (no Claude, or Claude's answer failed the checks) ----------

KEYWORDS = [
    ("brakes", ("brake", "pad", "stopping")),
    ("oil", ("oil",)),
    ("tires", ("tire", "tyre", "rotation", "rotate")),
    ("battery", ("battery", "start")),
    ("cabin", ("cabin", "filter", "a/c", "air con", "smell")),
]


def rules_answer(question: str, facts: list[dict], card: dict) -> tuple[str, list[str], bool]:
    q = question.lower()
    items = {i["id"]: i for i in card["items"]}
    for item_id, words in KEYWORDS:
        if item_id in items and any(w in q for w in words):
            i = items[item_id]
            text = f"{i['name']}: {i['finding']} {i['dueText']} {i['advice']}"
            if i["priceRange"]:
                text += f" At {card['serviceCenter']['name']} it costs {i['priceRange']['text'].lower()}."
            return " ".join(text.split()), [f"item:{item_id}"], False
    if "recall" in q:
        recall_ids = [f["id"] for f in facts if f["id"].startswith("recall:")]
        heads = card["openRecalls"]["headlines"][:2]
        text = (f"Your car has {len(recall_ids)} open recall{'s' if len(recall_ids) != 1 else ''}, "
                f"and the repairs are free. " + " ".join(heads)) if recall_ids else "Your car has no open recalls."
        return text, ["recalls"] + recall_ids[:2], False
    if any(w in q for w in ("book", "appointment", "slot")):
        bookings = [f for f in facts if f["id"].startswith("booking:")]
        if bookings:
            return bookings[0]["text"], [bookings[0]["id"]], False
        return "You have no upcoming bookings. You can book from any item on your health card.", ["car"], False
    if any(w in q for w in ("wait", "later", "put off", "defer", "urgent", "first", "priority")):
        top = card["items"][0]
        text = f"Most urgent: {top['name']}. {top['dueText']} {top['advice']}"
        return " ".join(text.split()), [f"item:{top['id']}"], False
    return ("I'm Techy. I can answer questions about your car's service items, recalls, bookings and prices. "
            "Try \"Can I wait on my oil change?\" or \"Do I have any recalls?\""), [], True


SYSTEM = """You are Techy, the CarCare Copilot assistant and a friendly service advisor for one car owner.
Answer ONLY from the FACTS below about their car. Do not use outside knowledge for anything
specific to this car (prices, dates, mileage, condition). General explanations of what a part does are fine.
Rules:
- Every number you write (price, miles, date, mm) must appear in the FACTS exactly.
- Never suggest waiting on a safety item that the facts say cannot be put off.
- If the FACTS don't answer the question, say so briefly, suggest asking the service center,
  and set out_of_scope to true.
- Plain words, at most 80 words. No markdown.
- source_ids: the ids of the facts you used.

FACTS (id: text):
"""

SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "source_ids": {"type": "array", "items": {"type": "string"}},
        "out_of_scope": {"type": "boolean"},
    },
    "required": ["answer", "source_ids", "out_of_scope"],
    "additionalProperties": False,
}


def ask(db: sqlite3.Connection, vin: str, question: str) -> dict:
    question = question.strip()[:MAX_QUESTION]
    facts, card = build_facts(db, vin)
    by_id = {f["id"]: f for f in facts}
    mode, note = "rules", None
    answer, ids, out = None, [], False
    if ai.available():
        system = SYSTEM + "\n".join(f"{f['id']}: {f['text']}" for f in facts)
        try:
            data = json.loads(ai.ask_json(content=question, schema=SCHEMA, system=system, max_tokens=2000))
            bad = unverified_numbers(data["answer"], facts)
            if bad:
                note = "The AI answer had numbers we couldn't verify, so this answer comes from your car's record."
            else:
                answer, ids, out = data["answer"], data["source_ids"], data["out_of_scope"]
                mode = ai.provider() or "claude"
        except (ai.AiError, ValueError, KeyError) as e:
            log.warning("Techy AI (%s) failed: %s", ai.provider(), e)
            note = "The AI isn't reachable right now, so this answer comes straight from your car's record."
    if answer is None:
        answer, ids, out = rules_answer(question, facts, card)
    sources = [{"id": by_id[i]["id"], "type": by_id[i]["type"], "label": by_id[i]["label"]}
               for i in dict.fromkeys(ids) if i in by_id]
    return {"question": question, "answer": answer, "sources": sources, "outOfScope": out,
            "mode": mode, "note": note}
