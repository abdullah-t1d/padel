"""CSV exports of operational data: bookings, payments, refunds, court utilisation.

Every export is generated from the live database for a validated date range,
so the files always match what the pages show. Text cells that a spreadsheet
could interpret as a formula are neutralised (CSV injection protection).
"""

import csv
import io

from .. import analytics, config, payments

BOOKING_COLUMNS = ["reference", "court", "surface", "date", "start", "end", "hours",
                   "customer", "phone", "price_sar", "status", "payment_status",
                   "created_at", "updated_at"]
TRANSACTION_COLUMNS = ["reference", "type", "booking_reference", "customer", "method",
                       "amount_sar", "ledger_effect_sar", "status", "related_transaction",
                       "created_at"]
UTILISATION_COLUMNS = ["court", "surface", "status", "bookings", "booked_hours",
                       "capacity_hours", "utilisation_percent", "booked_value_sar",
                       "period_start", "period_end"]


def safe_cell(value):
    """Prevent spreadsheet formula injection in exported text cells.

    Only text is neutralised; numbers such as a refund's -220 stay numeric.
    """
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@"):
        return "'" + value
    return value


def to_csv(header, rows):
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow([safe_cell("" if value is None else value) for value in row])
    return buffer.getvalue()


def bookings_csv(conn, start, end):
    """All bookings (any status) whose play date lies in the range."""
    rows = conn.execute(
        "SELECT b.reference, c.name, c.surface, b.booking_date,"
        " printf('%02d:00', b.start_hour), printf('%02d:00', b.end_hour),"
        " b.end_hour - b.start_hour, b.customer_name, b.phone, b.price, b.status,"
        " b.payment_status, b.created_at, b.updated_at"
        " FROM bookings b JOIN courts c ON c.id = b.court_id"
        " WHERE b.booking_date BETWEEN ? AND ? ORDER BY b.booking_date, b.start_hour, c.id",
        (start.isoformat(), end.isoformat())).fetchall()
    return to_csv(BOOKING_COLUMNS, rows)


def transactions_csv(conn, kind, start=None, end=None):
    """Simulated payments and/or refunds (kind '' = both), optionally by creation date."""
    txns = payments.list_transactions(conn, kind, start and start.isoformat(),
                                      end and end.isoformat(), limit=-1)
    related = {row["id"]: row["reference"] for row in conn.execute(
        "SELECT id, reference FROM transactions")}
    rows = [[t["reference"], t["kind"], t["booking_reference"], t["customer_name"],
             config.PAYMENT_METHODS.get(t["method"], t["method"]), t["amount"],
             t["amount"] if t["kind"] == "payment" else -t["amount"], t["status"],
             related.get(t["related_id"], ""), t["created_at"]]
            for t in reversed(txns)]  # oldest first reads naturally in a spreadsheet
    return to_csv(TRANSACTION_COLUMNS, rows)


def utilisation_csv(conn, start, end):
    rows = [[u["name"], u["surface"], u["status"], u["bookings"], u["hours"], u["capacity"],
             u["utilization"], u["revenue"], start.isoformat(), end.isoformat()]
            for u in analytics.court_utilization(conn, start, end)]
    return to_csv(UTILISATION_COLUMNS, rows)
