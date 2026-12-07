from datetime import date

import pytest

from app.db import connect
from app.seed import SARAH_VIN, reset, seed_if_empty
from app.vin import is_valid_vin

TODAY = date(2026, 12, 2)


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "seed.db"
    reset(path, today=TODAY)
    conn = connect(path)
    yield conn
    conn.close()


def one(db, sql, *args):
    return db.execute(sql, args).fetchone()[0]


def test_two_dealers(db):
    names = {r["name"] for r in db.execute("SELECT name FROM dealers")}
    assert names == {"Apex Honda", "Prime Honda"}


def test_sarahs_car(db):
    car = db.execute("SELECT * FROM vehicles WHERE vin = ?", (SARAH_VIN,)).fetchone()
    assert (car["year"], car["make"], car["model"]) == (2020, "Honda", "Accord")
    assert car["odometer_mi"] == 48230
    owner = db.execute("SELECT * FROM customers WHERE id = ?", (car["customer_id"],)).fetchone()
    assert owner["name"] == "Sarah Miller"
    assert owner["dealer_id"] == "apex"


def test_sarah_has_five_items_and_brakes_are_safety(db):
    items = {r["item_id"] for r in db.execute("SELECT item_id FROM vehicle_items WHERE vin = ?", (SARAH_VIN,))}
    assert items == {"brakes", "oil", "tires", "cabin", "battery"}
    assert one(db, "SELECT is_safety FROM service_catalog WHERE id = 'brakes'") == 1
    assert one(db, "SELECT COUNT(*) FROM service_catalog WHERE is_safety = 1") == 1


def test_prices_match_customer_app(db):
    assert one(db, "SELECT cost_min FROM skip_costs WHERE item_id='brakes' AND months=0") == 289
    assert one(db, "SELECT cost_max FROM skip_costs WHERE item_id='brakes' AND months=6") == 1100
    assert one(db, "SELECT COUNT(*) FROM part_options WHERE item_id='brakes' AND dealer_id='apex'") == 3
    assert one(db, "SELECT COUNT(*) FROM part_options WHERE item_id='brakes' AND dealer_id='prime'") == 3
    for item in ("brakes", "oil", "tires", "cabin", "battery"):
        assert one(db, "SELECT COUNT(*) FROM skip_costs WHERE item_id=?", item) == 4


def test_every_vin_is_valid(db):
    for (vin,) in db.execute("SELECT vin FROM vehicles"):
        assert is_valid_vin(vin), vin


def test_both_dealers_have_history(db):
    for dealer in ("apex", "prime"):
        assert one(db, "SELECT COUNT(*) FROM bookings WHERE dealer_id=?", dealer) > 10
        assert one(db, "SELECT COUNT(*) FROM declines WHERE dealer_id=?", dealer) > 10


def test_honesty_history_is_believable(db):
    converted = one(db, "SELECT COUNT(*) FROM deferral_contracts WHERE status='converted'")
    expired = one(db, "SELECT COUNT(*) FROM deferral_contracts WHERE status='expired'")
    score = converted / (converted + expired)
    assert 0.4 < score < 0.85
    assert one(db, "SELECT COUNT(*) FROM declines WHERE outcome='pending'") > 0


def test_sarah_has_no_history_yet(db):
    # Her decline and deferral happen live in the demo.
    assert one(db, "SELECT COUNT(*) FROM declines WHERE vin=?", SARAH_VIN) == 0
    assert one(db, "SELECT COUNT(*) FROM bookings WHERE vin=?", SARAH_VIN) == 0


def test_dates_follow_today(tmp_path):
    path = tmp_path / "later.db"
    reset(path, today=date(2026, 12, 8))
    with connect(path) as conn:
        assert one(conn, "SELECT today FROM app_clock") == "2026-12-08"
        newest = one(conn, "SELECT MAX(created_at) FROM declines")
        assert newest < "2026-12-09"


def test_reset_is_identical_every_time(tmp_path):
    def snapshot(path):
        reset(path, today=TODAY)
        with connect(path) as conn:
            return [tuple(r) for t in ("customers", "vehicles", "bookings", "declines", "deferral_contracts")
                    for r in conn.execute(f"SELECT * FROM {t} ORDER BY 1")]
    assert snapshot(tmp_path / "a.db") == snapshot(tmp_path / "b.db")


def test_seed_if_empty_only_seeds_once(tmp_path):
    from app.db import init_db
    path = tmp_path / "once.db"
    init_db(path)
    assert seed_if_empty(path, today=TODAY) is True
    assert seed_if_empty(path, today=TODAY) is False
    with connect(path) as conn:
        assert one(conn, "SELECT COUNT(*) FROM dealers") == 2


def test_no_bookings_on_sundays(db):
    """Service centers are closed on Sundays, so the demo history shouldn't book any."""
    from datetime import datetime
    days = [datetime.fromisoformat(r[0]).weekday() for r in db.execute("SELECT slot_at FROM bookings")]
    assert days and 6 not in days
