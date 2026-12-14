-- CarCare Copilot database schema (SQLite)
-- Conventions:
--   * money is stored as whole US dollars (INTEGER)
--   * distances are in miles
--   * dates are ISO text: '2026-12-02', datetimes: '2026-12-02T09:30:00'
--   * urgency is NOT stored: it is calculated from vehicle_items + the app clock,
--     so "Simulate Time" changes urgency automatically.
-- Every table uses CREATE TABLE IF NOT EXISTS, so running this file twice is safe.

PRAGMA foreign_keys = ON;

-- =========================================================
-- A. Who and what
-- =========================================================

-- Dealerships (service centers). id is a short slug: 'apex', 'prime'.
CREATE TABLE IF NOT EXISTS dealers (
    id           TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    address      TEXT NOT NULL,
    phone        TEXT,
    distance_mi  REAL,                 -- distance shown in the customer app
    labor_rate   INTEGER NOT NULL      -- dollars per labor hour
);

-- Car owners. dealer_id is their preferred service center
-- ("Change Service Center" just updates this column; history keeps its own dealer_id).
CREATE TABLE IF NOT EXISTS customers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    email       TEXT NOT NULL,
    phone       TEXT,
    dealer_id   TEXT NOT NULL REFERENCES dealers(id),
    created_at  TEXT NOT NULL
);

-- Vehicles, keyed by their 17-character VIN.
-- Specs (year..plant) are public NHTSA data; odometer and owner are private.
CREATE TABLE IF NOT EXISTS vehicles (
    vin                TEXT PRIMARY KEY CHECK (length(vin) = 17),
    customer_id        INTEGER REFERENCES customers(id),   -- NULL = no owner on file yet
    year               INTEGER,
    make               TEXT,
    model              TEXT,
    trim               TEXT,
    engine             TEXT,
    body_class         TEXT,
    plant              TEXT,
    odometer_mi        INTEGER NOT NULL DEFAULT 0,
    miles_per_day      REAL NOT NULL DEFAULT 30,           -- used by Simulate Time
    last_service_date  TEXT,
    nhtsa_fetched_at   TEXT,                               -- when specs/recalls last came from NHTSA live
    odometer_estimated INTEGER NOT NULL DEFAULT 0,         -- 1 = we guessed it; the owner hasn't entered it yet
    odometer_before    INTEGER                             -- the reading before the owner's last entry (to fix a typo)
);

-- Public safety recalls, saved from the NHTSA API so the demo works offline.
CREATE TABLE IF NOT EXISTS recalls (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    vin        TEXT NOT NULL REFERENCES vehicles(vin) ON DELETE CASCADE,
    campaign   TEXT NOT NULL,
    component  TEXT,
    summary    TEXT,
    remedy     TEXT,
    source     TEXT NOT NULL DEFAULT 'nhtsa_cache'   -- 'nhtsa_live' or 'nhtsa_cache'
);

-- =========================================================
-- B. The car's health
-- =========================================================

-- The menu of services and the rules behind them.
-- id matches the customer app: 'brakes', 'oil', 'tires', 'cabin'.
CREATE TABLE IF NOT EXISTS service_catalog (
    id               TEXT PRIMARY KEY,
    name             TEXT NOT NULL,
    icon             TEXT,
    is_safety        INTEGER NOT NULL DEFAULT 0 CHECK (is_safety IN (0, 1)),
    interval_mi      INTEGER,            -- OEM interval in miles (NULL if wear-based only)
    interval_days    INTEGER,            -- OEM interval in days
    why              TEXT NOT NULL,      -- plain-English "why it matters"
    -- Optional wear measurement rules (e.g. brake pads in mm):
    wear_unit        TEXT,               -- 'mm', '/32 in', ...
    wear_min_safe    REAL,               -- replace at or below this
    wear_new         REAL,               -- value when new
    wear_per_1000mi  REAL,               -- how fast it wears
    sort_order       INTEGER NOT NULL DEFAULT 0
);

-- This vehicle's condition for each service.
CREATE TABLE IF NOT EXISTS vehicle_items (
    vin             TEXT NOT NULL REFERENCES vehicles(vin) ON DELETE CASCADE,
    item_id         TEXT NOT NULL REFERENCES service_catalog(id),
    last_done_mi    INTEGER,             -- odometer when last serviced
    last_done_date  TEXT,                -- date when last serviced
    measured_value  REAL,                -- e.g. 3.0 (mm) for brake pads
    measured_at_mi  INTEGER,             -- odometer when it was measured
    finding         TEXT,                -- what the technician noted
    data_source     TEXT,                -- 'measured' (checked at a visit), 'record' (service history), 'estimate'
    checked_on      TEXT,                -- date of that visit / record
    checked_by      TEXT,                -- dealer id of that visit / record
    PRIMARY KEY (vin, item_id)
);

