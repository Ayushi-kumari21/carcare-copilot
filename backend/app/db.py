"""Database helpers: open the SQLite file and create the tables.

How other code uses this:
    from app.db import get_db
    @app.get("/something")
    def something(db = Depends(get_db)):
        rows = db.execute("SELECT * FROM dealers").fetchall()
"""
import sqlite3
from pathlib import Path

from app import config

SCHEMA_FILE = Path(__file__).with_name("schema.sql")

# The tables schema.sql must create (used by the health check and tests).
EXPECTED_TABLES = {
    "dealers", "customers", "vehicles", "recalls",
    "service_catalog", "vehicle_items", "skip_costs", "part_options",
    "declines", "deferral_contracts", "bookings",
    "outbox", "sessions", "app_clock", "alerts_sent", "dms_sync",
}


def connect(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Open a connection. Rows behave like dicts: row["name"]."""
    path = Path(db_path or config.DATABASE_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")   # SQLite needs this per connection
    return conn


# Columns added after the first version of the schema. init_db adds them to
# older database files, so nobody has to delete their local database.
ADDED_COLUMNS = [
    ("vehicles", "nhtsa_fetched_at", "TEXT"),
    ("vehicles", "odometer_estimated", "INTEGER NOT NULL DEFAULT 0"),
    ("bookings", "slot_at", "TEXT"),
    ("bookings", "lines", "TEXT"),
    ("vehicle_items", "data_source", "TEXT"),
    ("vehicle_items", "checked_on", "TEXT"),
    ("vehicle_items", "checked_by", "TEXT"),
    ("bookings", "pickup", "INTEGER NOT NULL DEFAULT 0"),
    ("alerts_sent", "followed_up", "INTEGER NOT NULL DEFAULT 0"),
    ("alerts_sent", "called_at", "TEXT"),
    ("alerts_sent", "call_outcome", "TEXT"),
    ("vehicles", "odometer_before", "INTEGER"),
]


def init_db(db_path: Path | str | None = None) -> None:
    """Create any missing tables and columns. Safe to run every time the server starts."""
    with connect(db_path) as conn:
        # Before per-dealer prices, part_options had no dealer_id. It only holds the
        # price list, so drop the old table; seed_if_empty refills it.
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(part_options)")}
        if cols and "dealer_id" not in cols:
            conn.execute("DROP TABLE part_options")
        conn.executescript(SCHEMA_FILE.read_text(encoding="utf-8"))
        for table, column, col_type in ADDED_COLUMNS:
            existing = {r["name"] for r in conn.execute(f'PRAGMA table_info("{table}")')}
            if column not in existing:
                conn.execute(f'ALTER TABLE "{table}" ADD COLUMN "{column}" {col_type}')


def drop_all(db_path: Path | str | None = None) -> None:
    """Delete every table (used by Reset Demo before re-seeding)."""
    with connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = OFF")
        tables = [r["name"] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        )]
        for name in tables:
            conn.execute(f'DROP TABLE IF EXISTS "{name}"')
        conn.execute("PRAGMA foreign_keys = ON")


def list_tables(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
    )
    return {r["name"] for r in rows}


def get_db():
    """FastAPI dependency: one connection per request, closed afterwards."""
    conn = connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()
