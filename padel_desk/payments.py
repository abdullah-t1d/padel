"""Simulated payments and refunds.

No payment gateway is contacted and no card or bank details are collected.
A payment is a ledger record; a refund is a second record that reverses it.
"""

import sqlite3

from . import activity, config, pricing, validation
from .db import transaction
from .errors import NotFoundError, PaymentError


def _next_reference(conn):
    next_id = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM transactions").fetchone()[0]
    return next_id, f"TX-{next_id:06d}"


def process_payment(conn, booking_id, method, idempotency_key=None, now=None):
    """Record a simulated payment for the full price of a confirmed booking.

    Duplicate payments are prevented in three ways: the booking must still
    be unpaid inside a write-locked transaction, a repeated form submission
    with the same idempotency key returns the original transaction, and a
    partial unique index allows only one captured payment per booking.
    """
    now = activity.current_time(now)
    method = validation.clean_payment_method(method)
    try:
        with transaction(conn):
            if idempotency_key:
                previous = conn.execute(
                    "SELECT * FROM transactions WHERE idempotency_key = ?",
                    (idempotency_key,)).fetchone()
                if previous is not None:
                    return get_transaction(conn, previous["id"])
            booking = conn.execute("SELECT * FROM bookings WHERE id = ?",
                                   (booking_id,)).fetchone()
            if booking is None:
                raise NotFoundError("Booking not found.")
            if booking["status"] != "confirmed":
                raise PaymentError("A cancelled booking cannot be paid.")
            if booking["payment_status"] == "paid":
                raise PaymentError(f"Booking {booking['reference']} has already been paid.")
            txn_id, reference = _next_reference(conn)
            conn.execute(
                "INSERT INTO transactions (id, reference, booking_id, kind, method, amount,"
                " status, idempotency_key, created_at)"
                " VALUES (?, ?, ?, 'payment', ?, ?, 'captured', ?, ?)",
                (txn_id, reference, booking_id, method, booking["price"],
                 idempotency_key, activity.timestamp(now)))
            conn.execute("UPDATE bookings SET payment_status = 'paid', updated_at = ?"
                         " WHERE id = ?", (activity.timestamp(now), booking_id))
            activity.log(conn, "payment_captured", "transaction", txn_id,
                         f"{reference}: {pricing.format_sar(booking['price'])} for "
                         f"{booking['reference']} via {config.PAYMENT_METHODS[method]}", now)
    except sqlite3.IntegrityError as exc:
        raise PaymentError("This booking already has a payment. "
                           "Duplicate payment was blocked.") from exc
    return get_transaction(conn, txn_id)


def refund_captured_payment(conn, booking_id, now, reason):
    """Reverse the captured payment of a booking.

    Must be called inside an open transaction. Returns the refund row, or
    None when the booking has no captured payment.
    """
    payment = conn.execute(
        "SELECT * FROM transactions WHERE booking_id = ? AND kind = 'payment'"
        " AND status = 'captured'", (booking_id,)).fetchone()
    if payment is None:
        return None
    txn_id, reference = _next_reference(conn)
    conn.execute(
        "INSERT INTO transactions (id, reference, booking_id, kind, method, amount,"
        " status, related_id, created_at)"
        " VALUES (?, ?, ?, 'refund', ?, ?, 'completed', ?, ?)",
        (txn_id, reference, booking_id, payment["method"], payment["amount"],
         payment["id"], activity.timestamp(now)))
    conn.execute("UPDATE transactions SET status = 'refunded' WHERE id = ?", (payment["id"],))
    activity.log(conn, "payment_refunded", "transaction", txn_id,
                 f"{reference}: {pricing.format_sar(payment['amount'])} refunded for "
                 f"{payment['reference']} ({reason})", now)
    return get_transaction(conn, txn_id)


def get_transaction(conn, txn_id):
    row = conn.execute(
        "SELECT t.*, b.reference AS booking_reference, b.customer_name"
        " FROM transactions t JOIN bookings b ON b.id = t.booking_id"
        " WHERE t.id = ?", (txn_id,)).fetchone()
    if row is None:
        raise NotFoundError("Transaction not found.")
    return row


def list_transactions(conn, kind="", start=None, end=None, limit=300):
    clauses, params = [], []
    if kind in ("payment", "refund"):
        clauses.append("t.kind = ?")
        params.append(kind)
    if start:
        clauses.append("date(t.created_at) >= ?")
        params.append(start)
    if end:
        clauses.append("date(t.created_at) <= ?")
        params.append(end)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return conn.execute(
        "SELECT t.*, b.reference AS booking_reference, b.customer_name"
        " FROM transactions t JOIN bookings b ON b.id = t.booking_id" + where +
        " ORDER BY t.id DESC LIMIT ?", params + [limit]).fetchall()
