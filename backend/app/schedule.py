"""Starting service items for a newly registered car.

We don't know a new car's history, so we estimate from the odometer using the
standard schedule, and say so honestly in the finding text.
"""
import sqlite3

CORE_ITEMS = ["brakes", "oil", "tires", "cabin"]
PAD_LIFE_MI = 35000   # typical front pad life


def create_default_items(db: sqlite3.Connection, vin: str, odometer: int) -> None:
    catalog = {r["id"]: r for r in db.execute("SELECT * FROM service_catalog")}
    for item_id in CORE_ITEMS:
        item = catalog[item_id]
        if item["wear_unit"]:
            # Wear-based (brake pads): estimate thickness from miles since an assumed replacement.
            since = odometer % PAD_LIFE_MI
            measured = round(item["wear_new"] - item["wear_per_1000mi"] * since / 1000, 1)
            measured = max(measured, item["wear_min_safe"])
            db.execute(
                "INSERT INTO vehicle_items (vin, item_id, measured_value, measured_at_mi, finding, data_source) "
                "VALUES (?,?,?,?,?, 'estimate')",
                (vin, item_id, measured, odometer,
                 f"Estimated {measured} {item['wear_unit']} from your mileage. "
                 "We'll measure it at your next visit."))
        else:
            # Interval-based: assume it was last done at the most recent interval mark.
            last_done = odometer - (odometer % item["interval_mi"])
            db.execute(
                "INSERT INTO vehicle_items (vin, item_id, last_done_mi, finding, data_source) VALUES (?,?,?,?, 'estimate')",
                (vin, item_id, last_done,
                 f"Estimated from the standard schedule (every {item['interval_mi']:,} miles). "
                 "Tell us if you had it done more recently."))
