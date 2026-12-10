"""Reports and analytics page and CSV export."""


from .. import activity, analytics, pricing
from . import charts
from .layout import card, esc, kpi, page, sar, table
from .pages import activity_list


def _period_kpis(s):
    return "".join((
        kpi("Bookings", s["total"], "By play date in range"),
        kpi("Confirmed", s["confirmed"], f"{s['booked_hours']} court-hours"),
        kpi("Cancelled", s["cancelled"], f"Rate {s['cancellation_rate']}%"),
        kpi("Booked revenue", pricing.format_sar(s["booked_revenue"]), "Confirmed bookings"),
        kpi("Gross collected", pricing.format_sar(s["gross_collected"]), "By transaction date"),
        kpi("Refunded", pricing.format_sar(s["refunded_amount"]), "By transaction date"),
        kpi("Net collected", pricing.format_sar(s["net_collected"]), "Gross minus refunds", "accent"),
        kpi("Outstanding", pricing.format_sar(s["outstanding"]), "Unpaid confirmed bookings"),
    ))


def _trend_charts(conn, start, end):
    tick = max(1, ((end - start).days + 1) // 10)
    trend = analytics.booking_trend(conn, start, end)
    bookings_chart = charts.bar_chart(
        "Bookings per play date", [d["day"][5:] for d in trend],
        [("Confirmed", [d["confirmed"] for d in trend], charts.PRIMARY),
         ("Cancelled", [d["cancelled"] for d in trend], charts.SECONDARY)], tick_every=tick)
    rev = analytics.revenue_trend(conn, start, end)
    revenue_chart = charts.bar_chart(
        "Simulated collections and refunds per day (SAR)", [d["day"][5:] for d in rev],
        [("Collected", [d["collected"] for d in rev], charts.PRIMARY),
         ("Refunded", [d["refunded"] for d in rev], charts.SECONDARY)],
        value_format=lambda v: f"{v:,}", tick_every=tick)
    return bookings_chart, revenue_chart


def _utilisation_section(conn, start, end):
    util = analytics.court_utilization(conn, start, end)
    rows = [[esc(u["name"]), esc(u["surface"]), esc(u["status"].title()), str(u["bookings"]),
             str(u["hours"]), str(u["capacity"]), f"{u['utilization']}%", sar(u["revenue"])]
            for u in util]
    items = [{"name": u["name"], "utilization": u["utilization"]}
             for u in util if u["status"] == "active"]
    return (charts.hbar_list(items, "utilization", "name", 100, "%")
            + table(["Court", "Surface", "Status", "Bookings", "Hours", "Capacity (h)",
                     "Utilisation", "Value"], rows))


def _demand_chart(conn, start, end):
    demand = analytics.hourly_demand(conn, start, end)
    return charts.bar_chart(
        "Booked court-hours by hour of day", [f"{d['hour']:02d}" for d in demand],
        [("Booked hours", [d["count"] for d in demand], charts.PRIMARY)])


AUDIT_BADGES = {True: "<span class='badge badge-ok'>Pass</span>",
                False: "<span class='badge badge-bad'>Fail</span>"}


def _audit_table(conn):
    audit = analytics.integrity_audit(conn)
    rows = [[esc(name.replace("_", " ").capitalize()), str(value), AUDIT_BADGES[value == 0]]
            for name, value in audit.items() if name != "passed"]
    return table(["Check", "Violations", "Result"], rows)


def reports_page(conn, start, end, notice=None):
    kpis = _period_kpis(analytics.summary(conn, start, end))
    days = (end - start).days + 1
    bookings_chart, revenue_chart = _trend_charts(conn, start, end)
    query = f"from={start.isoformat()}&amp;to={end.isoformat()}"
    body = f"""
<form class="filters" method="get" action="/reports">
  <label>From <input type="date" name="from" value="{start.isoformat()}"></label>
  <label>To <input type="date" name="to" value="{end.isoformat()}"></label>
  <button class="btn btn-primary" type="submit">Apply</button>
  <a class="btn btn-link" href="/reports">Default period</a>
</form>
<nav class="toolbar" aria-label="CSV exports for this period">
  <span class="hint">Export this period as CSV:</span>
  <a class="btn btn-secondary" href="/reports/bookings.csv?{query}">Bookings</a>
  <a class="btn btn-secondary" href="/payments/export.csv?{query}">Payments and refunds</a>
  <a class="btn btn-secondary" href="/payments/export.csv?kind=refund&amp;{query}">Refunds only</a>
  <a class="btn btn-secondary" href="/reports/utilisation.csv?{query}">Court utilisation</a>
</nav>
<section class="kpi-grid kpi-4" aria-label="Indicators for the period">{kpis}</section>
<div class="grid-2">
{card("Booking trend", bookings_chart)}
{card("Revenue trend", revenue_chart)}
</div>
<div class="grid-2">
{card("Court utilisation", _utilisation_section(conn, start, end))}
{card("Demand by hour", "<p class='hint'>Shows which hours are busiest; peak pricing starts at 17:00.</p>" + _demand_chart(conn, start, end))}
</div>
<div class="grid-2">
{card("Data integrity audit", "<p class='hint'>Invariants checked against all records. Every value must be 0.</p>" + _audit_table(conn))}
<section class="card" id="activity"><div class="card-head"><h2>Activity log</h2></div>{activity_list(activity.recent(conn, 40))}</section>
</div>
"""
    return page("Reports & Analytics", "reports", body, notice,
                f"Period {start.isoformat()} to {end.isoformat()} ({days} days).")
