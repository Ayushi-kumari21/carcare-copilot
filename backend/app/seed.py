"""Seed data: the demo's starting story.

- Two dealers (Apex Honda, Prime Honda)
- Sarah Miller and her 2020 Honda Accord (the hero of the demo)
- ~90 days of background history so the dealer dashboard has real patterns

All dates are relative to "today", so the demo never shows stale dates.
The background history uses a fixed random seed, so every reset is identical.

Reset the database by hand (from the backend/ folder):
    python -m app.seed
"""
import json
import os
import random
from datetime import date, datetime, time, timedelta

from app.db import connect, drop_all, init_db
from app.schedule import create_default_items
from app.vin import with_check_digit

SARAH_VIN = "1HGCV1F37LA012345"

# Offline backup of the real NHTSA recalls for a 2020 Honda Accord, taken from a
# live lookup on 2026-12-03 (shortened). A live lookup replaces these with NHTSA's full text.
# campaign, component, summary, remedy
SARAH_RECALLS = [
    ("20V771000", "ELECTRICAL SYSTEM:BODY CONTROL MODULE:SOFTWARE",
     "A software error may cause intermittent or continuous disruptions in communication between "
     "the Body Control Module (BCM) and other components, affecting the windshield wipers and "
     "defroster, rearview camera, exterior lights and power windows.",
     "Dealers will update the BCM software, free of charge."),
    ("21V215000", "FUEL SYSTEM, GASOLINE:DELIVERY:FUEL PUMP",
     "The low-pressure fuel pump inside the fuel tank may fail.",
     "Dealers will replace the fuel pump assembly, free of charge."),
    ("23V858000", "FUEL SYSTEM, GASOLINE:DELIVERY:FUEL PUMP",
     "The fuel pump inside the fuel tank may fail.",
     "Dealers will replace the fuel pump module, free of charge."),
    ("24V064000", "AIR BAGS:SENSOR:OCCUPANT CLASSIFICATION:FRONT PASSENGER",
     "The front passenger seat weight sensor may crack and short circuit, failing to suppress "
     "the air bag as intended.",
     "Dealers will replace the seat weight sensors, free of charge."),
    ("26V332000", "AIR BAGS:SENSOR:OCCUPANT CLASSIFICATION:FRONT PASSENGER",
     "The front passenger seat weight sensor may crack and short circuit, which can cause the "
     "air bags to deploy unintentionally during a crash.",
     "Dealers will replace the seat weight sensors, free of charge."),
]

DEALERS = [
    # id, name, address, phone, distance_mi, labor_rate
    ("apex", "Apex Honda", "1200 Main St", "(555) 010-1200", 2.1, 165),
    ("prime", "Prime Honda", "88 Oak Ave", "(555) 010-8800", 4.6, 150),
]

# id, name, icon, is_safety, interval_mi, interval_days, why,
# wear_unit, wear_min_safe, wear_new, wear_per_1000mi, sort_order
CATALOG = [
    ("brakes", "Front brake pads", "🛑", 1, None, None,
     "Worn pads increase stopping distance and can damage the rotors.",
     "mm", 3.0, 10.0, 0.2, 1),
    ("oil", "Engine oil & filter", "🛢️", 0, 7500, 365,
     "Turbo engines are hard on oil. Old oil wears the turbo and timing chain.",
     None, None, None, None, 2),
    ("tires", "Tire rotation", "🛞", 0, 7500, None,
     "Rotating evens out wear so all four tires last longer.",
     None, None, None, None, 3),
    ("cabin", "Cabin air filter", "🌬️", 0, 15000, 730,
     "A dirty filter means weaker A/C and more dust and pollen inside.",
     None, None, None, None, 4),
    # Extra services that appear only in background dealer history.
    ("battery", "12V battery", "🔋", 0, None, 1460,
     "A weak battery can leave you stranded on a cold morning.", None, None, None, None, 5),
    ("alignment", "Wheel alignment", "📐", 0, 15000, None,
     "Misalignment wears tires unevenly and pulls the car to one side.", None, None, None, None, 6),
    ("coolant", "Coolant flush", "🌡️", 0, 60000, 1825,
     "Old coolant can corrode the radiator and water pump.", None, None, None, None, 7),
    ("spark_plugs", "Spark plugs", "⚡", 0, 100000, None,
     "Worn plugs cause misfires and worse fuel economy.", None, None, None, None, 8),
]

