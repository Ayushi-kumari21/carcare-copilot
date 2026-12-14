"""Health card, urgency rules, safety lock, cost of skipping and budget options."""
from datetime import date

import pytest

from app import health
from app.db import connect
from app.seed import SARAH_VIN


def token(client, vin=SARAH_VIN):
    return client.post("/api/auth/verify-otp", json={"vin": vin, "code": "1234"}).json()["token"]


def get_card(client):
    return client.get(f"/api/vehicle/{SARAH_VIN}/health",
                      headers={"Authorization": f"Bearer {token(client)}"}).json()


def by_id(card):
    return {i["id"]: i for i in card["items"]}


# ---------- Sarah's card ----------

def test_sarahs_urgencies(client):
    items = by_id(get_card(client))
    assert items["brakes"]["urgency"] == "critical"
    assert items["oil"]["urgency"] == "high"
    assert items["tires"]["urgency"] == "medium"
    assert items["cabin"]["urgency"] == "low"
    assert items["battery"]["urgency"] == "low"


def test_brakes_are_locked_and_cannot_be_deferred(client):
    items = by_id(get_card(client))
    assert items["brakes"]["locked"] is True
    assert items["brakes"]["canDefer"] is False
    assert items["brakes"]["milesLeft"] == 100
    assert "won't suggest waiting" in items["brakes"]["advice"]
    for other in ("oil", "tires", "cabin", "battery"):
        assert items[other]["locked"] is False
        assert items[other]["canDefer"] is True


def test_due_and_advice_text(client):
    items = by_id(get_card(client))
    assert items["oil"]["dueText"] == "Overdue by 1,200 miles."
    assert items["brakes"]["dueText"].startswith("About 100 miles left")
    assert items["cabin"]["advice"] == "Safe to wait about 3 months. We'll remind you."
    assert items["battery"]["advice"].startswith("In good shape. Next check in about 8 months")


def test_items_sorted_most_urgent_first(client):
    ids = [i["id"] for i in get_card(client)["items"]]
    assert ids[:3] == ["brakes", "oil", "tires"]


def test_card_top_section(client):
    card = get_card(client)
    assert card["today"] == "2026-12-02"
    assert card["owner"] == {"name": "Sarah Miller", "email": "s***@example.com", "phone": "***-***-4821"}
    assert card["serviceCenter"]["name"] == "Apex Honda"
    assert card["odometer"] == 48230
    assert card["summary"]["text"] == "1 critical · 1 high · 1 medium · 2 can wait"
    assert card["openRecalls"]["count"] == 5
    assert "sample DMS data" in card["costNote"]


def test_costs_match_customer_app(client):
    brakes = by_id(get_card(client))["brakes"]
    assert brakes["costNow"] == 289
    assert brakes["skipCost"]["6"] == {"min": 750, "max": 1100,
                                       "risk": "Rotors + calipers; real risk of brake failure."}
    assert [o["id"] for o in brakes["options"]] == ["oem", "after", "value"]


# ---------- the card needs the owner ----------

def test_health_needs_token(client):
    assert client.get(f"/api/vehicle/{SARAH_VIN}/health").status_code == 401


def test_health_refuses_other_cars_token(client):
    with connect() as db:
        other = db.execute("SELECT vin FROM vehicles WHERE vin != ? AND customer_id IS NOT NULL LIMIT 1",
                           (SARAH_VIN,)).fetchone()["vin"]
    res = client.get(f"/api/vehicle/{other}/health", headers={"Authorization": f"Bearer {token(client)}"})
    assert res.status_code == 403


# ---------- time passing changes urgency (what Simulate Time relies on) ----------

def test_jumping_ahead_changes_urgency(client):
    with connect() as db:
        db.execute("UPDATE app_clock SET today = '2027-01-16'")                 # +45 days
        db.execute("UPDATE vehicles SET odometer_mi = odometer_mi + 1000 WHERE vin = ?", (SARAH_VIN,))
    items = by_id(get_card(client))
    assert items["brakes"]["urgency"] == "critical"
    assert items["brakes"]["dueText"] == "Overdue by 900 miles."
    assert items["tires"]["urgency"] == "high"                                # now overdue, capped at high
    assert items["oil"]["urgency"] == "high"                                  # never above high


# ---------- deferred / booked status ----------

