"""Activity log: an append-only record of important actions."""

from datetime import datetime


def current_time(now=None):
    """Return the injected clock value, or the real local time."""
    return now if now is not None else datetime.now()


def timestamp(now=None):
    return current_time(now).strftime("%Y-%m-%d %H:%M:%S")


def log(conn, action, entity, entity_id, details="", now=None):
    conn.execute(
        "INSERT INTO activity_log (created_at, action, entity, entity_id, details)"
        " VALUES (?, ?, ?, ?, ?)",
        (timestamp(now), action, entity, entity_id, details))


def recent(conn, limit=10):
    return conn.execute(
        "SELECT * FROM activity_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
