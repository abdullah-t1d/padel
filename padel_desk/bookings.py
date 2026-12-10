"""Booking service: availability, conflict detection, create, edit, cancel."""

import sqlite3
from datetime import datetime

from . import activity, config, payments, pricing, validation
from .db import transaction
from .errors import ConflictError, NotFoundError, ValidationError

BOOKING_SELECT = """
SELECT b.*, c.name AS court_name, c.surface AS court_surface
FROM bookings b JOIN courts c ON c.id = b.court_id
"""


def list_courts(conn):
    return conn.execute("SELECT * FROM courts ORDER BY id").fetchall()


def get_court(conn, court_id):
    court = conn.execute("SELECT * FROM courts WHERE id = ?", (court_id,)).fetchone()
    if court is None:
        raise ValidationError("The selected court does not exist.",
                              {"court_id": "Select an existing court."})
    return court


def require_active_court(conn, court_id):
    court = get_court(conn, court_id)
    if court["status"] != "active":
        raise ValidationError(f"{court['name']} is under maintenance and cannot be booked.",
                              {"court_id": "This court is under maintenance."})
    return court


def get_booking(conn, booking_id):
    row = conn.execute(BOOKING_SELECT + " WHERE b.id = ?", (booking_id,)).fetchone()
    if row is None:
        raise NotFoundError("Booking not found.")
    return row


def find_conflicts(conn, court_id, booking_date, start_hour, end_hour, exclude_id=None):
    """Return confirmed bookings on the same court that overlap [start, end).

    Two half-open intervals overlap when each one starts before the other
    ends. Back-to-back bookings (e.g. 16-18 and 18-20) do not overlap.
    """
    rows = conn.execute(
        "SELECT id, reference, start_hour, end_hour FROM bookings"
        " WHERE court_id = ? AND booking_date = ? AND status = 'confirmed'",
        (court_id, booking_date)).fetchall()
    conflicts = []
    for row in rows:
        if row["id"] == exclude_id:
            continue
        if row["start_hour"] < end_hour and start_hour < row["end_hour"]:
            conflicts.append(row)
    return conflicts


def _conflict_error(conflicts):
    first = conflicts[0]
    return ConflictError(
        f"This court is already reserved from {first['start_hour']:02d}:00 to "
        f"{first['end_hour']:02d}:00 (booking {first['reference']}). "
        "Choose another time or court.")


def quote(conn, court_id, start_hour, duration):
    court = get_court(conn, court_id)
    return pricing.calculate_price(court["offpeak_rate"], court["peak_rate"],
                                   start_hour, duration)


def create_booking(conn, form, now=None):
    """Validate and store a new confirmed, unpaid booking."""
    now = activity.current_time(now)
    data = validation.validate_booking(form, now)
    court = require_active_court(conn, data["court_id"])
    price, _ = pricing.calculate_price(court["offpeak_rate"], court["peak_rate"],
                                       data["start_hour"], data["duration"])
    stamp = activity.timestamp(now)
    try:
        with transaction(conn):
            conflicts = find_conflicts(conn, court["id"], data["booking_date"],
                                       data["start_hour"], data["end_hour"])
            if conflicts:
                raise _conflict_error(conflicts)
            next_id = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM bookings").fetchone()[0]
            reference = f"PD-{next_id:05d}"
            conn.execute(
                "INSERT INTO bookings (id, reference, court_id, customer_name, phone,"
                " booking_date, start_hour, end_hour, price, notes, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (next_id, reference, court["id"], data["customer_name"], data["phone"],
                 data["booking_date"], data["start_hour"], data["end_hour"], price,
                 data["notes"], stamp, stamp))
            activity.log(conn, "booking_created", "booking", next_id,
                         f"{reference}: {court['name']} {data['booking_date']} "
                         f"{data['start_hour']:02d}:00-{data['end_hour']:02d}:00, "
                         f"{pricing.format_sar(price)}", now)
    except sqlite3.IntegrityError as exc:
        # The database trigger caught an overlap created by a concurrent request.
        raise ConflictError("This time slot was just reserved by another booking. "
                            "Choose another time or court.") from exc
    return get_booking(conn, next_id)


def starts_at(booking):
    return datetime.fromisoformat(booking["booking_date"]).replace(hour=booking["start_hour"])


def ensure_modifiable(booking, now, action):
    """Only confirmed bookings that have not started may be edited or cancelled."""
    if booking["status"] != "confirmed":
        raise ValidationError(f"Booking {booking['reference']} is already cancelled.")
    if starts_at(booking) <= now:
        raise ValidationError(f"Booking {booking['reference']} has already started "
                              f"and cannot be {action}.")