# Cost of skipping: item -> {months: (min, max, risk)}. months 0 = price today.
# Same numbers as the customer app's mock data.
SKIP_COSTS = {
    "brakes": {0: (289, 289, "Replace now."),
               1: (289, 350, "Squealing; stopping distance increases."),
               3: (520, 680, "Metal-on-metal: rotors likely need replacing."),
               6: (750, 1100, "Rotors + calipers; real risk of brake failure.")},
    "oil": {0: (89, 89, "Change now."),
            1: (89, 89, "Small extra engine wear."),
            3: (89, 400, "Sludge build-up; possible turbo wear."),
            6: (400, 3200, "Turbo or engine damage possible.")},
    "tires": {0: (39, 39, "Rotate now."),
              1: (39, 39, "No real change."),
              3: (39, 220, "Front tires wear faster; may need 2 new tires sooner."),
              6: (380, 520, "Front pair likely needs replacing.")},
    "battery": {0: (210, 210, "Replace now."),
                1: (210, 210, "No change."),
                3: (210, 210, "No change expected."),
                6: (210, 350, "Weaker on cold mornings; small risk of a no-start and a tow.")},
    "cabin": {0: (45, 45, "Replace now."),
              1: (45, 45, "No change."),
              3: (45, 45, "Slightly weaker airflow."),
              6: (45, 60, "Musty smell, weaker A/C.")},
}

# Budget options: item -> [(option_key, label, price, warranty, note)], best quality first.
# These are Apex Honda's prices. Prime Honda has its own list below.
OPTIONS = {
    "brakes": [("oem", "OEM Honda pads", 289, "12 mo / 12k mi", "Factory fit and feel."),
               ("after", "Premium aftermarket", 219, "24 mo / 24k mi", "Ceramic, low dust."),
               ("value", "Value pads", 169, "6 mo / 6k mi", "Cheapest safe option.")],
    "oil": [("oem", "Honda Genuine 0W-20", 89, "Dealer record", "Keeps warranty history clean."),
            ("after", "Full synthetic (Mobil 1)", 74, "Dealer record", "Same spec, lower price.")],
    "tires": [("oem", "Rotation + balance", 59, "—", "Smoother ride."),
              ("value", "Rotation only", 39, "—", "Quick, 20 minutes.")],
    "battery": [("oem", "Honda OEM battery", 210, "36 mo replacement", "Exact fit, free battery test each visit."),
                ("after", "Premium aftermarket (AGM)", 185, "36 mo replacement", "Handles cold starts well."),
                ("value", "Value battery", 140, "18 mo replacement", "Cheapest; shorter life.")],
    "cabin": [("oem", "Honda filter", 45, "—", "Installed by dealer."),
              ("value", "Aftermarket filter", 29, "—", "Same fit.")],
}

# Prime Honda's price list: same parts, its own prices (lower labor rate, a bit farther away).
PRIME_PRICES = {
    "brakes": {"oem": 269, "after": 205, "value": 159},
    "oil": {"oem": 79, "after": 69},
    "tires": {"oem": 49, "value": 35},
    "battery": {"oem": 199, "after": 179, "value": 135},
    "cabin": {"oem": 39, "value": 25},
}


def price_lists():
    """dealer_id -> item -> options, for every dealer."""
    prime = {item: [(k, label, PRIME_PRICES[item][k], w, note) for k, label, _, w, note in opts]
             for item, opts in OPTIONS.items()}
    return {"apex": OPTIONS, "prime": prime}


def seed_options(conn) -> None:
    existing = {r[0] for r in conn.execute("SELECT id FROM dealers")}
    for dealer_id, lists in price_lists().items():
        if dealer_id not in existing:
            continue
        for item_id, opts in lists.items():
            for order, (key, label, price, warranty, note) in enumerate(opts):
                conn.execute(
                    "INSERT INTO part_options (dealer_id, item_id, option_key, label, parts_type, price, "
                    "warranty, note, sort_order) VALUES (?,?,?,?,?,?,?,?,?)",
                    (dealer_id, item_id, key, label, "OEM" if key == "oem" else "Aftermarket",
                     price, warranty, note, order))


# Typical price of each service, used for background history values.
BACKGROUND_PRICES = {
    "brakes": 289, "oil": 89, "tires": 39, "cabin": 45,
    "battery": 210, "alignment": 130, "coolant": 160, "spark_plugs": 320,
}

FIRST_NAMES = ["James", "Maria", "David", "Priya", "Michael", "Emily", "Daniel", "Sofia",
               "Chris", "Aisha", "Kevin", "Laura", "Ryan", "Mei", "Jason", "Olivia",
               "Brian", "Nina", "Eric", "Hannah", "Omar", "Grace", "Tyler", "Zoe"]
