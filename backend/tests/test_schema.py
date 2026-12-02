import sqlite3

import pytest

from app.db import EXPECTED_TABLES, connect, drop_all, init_db, list_tables


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "schema.db"
    init_db(path)
    conn = connect(path)
    yield conn
    conn.close()


def test_all_tables_created(db):
    assert list_tables(db) == EXPECTED_TABLES


def test_init_db_is_safe_to_run_twice(tmp_path):
    path = tmp_path / "twice.db"
    init_db(path)
    init_db(path)  # must not fail
    with connect(path) as conn:
        assert list_tables(conn) == EXPECTED_TABLES


def test_drop_all_then_recreate(tmp_path):
    path = tmp_path / "reset.db"
    init_db(path)
    drop_all(path)
    with connect(path) as conn:
        assert list_tables(conn) == set()
    init_db(path)
    with connect(path) as conn:
        assert list_tables(conn) == EXPECTED_TABLES


def test_vin_must_be_17_characters(db):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO vehicles (vin) VALUES ('TOO-SHORT')")


def test_decline_reason_must_be_known(db):
    db.execute("INSERT INTO dealers (id, name, address, labor_rate) VALUES ('apex', 'Apex Honda', '1 Main St', 150)")
    db.execute("INSERT INTO vehicles (vin) VALUES ('1HGCV1F34LA012345')")
    db.execute("INSERT INTO service_catalog (id, name, why) VALUES ('oil', 'Oil', 'x')")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "INSERT INTO declines (vin, dealer_id, item_id, reason, created_at) "
            "VALUES ('1HGCV1F34LA012345', 'apex', 'oil', 'because', '2026-12-02')"
        )


def test_foreign_keys_are_enforced(db):
    # A customer pointing at a dealer that doesn't exist must be rejected.
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "INSERT INTO customers (name, email, dealer_id, created_at) "
            "VALUES ('Ghost', 'g@x.com', 'nope', '2026-12-02')"
        )


def test_app_clock_has_only_one_row(db):
    db.execute("INSERT INTO app_clock (id, today, updated_at) VALUES (1, '2026-12-02', 'now')")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO app_clock (id, today, updated_at) VALUES (2, '2026-12-03', 'now')")
