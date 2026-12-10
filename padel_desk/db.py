"""SQLite schema, connections and transaction handling.

Integrity rules are enforced twice: in the service layer (to produce clear
messages) and in the database itself (triggers, CHECK constraints and a
partial unique index) so that concurrent requests cannot bypass them.
"""

import sqlite3
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS courts (
    id            INTEGER PRIMARY KEY,
    name          TEXT    NOT NULL UNIQUE,
    surface       TEXT    NOT NULL,
    offpeak_rate  INTEGER NOT NULL CHECK (offpeak_rate > 0),
    peak_rate     INTEGER NOT NULL CHECK (peak_rate >= offpeak_rate),
    status        TEXT    NOT NULL DEFAULT 'active'
                  CHECK (status IN ('active', 'maintenance'))
);

CREATE TABLE IF NOT EXISTS bookings (
    id             INTEGER PRIMARY KEY,
    reference      TEXT    NOT NULL UNIQUE,
    court_id       INTEGER NOT NULL REFERENCES courts(id),
    customer_name  TEXT    NOT NULL,
    phone          TEXT    NOT NULL,
    booking_date   TEXT    NOT NULL,
    start_hour     INTEGER NOT NULL CHECK (start_hour BETWEEN 0 AND 23),
    end_hour       INTEGER NOT NULL CHECK (end_hour > start_hour AND end_hour <= 24),
    price          INTEGER NOT NULL CHECK (price > 0),
    status         TEXT    NOT NULL DEFAULT 'confirmed'
                   CHECK (status IN ('confirmed', 'cancelled')),
    payment_status TEXT    NOT NULL DEFAULT 'unpaid'
                   CHECK (payment_status IN ('unpaid', 'paid', 'refunded')),
    notes          TEXT    NOT NULL DEFAULT '',
    created_at     TEXT    NOT NULL,
    updated_at     TEXT    NOT NULL,
    cancelled_at   TEXT
);

CREATE INDEX IF NOT EXISTS ix_bookings_slot
    ON bookings (court_id, booking_date, status);

CREATE TABLE IF NOT EXISTS transactions (
    id              INTEGER PRIMARY KEY,
    reference       TEXT    NOT NULL UNIQUE,
    booking_id      INTEGER NOT NULL REFERENCES bookings(id),
    kind            TEXT    NOT NULL CHECK (kind IN ('payment', 'refund')),
    method          TEXT    NOT NULL,
    amount          INTEGER NOT NULL CHECK (amount > 0),
    status          TEXT    NOT NULL
                    CHECK (status IN ('captured', 'refunded', 'completed')),
    idempotency_key TEXT    UNIQUE,
    related_id      INTEGER REFERENCES transactions(id),
    created_at      TEXT    NOT NULL
);

-- A booking can never hold more than one captured (non-refunded) payment.
CREATE UNIQUE INDEX IF NOT EXISTS ux_one_captured_payment
    ON transactions (booking_id)
    WHERE kind = 'payment' AND status = 'captured';

CREATE TABLE IF NOT EXISTS activity_log (
    id         INTEGER PRIMARY KEY,
    created_at TEXT    NOT NULL,
    action     TEXT    NOT NULL,
    entity     TEXT    NOT NULL,
    entity_id  INTEGER,
    details    TEXT    NOT NULL DEFAULT ''
);

-- Database-level protection against overlapping confirmed reservations.
CREATE TRIGGER IF NOT EXISTS trg_bookings_no_overlap_insert
BEFORE INSERT ON bookings
WHEN NEW.status = 'confirmed'
BEGIN
    SELECT RAISE(ABORT, 'booking overlap')
    WHERE EXISTS (
        SELECT 1 FROM bookings b
        WHERE b.court_id = NEW.court_id
          AND b.booking_date = NEW.booking_date
          AND b.status = 'confirmed'
          AND b.start_hour < NEW.end_hour
          AND b.end_hour > NEW.start_hour
    );
END;

CREATE TRIGGER IF NOT EXISTS trg_bookings_no_overlap_update
BEFORE UPDATE OF court_id, booking_date, start_hour, end_hour, status ON bookings
WHEN NEW.status = 'confirmed'
BEGIN
    SELECT RAISE(ABORT, 'booking overlap')
    WHERE EXISTS (
        SELECT 1 FROM bookings b
        WHERE b.id <> NEW.id
          AND b.court_id = NEW.court_id
          AND b.booking_date = NEW.booking_date
          AND b.status = 'confirmed'
          AND b.start_hour < NEW.end_hour
          AND b.end_hour > NEW.start_hour
    );
END;
"""

DEFAULT_COURTS = (
    # name, surface, off-peak SAR/hour, peak SAR/hour, status
    ("Court 01", "Indoor", 120, 150, "active"),
    ("Court 02", "Indoor", 120, 150, "active"),
    ("Court 03", "Outdoor", 90, 110, "active"),
    ("Court 04", "Outdoor", 90, 110, "active"),
    ("Court 05", "Outdoor", 80, 100, "maintenance"),
)


def connect(path):
    """Open a connection configured for safe concurrent use."""
    conn = sqlite3.connect(path, timeout=15, isolation_level=None,
                           check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 15000")
    if path != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db(conn):
    """Create the schema and the default courts if they do not exist."""
    conn.executescript(SCHEMA)
    count = conn.execute("SELECT COUNT(*) FROM courts").fetchone()[0]
    if count == 0:
        with transaction(conn):
            conn.executemany(
                "INSERT INTO courts (name, surface, offpeak_rate, peak_rate, status)"
                " VALUES (?, ?, ?, ?, ?)", DEFAULT_COURTS)


@contextmanager
def transaction(conn):
    """Run a block inside an IMMEDIATE transaction.

    BEGIN IMMEDIATE takes the database write lock at the start, so two
    concurrent requests that check-then-write are serialised.
    """
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")