LAST_NAMES = ["Johnson", "Garcia", "Lee", "Patel", "Brown", "Nguyen", "Davis", "Martinez",
              "Wilson", "Khan", "Clark", "Lopez", "Walker", "Chen", "Young", "Hall"]

# Honda VIN prefixes (first 8 chars) by model; the year letter goes at position 10.
MODELS = [("Accord", "1HGCV1F3"), ("Civic", "2HGFE2F5"), ("CR-V", "7FARW2H5"),
          ("Pilot", "5FNYF6H5"), ("HR-V", "3CZRU6H5"), ("Odyssey", "5FNRL6H7")]
# Public specs per model (what NHTSA's decoder returns), so every demo car has a full info card.
MODEL_SPECS = {
    "Accord": ("1.5L Turbo I4", "Sedan/Saloon", "Marysville, Ohio"),
    "Civic": ("2.0L I4", "Sedan/Saloon", "Greensburg, Indiana"),
    "CR-V": ("1.5L Turbo I4", "Sport Utility Vehicle (SUV)", "East Liberty, Ohio"),
    "Pilot": ("3.5L V6", "Sport Utility Vehicle (SUV)", "Lincoln, Alabama"),
    "HR-V": ("1.8L I4", "Sport Utility Vehicle (SUV)", "Celaya, Mexico"),
    "Odyssey": ("3.5L V6", "Minivan", "Lincoln, Alabama"),
}
YEAR_CODES = {2017: "H", 2018: "J", 2019: "K", 2020: "L", 2021: "M", 2022: "N", 2023: "P", 2024: "R"}

SLOT_TIMES = ["8:00 AM", "9:00 AM", "10:30 AM", "11:30 AM", "1:00 PM", "2:30 PM", "4:00 PM"]


def _dt(d: date, hour: int = 10, minute: int = 0) -> str:
    return datetime.combine(d, time(hour, minute)).isoformat(timespec="seconds")


def slot_at(d: date, t: str) -> str:
    """(Dec 4, '9:00 AM') -> '2026-12-04T09:00'"""
    return f"{d.isoformat()}T{datetime.strptime(t, '%I:%M %p'):%H:%M}"


def _slot_label(d: date, t: str) -> str:
    return f"{d.strftime('%a, %b')} {d.day} · {t}"


def seed(conn, today: date | None = None) -> None:
    """Fill an empty database. today defaults to the real date."""
    today = today or date.today()
    rng = random.Random(42)                       # fixed seed -> identical every reset
    ago = lambda days: today - timedelta(days=days)

    # ---- clock ----
    conn.execute("INSERT INTO app_clock (id, today, updated_at) VALUES (1, ?, ?)",
                 (today.isoformat(), _dt(today, 0)))

    # ---- dealers ----
    conn.executemany(
        "INSERT INTO dealers (id, name, address, phone, distance_mi, labor_rate) VALUES (?,?,?,?,?,?)",
        DEALERS)

    # ---- service catalog, costs, options ----
    conn.executemany(
        "INSERT INTO service_catalog (id, name, icon, is_safety, interval_mi, interval_days, why, "
        "wear_unit, wear_min_safe, wear_new, wear_per_1000mi, sort_order) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", CATALOG)
    for item_id, by_month in SKIP_COSTS.items():
        for months, (lo, hi, risk) in by_month.items():
            conn.execute("INSERT INTO skip_costs (item_id, months, cost_min, cost_max, risk) "
                         "VALUES (?,?,?,?,?)", (item_id, months, lo, hi, risk))
    seed_options(conn)

    # ---- Sarah ----
    sarah_email = os.getenv("DEMO_EMAIL") or "sarah.demo@example.com"
    sarah_phone = os.getenv("DEMO_PHONE") or "+1 555 010 4821"
    cur = conn.execute(
        "INSERT INTO customers (name, email, phone, dealer_id, created_at) VALUES (?,?,?,?,?)",
        ("Sarah Miller", sarah_email, sarah_phone, "apex", _dt(ago(700))))
    sarah_id = cur.lastrowid
    odo = 48230
    conn.execute(
        "INSERT INTO vehicles (vin, customer_id, year, make, model, trim, engine, body_class, plant, "
        "odometer_mi, miles_per_day, last_service_date) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (SARAH_VIN, sarah_id, 2020, "Honda", "Accord", "Sport", "1.5L Turbo I4", "Sedan/Saloon",
         "Marysville, Ohio", odo, 22.0, ago(200).isoformat()))
    conn.executemany(
        "INSERT INTO recalls (vin, campaign, component, summary, remedy, source) VALUES (?,?,?,?,?,?)",
        [(SARAH_VIN, *r, "nhtsa_snapshot") for r in SARAH_RECALLS])
    inspected = ago(18)            # last inspection visit at Apex (pads + battery checked, ~400 mi ago)
    sarah_items = [
        # item, last_done_mi, last_done_date, measured, measured_at_mi, finding, source, checked_on
        ("brakes", None, None, 3.1, odo - 400,
         "Pads measured 3.1 mm at the last visit (replace at 3 mm, new pads are 10 mm).",
         "measured", inspected),
        ("oil", odo - 8700, ago(200).isoformat(), None, None,
         "Last changed 8,700 miles ago (interval 7,500). Oil life low.", "record", ago(200)),
        ("tires", odo - 7040, ago(200).isoformat(), None, None,
         "Front tires 5/32\", rear 7/32\". Rotation due in about 460 miles.", "record", ago(200)),
        ("battery", None, ago(1220).isoformat(), None, None,
         "Battery tested healthy at the last visit (installed about 3 years 4 months ago).",
         "measured", inspected),
        ("cabin", odo - 13000, ago(400).isoformat(), None, None,
         "Replaced 13,000 miles ago. Due in about 2,000 miles.", "record", ago(400)),
    ]
    conn.executemany(
        "INSERT INTO vehicle_items (vin, item_id, last_done_mi, last_done_date, measured_value, "
        "measured_at_mi, finding, data_source, checked_on, checked_by) VALUES (?,?,?,?,?,?,?,?,?,?)",
        [(SARAH_VIN, *row[:6], row[6], row[7].isoformat(), "apex") for row in sarah_items])

    _seed_background(conn, rng, today)


