"""Statistics computed directly from database records.

Nothing here is cached or hard-coded: every figure is recalculated from the
bookings and transactions tables on each request.

Financial definitions
---------------------
booked revenue   sum of prices of confirmed (not cancelled) bookings
gross collected  sum of all simulated payments ever captured
refunded         sum of all simulated refunds
net collected    gross collected - refunded
outstanding      sum of prices of confirmed bookings that are still unpaid
"""

from datetime import timedelta

from . import config


def _range_clause(column, start, end):
    clauses, params = [], []
    if start:
        clauses.append(f"{column} >= ?")
        params.append(str(start))
    if end:
        clauses.append(f"{column} <= ?")
        params.append(str(end))
    return (" AND ".join(clauses) or "1 = 1"), params


def summary(conn, start=None, end=None):
    """Key performance indicators, optionally limited to a date range.

    Bookings are filtered by play date; transactions by transaction date.
    """
    where, params = _range_clause("booking_date", start, end)
    row = conn.execute(
        "SELECT COUNT(*) AS total,"
        " SUM(status = 'confirmed') AS confirmed,"
        " SUM(status = 'cancelled') AS cancelled,"
        " SUM(status = 'confirmed' AND payment_status = 'paid') AS paid,"
        " SUM(status = 'confirmed' AND payment_status = 'unpaid') AS unpaid,"
        " SUM(payment_status = 'refunded') AS refunded_bookings,"
        " SUM(CASE WHEN status = 'confirmed' THEN price ELSE 0 END) AS booked_revenue,"
        " SUM(CASE WHEN status = 'confirmed' AND payment_status = 'unpaid'"
        "     THEN price ELSE 0 END) AS outstanding,"
        " SUM(CASE WHEN status = 'confirmed' THEN end_hour - start_hour ELSE 0 END)"
        "     AS booked_hours"
        f" FROM bookings WHERE {where}", params).fetchone()
    stats = {key: (row[key] or 0) for key in row.keys()}

    t_where, t_params = _range_clause("date(created_at)", start, end)
    money = conn.execute(
        "SELECT SUM(CASE WHEN kind = 'payment' THEN amount ELSE 0 END) AS gross,"
        " SUM(CASE WHEN kind = 'refund' THEN amount ELSE 0 END) AS refunded,"
        " SUM(kind = 'payment') AS payment_count, SUM(kind = 'refund') AS refund_count"
        f" FROM transactions WHERE {t_where}", t_params).fetchone()
    stats["gross_collected"] = money["gross"] or 0
    stats["refunded_amount"] = money["refunded"] or 0
    stats["payment_count"] = money["payment_count"] or 0
    stats["refund_count"] = money["refund_count"] or 0
    stats["net_collected"] = stats["gross_collected"] - stats["refunded_amount"]
    stats["cancellation_rate"] = (round(100 * stats["cancelled"] / stats["total"], 1)
                                  if stats["total"] else 0.0)
    courts = conn.execute(
        "SELECT SUM(status = 'active') AS active, COUNT(*) AS total FROM courts").fetchone()
    stats["available_courts"] = courts["active"] or 0
    stats["total_courts"] = courts["total"]
    return stats


def _days(start, end):
    day = start
    while day <= end:
        yield day
        day += timedelta(days=1)


def booking_trend(conn, start, end):
    """Bookings per play date: confirmed and cancelled counts and value."""
    rows = conn.execute(
        "SELECT booking_date AS day, SUM(status = 'confirmed') AS confirmed,"
        " SUM(status = 'cancelled') AS cancelled,"
        " SUM(CASE WHEN status = 'confirmed' THEN price ELSE 0 END) AS revenue"
        " FROM bookings WHERE booking_date BETWEEN ? AND ? GROUP BY booking_date",
        (start.isoformat(), end.isoformat())).fetchall()
    by_day = {row["day"]: row for row in rows}
    series = []
    for day in _days(start, end):
        row = by_day.get(day.isoformat())
        series.append({"day": day.isoformat(),
                       "confirmed": row["confirmed"] if row else 0,
                       "cancelled": row["cancelled"] if row else 0,
                       "revenue": row["revenue"] if row else 0})
    return series


def revenue_trend(conn, start, end):
    """Simulated money movements per transaction date."""
    rows = conn.execute(
        "SELECT date(created_at) AS day,"
        " SUM(CASE WHEN kind = 'payment' THEN amount ELSE 0 END) AS collected,"
        " SUM(CASE WHEN kind = 'refund' THEN amount ELSE 0 END) AS refunded"
        " FROM transactions WHERE date(created_at) BETWEEN ? AND ?"
        " GROUP BY date(created_at)", (start.isoformat(), end.isoformat())).fetchall()
    by_day = {row["day"]: row for row in rows}
    series = []
    for day in _days(start, end):
        row = by_day.get(day.isoformat())
        collected = row["collected"] if row else 0
        refunded = row["refunded"] if row else 0
        series.append({"day": day.isoformat(), "collected": collected,
                       "refunded": refunded, "net": collected - refunded})
    return series