def update_booking(conn, booking_id, form, now=None):
    """Edit a confirmed booking.

    If a paid booking's price changes, the original simulated payment is
    refunded and the booking becomes unpaid so the new amount can be paid.
    """
    now = activity.current_time(now)
    data = validation.validate_booking(form, now)
    court = require_active_court(conn, data["court_id"])
    price, _ = pricing.calculate_price(court["offpeak_rate"], court["peak_rate"],
                                       data["start_hour"], data["duration"])
    try:
        with transaction(conn):
            booking = get_booking(conn, booking_id)
            ensure_modifiable(booking, now, "edited")
            conflicts = find_conflicts(conn, court["id"], data["booking_date"],
                                       data["start_hour"], data["end_hour"], booking_id)
            if conflicts:
                raise _conflict_error(conflicts)
            payment_status = booking["payment_status"]
            if payment_status == "paid" and price != booking["price"]:
                payments.refund_captured_payment(conn, booking_id, now,
                                                 "price changed after edit")
                payment_status = "unpaid"
            conn.execute(
                "UPDATE bookings SET court_id = ?, customer_name = ?, phone = ?,"
                " booking_date = ?, start_hour = ?, end_hour = ?, price = ?, notes = ?,"
                " payment_status = ?, updated_at = ? WHERE id = ?",
                (court["id"], data["customer_name"], data["phone"], data["booking_date"],
                 data["start_hour"], data["end_hour"], price, data["notes"],
                 payment_status, activity.timestamp(now), booking_id))
            activity.log(conn, "booking_updated", "booking", booking_id,
                         f"{booking['reference']}: now {court['name']} {data['booking_date']} "
                         f"{data['start_hour']:02d}:00-{data['end_hour']:02d}:00, "
                         f"{pricing.format_sar(price)}", now)
    except sqlite3.IntegrityError as exc:
        raise ConflictError("This time slot was just reserved by another booking.") from exc
    return get_booking(conn, booking_id)


def cancel_booking(conn, booking_id, now=None):
    """Cancel a booking, release its slot and refund any captured payment."""
    now = activity.current_time(now)
    with transaction(conn):
        booking = get_booking(conn, booking_id)
        ensure_modifiable(booking, now, "cancelled")
        refund = None
        payment_status = booking["payment_status"]
        if payment_status == "paid":
            refund = payments.refund_captured_payment(conn, booking_id, now,
                                                      "booking cancelled")
            payment_status = "refunded"
        stamp = activity.timestamp(now)
        conn.execute(
            "UPDATE bookings SET status = 'cancelled', payment_status = ?,"
            " cancelled_at = ?, updated_at = ? WHERE id = ?",
            (payment_status, stamp, stamp, booking_id))
        detail = f"{booking['reference']}: slot released"
        if refund:
            detail += f", {pricing.format_sar(refund['amount'])} refunded"
        activity.log(conn, "booking_cancelled", "booking", booking_id, detail, now)
    return get_booking(conn, booking_id)


def search_bookings(conn, filters, limit=300):
    """Return bookings matching validated filters, newest play date first."""
    clauses, params = [], []
    if filters.get("q"):
        like = f"%{filters['q']}%"
        clauses.append("(b.reference LIKE ? OR b.customer_name LIKE ? OR b.phone LIKE ?)")
        params += [like, like, like]
    for key, column in (("status", "b.status"), ("payment", "b.payment_status"),
                        ("court", "b.court_id")):
        if filters.get(key):
            clauses.append(f"{column} = ?")
            params.append(filters[key])
    if filters.get("date_from"):
        clauses.append("b.booking_date >= ?")
        params.append(filters["date_from"])
    if filters.get("date_to"):
        clauses.append("b.booking_date <= ?")
        params.append(filters["date_to"])
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    sql = (BOOKING_SELECT + where +
           " ORDER BY b.booking_date DESC, b.start_hour DESC, b.id DESC LIMIT ?")
    return conn.execute(sql, params + [limit]).fetchall()


def slot_state(court, hour, booked, booking_date, now):
    """Classify one court-hour cell for the availability grid."""
    if court["status"] != "active":
        return "maintenance"
    if hour in booked:
        return "booked"
    if datetime.fromisoformat(booking_date).replace(hour=hour) <= now:
        return "past"
    return "available"


def availability(conn, booking_date, now=None):
    """Return the hour-by-hour availability grid for every court on a date."""
    now = activity.current_time(now)
    rows = conn.execute(
        "SELECT court_id, reference, start_hour, end_hour FROM bookings"
        " WHERE booking_date = ? AND status = 'confirmed'", (booking_date,)).fetchall()
    grid = []
    for court in list_courts(conn):
        booked = {}
        for row in rows:
            if row["court_id"] == court["id"]:
                for hour in range(row["start_hour"], row["end_hour"]):
                    booked[hour] = row["reference"]
        slots = [{"hour": hour,
                  "state": slot_state(court, hour, booked, booking_date, now),
                  "reference": booked.get(hour, ""),
                  "peak": pricing.is_peak(hour)}
                 for hour in range(config.OPEN_HOUR, config.CLOSE_HOUR)]
        free = sum(1 for slot in slots if slot["state"] == "available")
        grid.append({"court": court, "slots": slots, "free": free})
    return grid