def _seed_background(conn, rng: random.Random, today: date) -> None:
    """~40 customers and ~90 days of bookings, declines and deferral contracts."""
    ago = lambda days: today - timedelta(days=days)
    reasons = ["cost"] * 45 + ["trust"] * 35 + ["time"] * 20
    decline_items = ["oil", "tires", "cabin", "battery", "alignment", "coolant", "spark_plugs"]
    booking_counter = 1000

    def new_booking(vin, cust_id, dealer_id, items, day, source, status):
        nonlocal booking_counter
        booking_counter += 1
        if day.weekday() == 6:                    # service centers are closed on Sundays
            day -= timedelta(days=1)
        bid = f"BK{booking_counter}"
        conn.execute(
            "INSERT INTO bookings (id, vin, customer_id, dealer_id, slot, item_ids, option_key, "
            "total_usd, status, source, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (bid, vin, cust_id, dealer_id, _slot_label(day, t := rng.choice(SLOT_TIMES)),
             json.dumps(items), None, sum(BACKGROUND_PRICES[i] for i in items),
             status, source, _dt(min(day, today), rng.randint(8, 17))))   # upcoming ones were booked "today"
        conn.execute("UPDATE bookings SET slot_at = ? WHERE id = ?", (slot_at(day, t), bid))
        return bid

    customers = []
    odometers = {}
    used_names = set()
    for n in range(40):
        while True:
            name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
            if name not in used_names:
                used_names.add(name)
                break
        dealer_id = "apex" if rng.random() < 0.55 else "prime"
        email = name.lower().replace(" ", ".") + "@example.com"
        phone = f"+1 555 01{rng.randint(0, 9)} {rng.randint(1000, 9999)}"
        cur = conn.execute(
            "INSERT INTO customers (name, email, phone, dealer_id, created_at) VALUES (?,?,?,?,?)",
            (name, email, phone, dealer_id, _dt(ago(rng.randint(120, 900)))))
        model, prefix = rng.choice(MODELS)
        year = rng.choice(list(YEAR_CODES))
        vin = with_check_digit(prefix + "0" + YEAR_CODES[year] + "A" + f"{100000 + n * 137:06d}")
        engine, body, plant = MODEL_SPECS[model]
        conn.execute(
            "INSERT INTO vehicles (vin, customer_id, year, make, model, engine, body_class, plant, "
            "odometer_mi, miles_per_day) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (vin, cur.lastrowid, year, "Honda", model, engine, body, plant,
             rng.randint(8000, 95000), rng.randint(18, 45)))
        customers.append((cur.lastrowid, vin, dealer_id))
        odometers[vin] = conn.execute("SELECT odometer_mi FROM vehicles WHERE vin = ?", (vin,)).fetchone()[0]
        create_default_items(conn, vin, odometers[vin])   # so their health card isn't empty

    # Regular bookings over the last 90 days (completed in the past, a few upcoming).
    for _ in range(70):
        cust_id, vin, dealer_id = rng.choice(customers)
        day = ago(rng.randint(1, 90))
        items = rng.sample(list(BACKGROUND_PRICES), rng.randint(1, 2))
        new_booking(vin, cust_id, dealer_id, items, day, "app", "completed")
    for _ in range(6):
        cust_id, vin, dealer_id = rng.choice(customers)
        day = today + timedelta(days=rng.randint(1, 6))
        new_booking(vin, cust_id, dealer_id, [rng.choice(list(BACKGROUND_PRICES))], day, "app", "confirmed")

    conn.execute("""UPDATE vehicles SET last_service_date = (
        SELECT MAX(SUBSTR(b.slot_at, 1, 10)) FROM bookings b WHERE b.vin = vehicles.vin AND b.status = 'completed')
        WHERE customer_id IS NOT NULL AND last_service_date IS NULL""")

    # Declines. 25 of them came with a deferral contract.
    for n in range(60):
        cust_id, vin, dealer_id = rng.choice(customers)
        item = rng.choice(decline_items)
        reason = rng.choice(reasons)
        declined_on = ago(rng.randint(5, 90))
        value = BACKGROUND_PRICES[item]
        cur = conn.execute(
            "INSERT INTO declines (vin, customer_id, dealer_id, item_id, reason, value_usd, outcome, created_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (vin, cust_id, dealer_id, item, reason, value, "pending", _dt(declined_on, rng.randint(8, 17))))
        decline_id = cur.lastrowid

        if n < 25:
            # Deferral contract: "safe until" 20-45 days after the decline.
            safe_days = rng.randint(20, 45)
            safe_until = declined_on + timedelta(days=safe_days)
            contract = {"status": "active", "expired_at": None, "reminder_sent": 0}
            if safe_until < today:
                contract.update(status="expired", expired_at=_dt(safe_until, 9), reminder_sent=1)
                came_back = rng.random() < 0.62          # honest advice brought most of them back
                if came_back:
                    back_on = min(safe_until + timedelta(days=rng.randint(1, 7)), today)
                    bid = new_booking(vin, cust_id, dealer_id, [item], back_on, "reminder", "completed")
                    contract["status"] = "converted"
                    conn.execute("UPDATE declines SET outcome='recovered', resolved_at=?, booking_id=? WHERE id=?",
                                 (_dt(back_on, 12), bid, decline_id))
                elif (today - safe_until).days > 30:
                    conn.execute("UPDATE declines SET outcome='lost', resolved_at=? WHERE id=?",
                                 (_dt(safe_until + timedelta(days=30), 12), decline_id))
            conn.execute(
                "INSERT INTO deferral_contracts (decline_id, vin, dealer_id, item_id, safe_until_date, "
                "safe_until_mi, status, reminder_sent, created_at, expired_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (decline_id, vin, dealer_id, item, safe_until.isoformat(),
                 odometers[vin] + rng.randint(600, 1500), contract["status"], contract["reminder_sent"],
                 _dt(declined_on, 12), contract["expired_at"]))
        else:
            # No contract. Some came back anyway, older ones are counted as lost.
            roll = rng.random()
            if roll < 0.2:
                back_on = min(declined_on + timedelta(days=rng.randint(3, 20)), today)
                bid = new_booking(vin, cust_id, dealer_id, [item], back_on, "app", "completed")
                conn.execute("UPDATE declines SET outcome='recovered', resolved_at=?, booking_id=? WHERE id=?",
                             (_dt(back_on, 12), bid, decline_id))
            elif (today - declined_on).days > 60:
                conn.execute("UPDATE declines SET outcome='lost', resolved_at=? WHERE id=?",
                             (_dt(declined_on + timedelta(days=60), 12), decline_id))

    from app import dms
    dms.backfill(conn)          # upcoming bookings were sent to the dealer's scheduler when made


def reset(db_path=None, today: date | None = None) -> None:
    """Wipe everything and rebuild the demo from scratch (used by Reset Demo)."""
    drop_all(db_path)
    init_db(db_path)
    with connect(db_path) as conn:
        seed(conn, today)


def seed_if_empty(db_path=None, today: date | None = None) -> bool:
    """Seed only when the database has no dealers yet. Returns True if it seeded."""
    with connect(db_path) as conn:
        if conn.execute("SELECT COUNT(*) FROM dealers").fetchone()[0] == 0:
            seed(conn, today)
            return True
        if conn.execute("SELECT COUNT(*) FROM part_options").fetchone()[0] == 0:
            seed_options(conn)          # price list was rebuilt by init_db
    return False


if __name__ == "__main__":
    reset()
    with connect() as c:
        counts = {t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                  for t in ("dealers", "customers", "vehicles", "bookings", "declines", "deferral_contracts")}
    print("Demo data reset:", counts)