-- "Cost of skipping": price range if the work waits N months.
-- months = 0 is today's price.
CREATE TABLE IF NOT EXISTS skip_costs (
    item_id   TEXT NOT NULL REFERENCES service_catalog(id),
    months    INTEGER NOT NULL CHECK (months IN (0, 1, 3, 6)),
    cost_min  INTEGER NOT NULL,
    cost_max  INTEGER NOT NULL,
    risk      TEXT NOT NULL,
    PRIMARY KEY (item_id, months),
    CHECK (cost_min <= cost_max)
);

-- Budget-smart options: OEM vs aftermarket tiers for each service.
-- Each dealer has its own price list (in production: the dealer's menu pricing in Tekion).
CREATE TABLE IF NOT EXISTS part_options (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    dealer_id   TEXT NOT NULL REFERENCES dealers(id),
    item_id     TEXT NOT NULL REFERENCES service_catalog(id),
    option_key  TEXT NOT NULL,           -- 'oem', 'after', 'value' (matches the app)
    label       TEXT NOT NULL,
    parts_type  TEXT NOT NULL CHECK (parts_type IN ('OEM', 'Aftermarket')),
    price       INTEGER NOT NULL,
    warranty    TEXT,
    note        TEXT,
    sort_order  INTEGER NOT NULL DEFAULT 0,   -- quality rank: 0 = best quality
    UNIQUE (dealer_id, item_id, option_key)
);

-- =========================================================
-- C. Customer actions (what the dealer dashboard counts)
-- =========================================================

-- Every "Not now". dealer_id is a snapshot, so history survives a dealer change.
CREATE TABLE IF NOT EXISTS declines (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    vin          TEXT NOT NULL REFERENCES vehicles(vin) ON DELETE CASCADE,
    customer_id  INTEGER REFERENCES customers(id),
    dealer_id    TEXT NOT NULL REFERENCES dealers(id),
    item_id      TEXT NOT NULL REFERENCES service_catalog(id),
    reason       TEXT NOT NULL CHECK (reason IN ('cost', 'time', 'trust')),
    value_usd    INTEGER NOT NULL DEFAULT 0,      -- price of the declined work
    outcome      TEXT NOT NULL DEFAULT 'pending'
                 CHECK (outcome IN ('pending', 'recovered', 'lost')),
    created_at   TEXT NOT NULL,
    resolved_at  TEXT,
    booking_id   TEXT REFERENCES bookings(id)     -- set when the customer comes back
);

-- "Safe until <date> or +<miles>, whichever comes first."
CREATE TABLE IF NOT EXISTS deferral_contracts (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    decline_id       INTEGER NOT NULL REFERENCES declines(id) ON DELETE CASCADE,
    vin              TEXT NOT NULL REFERENCES vehicles(vin) ON DELETE CASCADE,
    dealer_id        TEXT NOT NULL REFERENCES dealers(id),
    item_id          TEXT NOT NULL REFERENCES service_catalog(id),
    safe_until_date  TEXT NOT NULL,
    safe_until_mi    INTEGER NOT NULL,
    status           TEXT NOT NULL DEFAULT 'active'
                     CHECK (status IN ('active', 'expired', 'converted', 'cancelled')),
    reminder_sent    INTEGER NOT NULL DEFAULT 0 CHECK (reminder_sent IN (0, 1)),
    created_at       TEXT NOT NULL,
    expired_at       TEXT
);

-- Service bookings. id looks like 'BK1234' (matches the app).
CREATE TABLE IF NOT EXISTS bookings (
    id           TEXT PRIMARY KEY,
    vin          TEXT NOT NULL REFERENCES vehicles(vin) ON DELETE CASCADE,
    customer_id  INTEGER REFERENCES customers(id),
    dealer_id    TEXT NOT NULL REFERENCES dealers(id),
    slot         TEXT NOT NULL,                   -- display text, e.g. 'Thu, Dec 3 · 9:00 AM'
    slot_at      TEXT,                            -- the same slot as '2026-12-03T09:00' (used to find free times)
    lines        TEXT,                            -- JSON: [{"itemId","optionId","label","price"}]
    item_ids     TEXT NOT NULL,                   -- JSON list, e.g. '["brakes","oil"]'
    option_key   TEXT,                            -- chosen budget option, if any
    total_usd    INTEGER NOT NULL DEFAULT 0,
    status       TEXT NOT NULL DEFAULT 'confirmed'
                 CHECK (status IN ('confirmed', 'completed', 'cancelled')),
    source       TEXT NOT NULL DEFAULT 'app'      -- 'app' or 'reminder' (came back after a deferral)
                 CHECK (source IN ('app', 'reminder')),
    pickup       INTEGER NOT NULL DEFAULT 0,      -- 1 = free pickup and drop-off at home
    created_at   TEXT NOT NULL
);

-- =========================================================
-- D. System
-- =========================================================

-- Every SMS and email. status 'recorded' = shown in the app only;
-- 'sent' = really delivered by Twilio/SendGrid.
CREATE TABLE IF NOT EXISTS outbox (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id  INTEGER REFERENCES customers(id),
    dealer_id    TEXT REFERENCES dealers(id),
    channel      TEXT NOT NULL CHECK (channel IN ('sms', 'email')),
    to_addr      TEXT NOT NULL,
    subject      TEXT,
    body         TEXT NOT NULL,
    urgency      TEXT CHECK (urgency IN ('critical', 'high', 'medium', 'low')),
    kind         TEXT NOT NULL DEFAULT 'info',    -- 'otp', 'booking', 'deferral', 'reminder', 'alert', 'info'
    status       TEXT NOT NULL DEFAULT 'recorded'
                 CHECK (status IN ('recorded', 'sent', 'failed')),
    created_at   TEXT NOT NULL
);

-- OTP sessions: private endpoints require a valid token.
CREATE TABLE IF NOT EXISTS sessions (
    token        TEXT PRIMARY KEY,
    vin          TEXT NOT NULL REFERENCES vehicles(vin) ON DELETE CASCADE,
    customer_id  INTEGER REFERENCES customers(id),
    created_at   TEXT NOT NULL,
    expires_at   TEXT NOT NULL
);

-- The fake "today" used everywhere. Simulate Time moves it forward.
-- Exactly one row (id = 1).
CREATE TABLE IF NOT EXISTS app_clock (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    today       TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

-- Bookings sent to the dealer's system (DMS) scheduler: new, moved or cancelled appointments.
-- status 'sample' = logged only (sample connector); a real connector would store 'sent' or 'failed'.
CREATE TABLE IF NOT EXISTS dms_sync (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    dealer_id   TEXT NOT NULL REFERENCES dealers(id),
    booking_id  TEXT NOT NULL,
    action      TEXT NOT NULL CHECK (action IN ('create', 'move', 'cancel')),
    payload     TEXT NOT NULL,                  -- JSON appointment record (see dms.appointment)
    status      TEXT NOT NULL DEFAULT 'sample' CHECK (status IN ('sample', 'sent', 'failed')),
    created_at  TEXT NOT NULL
);

-- Indexes so the dealer dashboard filters by dealer quickly.
CREATE INDEX IF NOT EXISTS idx_customers_dealer ON customers(dealer_id);
CREATE INDEX IF NOT EXISTS idx_declines_dealer  ON declines(dealer_id);
CREATE INDEX IF NOT EXISTS idx_contracts_dealer ON deferral_contracts(dealer_id);
CREATE INDEX IF NOT EXISTS idx_bookings_dealer  ON bookings(dealer_id);
CREATE INDEX IF NOT EXISTS idx_outbox_customer  ON outbox(customer_id);

-- Urgency alerts already sent: one per car, item and urgency level (see alerts.py).
CREATE TABLE IF NOT EXISTS alerts_sent (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    vin      TEXT NOT NULL REFERENCES vehicles(vin) ON DELETE CASCADE,
    item_id  TEXT NOT NULL,
    level    TEXT NOT NULL CHECK (level IN ('critical', 'high', 'medium')),
    sent_at  TEXT NOT NULL,
    followed_up INTEGER NOT NULL DEFAULT 0,   -- 1 = the 48-hour follow-up went out
    called_at   TEXT,                         -- critical alerts: when the service advisor called
    call_outcome TEXT,                        -- 'booked', 'call_back', 'no_answer' or 'declined'
    UNIQUE (vin, item_id, level)
);