def test_deferred_item_shows_status_and_cannot_be_deferred_again(client):
    with connect() as db:
        cust = db.execute("SELECT customer_id FROM vehicles WHERE vin = ?", (SARAH_VIN,)).fetchone()[0]
        cur = db.execute("INSERT INTO declines (vin, customer_id, dealer_id, item_id, reason, value_usd, created_at) "
                         "VALUES (?, ?, 'apex', 'tires', 'time', 39, '2026-12-02T10:00:00')", (SARAH_VIN, cust))
        db.execute("INSERT INTO deferral_contracts (decline_id, vin, dealer_id, item_id, safe_until_date, safe_until_mi, created_at) "
                   "VALUES (?, ?, 'apex', 'tires', '2027-01-02', 49100, '2026-12-02T10:00:00')", (cur.lastrowid, SARAH_VIN))
    tires = by_id(get_card(client))["tires"]
    assert tires["status"]["type"] == "deferred"
    assert tires["status"]["untilDate"] == "2027-01-02"
    assert tires["canDefer"] is False
    assert tires["locked"] is False


def test_booked_item_shows_status(client):
    with connect() as db:
        db.execute("INSERT INTO bookings (id, vin, dealer_id, slot, item_ids, total_usd, created_at) "
                   "VALUES ('BK9001', ?, 'apex', 'Sat, Dec 5 · 10:00 AM', '[\"oil\"]', 89, '2026-12-02T10:00:00')",
                   (SARAH_VIN,))
    oil = by_id(get_card(client))["oil"]
    assert oil["status"] == {"type": "booked", "slot": "Sat, Dec 5 · 10:00 AM", "bookingId": "BK9001"}
    assert oil["canDefer"] is False


# ---------- budget-smart options ----------

def options(client, item, budget=None):
    url = f"/api/vehicle/{SARAH_VIN}/items/{item}/options"
    if budget is not None:
        url += f"?budget={budget}"
    return client.get(url, headers={"Authorization": f"Bearer {token(client)}"})


def test_budget_picks_best_option_that_fits(client):
    body = options(client, "brakes", 250).json()
    picked = [o for o in body["options"] if o["recommended"]]
    assert picked[0]["id"] == "after"                 # $219 fits $250; OEM $289 doesn't
    oem = next(o for o in body["options"] if o["id"] == "oem")
    assert oem["withinBudget"] is False and oem["overBudgetBy"] == 39
    assert "would cost $70 more" in body["recommendation"]


def test_budget_too_low_for_safety_item_is_honest(client):
    body = options(client, "brakes", 100).json()
    picked = next(o for o in body["options"] if o["recommended"])
    assert picked["id"] == "value"
    assert "$69 over your budget" in body["recommendation"]
    assert "don't suggest waiting" in body["recommendation"]


def test_budget_too_low_for_deferrable_item_offers_defer(client):
    body = options(client, "tires", 20).json()
    assert "safely defer" in body["recommendation"]


def test_options_without_budget_show_everything_with_labels(client):
    body = options(client, "brakes").json()
    assert body["budget"] is None
    assert body["priceRange"] == {"from": 169, "to": 289, "text": "From $169 to $289"}
    assert not any(o["recommended"] for o in body["options"])
    assert body["recommendation"].startswith("Prices start at $169.")
    tags = {o["id"]: o["tags"] for o in body["options"]}
    assert tags == {"oem": ["Best quality"], "after": [], "value": ["Lowest price"]}


def test_health_items_show_price_range(client):
    brakes = by_id(get_card(client))["brakes"]
    assert brakes["priceRange"]["text"] == "From $169 to $289"
    assert brakes["options"][0]["bestQuality"] is True
    assert brakes["options"][-1]["lowestPrice"] is True


def test_options_unknown_item(client):
    assert options(client, "flux_capacitor").status_code == 404


def test_options_need_token(client):
    assert client.get(f"/api/vehicle/{SARAH_VIN}/items/brakes/options").status_code == 401


# ---------- the rules on their own ----------

@pytest.mark.parametrize("days, safety, expected", [
    (-30, True, "critical"), (5, True, "critical"), (7, True, "critical"), (20, True, "medium"),
    (-30, False, "high"), (1, False, "high"), (5, False, "high"), (20, False, "medium"),
    (45, False, "low"), (None, False, "low"),
])
def test_urgency_rules(days, safety, expected):
    assert health.urgency(days, safety) == expected