def court_utilization(conn, start, end):
    """Booked hours as a share of opening hours for each court in the range."""
    days = (end - start).days + 1
    rows = conn.execute(
        "SELECT c.id, c.name, c.surface, c.status,"
        " COUNT(b.id) AS bookings,"
        " COALESCE(SUM(b.end_hour - b.start_hour), 0) AS hours,"
        " COALESCE(SUM(b.price), 0) AS revenue"
        " FROM courts c LEFT JOIN bookings b ON b.court_id = c.id"
        "   AND b.status = 'confirmed' AND b.booking_date BETWEEN ? AND ?"
        " GROUP BY c.id ORDER BY c.id", (start.isoformat(), end.isoformat())).fetchall()
    result = []
    for row in rows:
        capacity = days * config.HOURS_PER_DAY if row["status"] == "active" else 0
        rate = round(100 * row["hours"] / capacity, 1) if capacity else 0.0
        result.append({**dict(row), "capacity": capacity, "utilization": rate})
    return result


def popular_courts(conn, start, end, limit=5):
    rows = court_utilization(conn, start, end)
    ranked = sorted(rows, key=lambda r: (-r["bookings"], -r["revenue"], r["id"]))
    return [row for row in ranked if row["bookings"] > 0][:limit]


def hourly_demand(conn, start, end):
    """Number of booked court-hours that fall in each opening hour."""
    rows = conn.execute(
        "SELECT start_hour, end_hour FROM bookings WHERE status = 'confirmed'"
        " AND booking_date BETWEEN ? AND ?", (start.isoformat(), end.isoformat())).fetchall()
    counts = {hour: 0 for hour in range(config.OPEN_HOUR, config.CLOSE_HOUR)}
    for row in rows:
        for hour in range(row["start_hour"], row["end_hour"]):
            counts[hour] += 1
    return [{"hour": hour, "count": count} for hour, count in counts.items()]


INTEGRITY_QUERIES = {
    "overlapping_booking_pairs":
        "SELECT COUNT(*) FROM bookings a JOIN bookings b ON a.id < b.id"
        " AND a.court_id = b.court_id AND a.booking_date = b.booking_date"
        " AND a.status = 'confirmed' AND b.status = 'confirmed'"
        " AND a.start_hour < b.end_hour AND b.start_hour < a.end_hour",
    "bookings_with_duplicate_payments":
        "SELECT COUNT(*) FROM (SELECT booking_id FROM transactions"
        " WHERE kind = 'payment' AND status = 'captured'"
        " GROUP BY booking_id HAVING COUNT(*) > 1)",
    "paid_bookings_without_payment":
        "SELECT COUNT(*) FROM bookings b WHERE b.payment_status = 'paid'"
        " AND NOT EXISTS (SELECT 1 FROM transactions t WHERE t.booking_id = b.id"
        " AND t.kind = 'payment' AND t.status = 'captured' AND t.amount = b.price)",
    "cancelled_bookings_not_refunded":
        "SELECT COUNT(*) FROM bookings b WHERE b.status = 'cancelled'"
        " AND EXISTS (SELECT 1 FROM transactions t WHERE t.booking_id = b.id"
        " AND t.kind = 'payment' AND t.status = 'captured')",
    "refunds_not_matching_payment":
        "SELECT COUNT(*) FROM transactions r JOIN transactions p ON p.id = r.related_id"
        " WHERE r.kind = 'refund' AND (p.amount <> r.amount OR p.status <> 'refunded')",
}


def integrity_audit(conn):
    """Check booking and payment invariants; every count should be zero.

    ``ledger_difference`` compares the net collected amount with the value of
    confirmed paid bookings. Each confirmed paid booking holds exactly one
    captured payment and every other payment has been refunded, so the two
    totals must be equal.
    """
    result = {name: conn.execute(sql).fetchone()[0] for name, sql in INTEGRITY_QUERIES.items()}
    totals = summary(conn)
    paid_value = conn.execute(
        "SELECT COALESCE(SUM(price), 0) FROM bookings"
        " WHERE status = 'confirmed' AND payment_status = 'paid'").fetchone()[0]
    result["ledger_difference"] = totals["net_collected"] - paid_value
    result["passed"] = all(value == 0 for value in result.values())
    return result