@pytest.mark.parametrize("days, safety, locked", [
    (5, True, True), (30, True, True), (31, True, False), (5, False, False), (None, True, False),
])
def test_lock_rule(days, safety, locked):
    assert health.is_locked(days, safety) is locked




# ---------- each dealer has its own prices ----------

def test_prices_follow_the_chosen_service_center(client):
    t = token(client)
    h = {"Authorization": f"Bearer {t}"}
    apex = by_id(client.get(f"/api/vehicle/{SARAH_VIN}/health", headers=h).json())["brakes"]
    assert [o["price"] for o in apex["options"]] == [289, 219, 169]
    assert apex["costNow"] == 289

    client.put(f"/api/vehicle/{SARAH_VIN}/service-center", json={"dealerId": "prime"}, headers=h)
    card = client.get(f"/api/vehicle/{SARAH_VIN}/health", headers=h).json()
    prime = by_id(card)["brakes"]
    assert card["serviceCenter"]["name"] == "Prime Honda"
    assert [o["price"] for o in prime["options"]] == [269, 205, 159]
    assert prime["costNow"] == 269
    assert prime["priceRange"]["text"] == "From $159 to $269"
    opts = client.get(f"/api/vehicle/{SARAH_VIN}/items/brakes/options?budget=200", headers=h).json()
    assert opts["recommendation"] == "Value pads fits your $200 budget. OEM Honda pads would cost $110 more."


def test_old_database_gets_per_dealer_prices(tmp_path):
    """A database made before per-dealer prices is upgraded when the server starts."""
    from app.db import init_db
    from app.seed import reset, seed_if_empty
    path = tmp_path / "old.db"
    reset(path, date(2026, 12, 2))
    with connect(path) as db:
        db.execute("DROP TABLE part_options")
        db.execute("""CREATE TABLE part_options (id INTEGER PRIMARY KEY, item_id TEXT, option_key TEXT,
                      label TEXT, parts_type TEXT, price INTEGER, warranty TEXT, note TEXT, sort_order INTEGER)""")
    init_db(path)
    seed_if_empty(path)
    with connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM part_options WHERE dealer_id='prime'").fetchone()[0] == 12


# ---------- where each finding comes from ----------

def test_each_item_says_where_its_data_comes_from(client):
    items = by_id(get_card(client))           # today = 2026-12-02
    assert items["brakes"]["source"] == {"type": "measured", "label": "Measured at Apex Honda on Nov 14, 2026",
                                         "dealer": "Apex Honda", "date": "2026-11-14",
                                         "repairOrder": items["brakes"]["source"]["repairOrder"],
                                         "system": "Dealer system (DMS) · Sample data"}
    assert items["oil"]["source"]["type"] == "record"
    assert items["oil"]["source"]["label"] == "From your service record at Apex Honda on May 16, 2026"


def test_findings_name_their_repair_order(client):
    """Items checked on the same visit share one repair order, like in a real DMS; estimates have none."""
    items = by_id(get_card(client))
    ros = {i: v["source"]["repairOrder"] for i, v in items.items()}
    assert ros["brakes"].startswith("RO-") and len(ros["brakes"]) == 8
    assert ros["brakes"] == ros["battery"]          # both measured at Apex Honda on the same day
    assert ros["oil"] != ros["brakes"]
    for v in items.values():
        if v["source"]["type"] == "estimate":
            assert v["source"]["repairOrder"] is None


# ---------- every demo owner has a real card; waiting never looks cheaper ----------

def test_skip_cost_never_below_todays_price(client):
    for item in get_card(client)["items"]:
        for c in item["skipCost"].values():
            assert c["min"] >= item["costNow"] and c["max"] >= c["min"], item["id"]


def test_other_demo_owners_have_specs_and_items(client):
    db = connect()
    vins = [r["vin"] for r in db.execute(
        "SELECT vin FROM vehicles WHERE customer_id IS NOT NULL AND vin != ? LIMIT 5", (SARAH_VIN,))]
    for vin in vins:
        car = client.get(f"/api/vehicle/{vin}").json()
        assert car["engine"] and car["bodyClass"] and car["plant"]
        card = client.get(f"/api/vehicle/{vin}/health",
                          headers={"Authorization": f"Bearer {token(client, vin)}"}).json()
        assert len(card["items"]) >= 4
        assert all(i["source"]["type"] == "estimate" for i in card["items"])
