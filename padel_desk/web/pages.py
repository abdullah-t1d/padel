"""HTML pages for day-to-day operations."""

import uuid
from datetime import timedelta

from .. import activity, analytics, config, payments, pricing
from . import charts
from .layout import (badge, card, described_by, duration_choices, empty_state, esc,
                     field_error, hour_choices, hour_label, kpi, options, page, sar, table)

ACTION_LABELS = {
    "booking_created": "Booking created",
    "booking_updated": "Booking edited",
    "booking_cancelled": "Booking cancelled",
    "payment_captured": "Payment captured",
    "payment_refunded": "Payment refunded",
}


def time_range(row):
    return f"{hour_label(row['start_hour'])}&ndash;{hour_label(row['end_hour'])}"


def booking_link(row, ref_key="reference", id_key="id"):
    return f"<a href='/bookings/{row[id_key]}' class='ref'>{esc(row[ref_key])}</a>"


def activity_list(rows):
    if not rows:
        return empty_state("No activity has been recorded yet.")
    items = "".join(
        f"<li><span class='act-dot act-{esc(r['action'])}' aria-hidden='true'></span>"
        f"<div><strong>{esc(ACTION_LABELS.get(r['action'], r['action']))}</strong>"
        f"<p>{esc(r['details'])}</p><time>{esc(r['created_at'])}</time></div></li>"
        for r in rows)
    return f"<ul class='activity'>{items}</ul>"


def transactions_table(rows, empty="No simulated transactions yet."):
    body = [[esc(r["reference"]), badge(r["kind"]),
             f"<a href='/bookings/{r['booking_id']}' class='ref'>{esc(r['booking_reference'])}</a>",
             esc(r["customer_name"]), esc(config.PAYMENT_METHODS.get(r["method"], r["method"])),
             f"<span class='num'>{'&minus;' if r['kind'] == 'refund' else ''}{sar(r['amount'])}</span>",
             badge(r["status"]), esc(r["created_at"])] for r in rows]
    return table(["Reference", "Type", "Booking", "Customer", "Method", "Amount", "Status",
                  "Date and time"], body, empty)


# --------------------------------------------------------------------------- dashboard

def _dashboard_kpis(s):
    bookings_row = "".join((
        kpi("Total bookings", s["total"], "All records"),
        kpi("Confirmed", s["confirmed"], "Active reservations"),
        kpi("Paid", s["paid"], "Confirmed and paid"),
        kpi("Unpaid", s["unpaid"], "Awaiting payment", "warn" if s["unpaid"] else ""),
        kpi("Cancelled", s["cancelled"], f"Cancellation rate {s['cancellation_rate']}%"),
        kpi("Available courts", f"{s['available_courts']} of {s['total_courts']}",
            "Others under maintenance"),
    ))
    money_row = "".join((
        kpi("Booked revenue", pricing.format_sar(s["booked_revenue"]), "Confirmed bookings"),
        kpi("Gross collected", pricing.format_sar(s["gross_collected"]),
            f"{s['payment_count']} simulated payments"),
        kpi("Refunded", pricing.format_sar(s["refunded_amount"]),
            f"{s['refund_count']} simulated refunds"),
        kpi("Net collected", pricing.format_sar(s["net_collected"]), "Gross minus refunds",
            "accent"),
        kpi("Outstanding", pricing.format_sar(s["outstanding"]), "Confirmed but unpaid"),
        kpi("Cancellation rate", f"{s['cancellation_rate']}%",
            f"{s['cancelled']} of {s['total']} bookings"),
    ))
    return bookings_row, money_row


def _dashboard_charts(conn, today):
    trend = analytics.booking_trend(conn, today - timedelta(days=13), today + timedelta(days=7))
    booking_chart = charts.bar_chart(
        "Confirmed bookings per play date", [d["day"][5:] for d in trend],
        [("Confirmed bookings", [d["confirmed"] for d in trend], charts.PRIMARY)], tick_every=3)
    rev = analytics.revenue_trend(conn, today - timedelta(days=20), today)
    revenue_chart = charts.bar_chart(
        "Simulated money collected and refunded per day", [d["day"][5:] for d in rev],
        [("Collected", [d["collected"] for d in rev], charts.PRIMARY),
         ("Refunded", [d["refunded"] for d in rev], charts.SECONDARY)],
        value_format=lambda v: f"{v:,}", tick_every=3)
    return booking_chart, revenue_chart


def court_label(court):
    return court["name"] if court["status"] == "active" else f"{court['name']} (maintenance)"


def _dashboard_tables(conn, today, recent_bookings):
    util = analytics.court_utilization(conn, today - timedelta(days=13), today)
    util_items = [{"name": court_label(u), "utilization": u["utilization"]} for u in util]
    popular = analytics.popular_courts(conn, today - timedelta(days=29), today + timedelta(days=30))
    popular_rows = [[esc(p["name"]), esc(p["surface"]), str(p["bookings"]), str(p["hours"]),
                     sar(p["revenue"])] for p in popular]
    upcoming = [[booking_link(r), esc(r["customer_name"]), esc(r["court_name"]),
                 esc(r["booking_date"]), time_range(r), sar(r["price"]),
                 badge(r["payment_status"])] for r in recent_bookings]
    return (charts.hbar_list(util_items, "utilization", "name", 100, "%"),
            table(["Court", "Surface", "Bookings", "Hours", "Value"], popular_rows,
                  "No confirmed bookings yet."),
            table(["Booking", "Customer", "Court", "Date", "Time", "Price", "Payment"], upcoming,
                  "No upcoming bookings."))


def dashboard(conn, today, recent_bookings, notice=None):
    kpis, money = _dashboard_kpis(analytics.summary(conn))
    booking_chart, revenue_chart = _dashboard_charts(conn, today)
    util_html, popular_html, upcoming_html = _dashboard_tables(conn, today, recent_bookings)
    body = f"""
<div class="toolbar"><a class="btn btn-primary" href="/bookings/new">New booking</a>
<a class="btn btn-secondary" href="/courts">Check availability</a></div>
<section aria-label="Booking indicators" class="kpi-grid">{kpis}</section>
<section aria-label="Financial indicators" class="kpi-grid">{money}</section>
<div class="grid-2">
{card("Booking trend", "<p class='hint'>Last 14 days and the next 7 days, by play date.</p>" + booking_chart)}
{card("Revenue trend", "<p class='hint'>Last 21 days, by transaction date (SAR).</p>" + revenue_chart)}
</div>
<div class="grid-2">
{card("Court utilisation", "<p class='hint'>Booked hours as a share of opening hours, last 14 days.</p>" + util_html)}
{card("Most popular courts", "<p class='hint'>Confirmed bookings, last 30 days and next 30 days.</p>" + popular_html)}
</div>
<div class="grid-2-1">
{card("Upcoming bookings", upcoming_html, "<a href='/bookings' class='link'>Manage all</a>")}
{card("Recent activity", activity_list(activity.recent(conn, 8)), "<a href='/reports#activity' class='link'>Full log</a>")}
</div>
{card("Latest transactions", transactions_table(payments.list_transactions(conn, limit=6)), "<a href='/payments' class='link'>All payments</a>")}
"""
    return page("Dashboard", "dashboard", body, notice,
                f"Live figures calculated from the database on {today.isoformat()}.")


# --------------------------------------------------------------------------- courts

def courts_page(grid, selected_date, today, notice=None):
    prev_day = (selected_date - timedelta(days=1)).isoformat()
    next_day = (selected_date + timedelta(days=1)).isoformat()
    hours = range(config.OPEN_HOUR, config.CLOSE_HOUR)
    head = "".join(f"<th scope='col' class='{'peak' if h >= config.PEAK_START_HOUR else ''}'>"
                   f"{hour_label(h)[:2]}</th>" for h in hours)
    rows = []
    for item in grid:
        court = item["court"]
        cells = []
        for slot in item["slots"]:
            label = f"{court['name']} {hour_label(slot['hour'])}"
            if slot["state"] == "available":
                href = (f"/bookings/new?court={court['id']}&amp;date={selected_date.isoformat()}"
                        f"&amp;start={slot['hour']}")
                cells.append(f"<td class='slot available'><a href='{href}' "
                             f"aria-label='Book {esc(label)}' title='Available: book {esc(label)}'>"
                             f"<span class='sr-only'>Available</span></a></td>")
            else:
                tip = {"booked": f"Reserved ({slot['reference']})", "past": "Time has passed",
                       "maintenance": "Under maintenance"}[slot["state"]]
                cells.append(f"<td class='slot {slot['state']}' title='{esc(label)}: {esc(tip)}'>"
                             f"<span class='sr-only'>{esc(tip)}</span></td>")
        rates = (f"{pricing.format_sar(court['offpeak_rate'])} / "
                 f"{pricing.format_sar(court['peak_rate'])} peak")
        rows.append(f"<tr><th scope='row'><span class='court-name'>{esc(court['name'])}</span>"
                    f"<small>{esc(court['surface'])} &middot; {esc(rates)}</small>"
                    f"<small>{badge(court['status'])} {item['free']} free hours</small></th>"
                    f"{''.join(cells)}</tr>")
    total_free = sum(item["free"] for item in grid)
    body = f"""
<form class="filters" method="get" action="/courts">
  <a class="btn btn-secondary" href="/courts?date={prev_day}" aria-label="Previous day">&larr;</a>
  <label>Date <input type="date" name="date" value="{selected_date.isoformat()}"></label>
  <button class="btn btn-secondary" type="submit">Show</button>
  <a class="btn btn-secondary" href="/courts?date={next_day}" aria-label="Next day">&rarr;</a>
  <a class="btn btn-link" href="/courts?date={today.isoformat()}">Today</a>
</form>
<ul class="legend slot-legend">
  <li><span class="swatch slot available"></span>Available (select to book)</li>
  <li><span class="swatch slot booked"></span>Reserved</li>
  <li><span class="swatch slot past"></span>Past</li>
  <li><span class="swatch slot maintenance"></span>Maintenance</li>
  <li><span class="peak-key">Bold hours</span> are peak (from {config.PEAK_START_HOUR}:00)</li>
</ul>
{card(f"Availability on {selected_date.strftime('%A %d %B %Y')}",
      f"<p class='hint'>{total_free} court-hours available. Each cell is one hour.</p>"
      f"<div class='table-wrap'><table class='availability'><thead><tr><th scope='col'>Court</th>{head}</tr></thead>"
      f"<tbody>{''.join(rows)}</tbody></table></div>")}
"""
    return page("Available Courts", "courts", body, notice,
                "Hour-by-hour availability. Cancelled bookings release their slots immediately.")


# --------------------------------------------------------------------------- booking form

def _court_options(active_courts):
    return [(c["id"], f"{c['name']} - {c['surface']} ({pricing.format_sar(c['offpeak_rate'])}"
                      f"/h, peak {pricing.format_sar(c['peak_rate'])}/h)") for c in active_courts]


def _paid_edit_warning(booking):
    if booking is None or booking["payment_status"] != "paid":
        return ""
    return ("<div class='notice notice-info'>This booking is paid. If the edit changes "
            "the price, the simulated payment is refunded automatically and the "
            "booking becomes unpaid.</div>")


def _form_labels(booking):
    """Texts and links that differ between the 'new' and 'edit' forms."""
    if booking is None:
        return {"action": "/bookings", "submit": "Confirm booking", "back": "/courts",
                "title": "New Booking", "nav": "new"}
    return {"action": f"/bookings/{booking['id']}/edit", "submit": "Save changes",
            "back": f"/bookings/{booking['id']}", "title": f"Edit booking {booking['reference']}",
            "nav": "bookings"}


def _pricing_card(active_courts):
    rate_rows = "".join(f"<tr><td>{esc(c['name'])}</td><td>{sar(c['offpeak_rate'])}</td>"
                        f"<td>{sar(c['peak_rate'])}</td></tr>" for c in active_courts)
    return card("Pricing", f"""
<p class="hint">Prices are calculated on the server per hour. Hours starting from
{config.PEAK_START_HOUR}:00 use the peak rate.</p>
<div class="table-wrap"><table><thead><tr><th>Court</th><th>Off-peak / h</th><th>Peak / h</th></tr></thead>
<tbody>{rate_rows}</tbody></table></div>
<ul class="rules"><li>Opening hours {config.OPEN_HOUR:02d}:00&ndash;24:00</li>
<li>{config.MIN_DURATION} to {config.MAX_DURATION} whole hours</li>
<li>Up to {config.MAX_DAYS_AHEAD} days ahead</li>
<li>Overlapping reservations are rejected</li></ul>""")


def booking_form(courts, values, errors, today, booking=None, notice=None):
    active_courts = [c for c in courts if c["status"] == "active"]
    labels = _form_labels(booking)
    action = labels["action"]
    court_opts = _court_options(active_courts)
    max_date = (today + timedelta(days=config.MAX_DAYS_AHEAD)).isoformat()
    warning = _paid_edit_warning(booking)
    form = f"""
<form method="post" action="{action}" class="form" novalidate data-quote>
  {warning}
  <fieldset><legend>Reservation</legend>
  <div class="form-row">
    <label for="court_id">Court</label>
    <select id="court_id" name="court_id" required{described_by(errors, "court_id")}>
      <option value="">Select a court</option>{options(court_opts, values.get("court_id", ""))}</select>
    {field_error(errors, "court_id")}
  </div>
  <div class="form-grid">
    <div class="form-row"><label for="booking_date">Date</label>
      <input id="booking_date" type="date" name="booking_date" required min="{today.isoformat()}"
        max="{max_date}" value="{esc(values.get('booking_date', ''))}"{described_by(errors, "booking_date")}>
      {field_error(errors, "booking_date")}</div>
    <div class="form-row"><label for="start_hour">Start time</label>
      <select id="start_hour" name="start_hour" required{described_by(errors, "start_hour")}>
        <option value="">Select</option>{options(hour_choices(), values.get("start_hour", ""))}</select>
      {field_error(errors, "start_hour")}</div>
    <div class="form-row"><label for="duration">Duration</label>
      <select id="duration" name="duration" required{described_by(errors, "duration")}>
        {options(duration_choices(), values.get("duration", "2"))}</select>
      {field_error(errors, "duration")}</div>
  </div></fieldset>
  <fieldset><legend>Customer</legend>
  <div class="form-grid">
    <div class="form-row"><label for="customer_name">Full name</label>
      <input id="customer_name" name="customer_name" autocomplete="name" required maxlength="{config.NAME_MAX_LENGTH}"
        value="{esc(values.get('customer_name', ''))}"{described_by(errors, "customer_name")}>
      {field_error(errors, "customer_name")}</div>
    <div class="form-row"><label for="phone">Mobile number</label>
      <input id="phone" name="phone" type="tel" autocomplete="tel" required placeholder="05XXXXXXXX"
        value="{esc(values.get('phone', ''))}"{described_by(errors, "phone")}>
      {field_error(errors, "phone")}</div>
  </div>
  <div class="form-row"><label for="notes">Notes <span class="optional">(optional)</span></label>
    <textarea id="notes" name="notes" rows="2" maxlength="{config.NOTES_MAX_LENGTH}"{described_by(errors, "notes")}>{esc(values.get('notes', ''))}</textarea>
    {field_error(errors, "notes")}</div>
  </fieldset>
  <div class="quote" aria-live="polite"><span>Estimated price</span><strong data-quote-total>&mdash;</strong>
    <small data-quote-detail>Select a court, start time and duration.</small></div>
  <div class="form-actions">
    <button class="btn btn-primary" type="submit">{labels["submit"]}</button>
    <a class="btn btn-secondary" href="{labels["back"]}">Cancel</a>
  </div>
</form>"""
    body = f"<div class='grid-2-1'>{card('', form)}{_pricing_card(active_courts)}</div>"
    return page(labels["title"], labels["nav"], body, notice,
                "All fields are validated on the server.")


# --------------------------------------------------------------------------- bookings list

def bookings_list(rows, filters, courts, notice=None):
    court_opts = [(c["id"], c["name"]) for c in courts]
    body_rows = [[booking_link(r), esc(r["customer_name"]), esc(r["phone"]), esc(r["court_name"]),
                  esc(r["booking_date"]), time_range(r), f"<span class='num'>{sar(r['price'])}</span>",
                  badge(r["status"]), badge(r["payment_status"]),
                  f"<a class='btn btn-small btn-secondary' href='/bookings/{r['id']}'>Open</a>"]
                 for r in rows]
    active = any(filters.get(k) for k in ("q", "status", "payment", "court", "date_from", "date_to"))
    body = f"""
<form class="filters" method="get" action="/bookings" role="search">
  <label>Search <input type="search" name="q" value="{esc(filters.get('q', ''))}" placeholder="Reference, name or phone"></label>
  <label>Status <select name="status"><option value="">All</option>
    {options([(s, s.title()) for s in config.BOOKING_STATUSES], filters.get("status", ""))}</select></label>
  <label>Payment <select name="payment"><option value="">All</option>
    {options([(s, s.title()) for s in config.PAYMENT_STATUSES], filters.get("payment", ""))}</select></label>
  <label>Court <select name="court"><option value="">All</option>{options(court_opts, filters.get("court") or "")}</select></label>
  <label>From <input type="date" name="date_from" value="{esc(filters.get('date_from', ''))}"></label>
  <label>To <input type="date" name="date_to" value="{esc(filters.get('date_to', ''))}"></label>
  <button class="btn btn-primary" type="submit">Apply</button>
  {"<a class='btn btn-link' href='/bookings'>Clear filters</a>" if active else ""}
</form>
{card(f"{len(rows)} booking{'s' if len(rows) != 1 else ''}",
      table(["Booking", "Customer", "Mobile", "Court", "Date", "Time", "Price", "Status",
             "Payment", ""], body_rows,
            "No bookings match these filters." if active else "No bookings yet."),
      "<a class='btn btn-primary btn-small' href='/bookings/new'>New booking</a>")}
"""
    return page("Manage Bookings", "bookings", body, notice,
                "Search, filter, edit, pay and cancel reservations.")


# --------------------------------------------------------------------------- booking detail

def _booking_facts(booking, breakdown):
    rows = "".join(f"<tr><td>{hour_label(line['hour'])}&ndash;{hour_label(line['hour'] + 1)}</td>"
                   f"<td>{RATE_TYPES[line['peak']]}</td>"
                   f"<td class='num'>{sar(line['rate'])}</td></tr>" for line in breakdown)
    facts = f"""
<dl class="facts">
  <div><dt>Status</dt><dd>{badge(booking['status'])}</dd></div>
  <div><dt>Payment</dt><dd>{badge(booking['payment_status'])}</dd></div>
  <div><dt>Court</dt><dd>{esc(booking['court_name'])} ({esc(booking['court_surface'])})</dd></div>
  <div><dt>Date</dt><dd>{esc(booking['booking_date'])}</dd></div>
  <div><dt>Time</dt><dd>{time_range(booking)}</dd></div>
  <div><dt>Customer</dt><dd>{esc(booking['customer_name'])}</dd></div>
  <div><dt>Mobile</dt><dd>{esc(booking['phone'])}</dd></div>
  <div><dt>Notes</dt><dd>{esc(booking['notes']) or '&mdash;'}</dd></div>
  <div><dt>Created</dt><dd>{esc(booking['created_at'])}</dd></div>
  <div><dt>Last updated</dt><dd>{esc(booking['updated_at'])}</dd></div>
</dl>
<table class="breakdown"><thead><tr><th>Hour</th><th>Rate type</th><th class="num">Price</th></tr></thead>
<tbody>{rows}</tbody><tfoot><tr><th colspan="2">Total</th><th class="num">{sar(booking['price'])}</th></tr></tfoot></table>"""
    return facts


RATE_TYPES = {True: "Peak", False: "Off-peak"}


def _payment_card(booking):
    methods = "".join(
        f"<label class='radio'><input type='radio' name='method' value='{key}'"
        f"{' checked' if key == 'cash' else ''}> {esc(label)}</label>"
        for key, label in config.PAYMENT_METHODS.items())
    return card("Simulated payment", f"""
<form method="post" action="/bookings/{booking['id']}/pay" class="form" data-once>
  <input type="hidden" name="idempotency_key" value="{uuid.uuid4().hex}">
  <fieldset><legend>Payment method</legend>{methods}</fieldset>
  <p class="hint">Records a simulated payment of {sar(booking['price'])}. No card details are requested.</p>
  <button class="btn btn-primary" type="submit">Record payment of {sar(booking['price'])}</button>
</form>""")


def _modify_card(booking):
    refund_note = "No payment has been made."
    if booking["payment_status"] == "paid":
        refund_note = f"The simulated payment of {sar(booking['price'])} will be refunded automatically."
    return card("Change or cancel", f"""
<p class="hint">Cancelling releases the time slot immediately. {refund_note}</p>
<div class="form-actions"><a class="btn btn-secondary" href="/bookings/{booking['id']}/edit">Edit booking</a>
<form method="post" action="/bookings/{booking['id']}/cancel" data-confirm="Cancel booking {esc(booking['reference'])}? This cannot be undone.">
<button class="btn btn-danger" type="submit">Cancel booking</button></form></div>""")


def _booking_actions(booking, can_modify):
    if booking["status"] != "confirmed":
        return ""
    actions = []
    if booking["payment_status"] != "paid":
        actions.append(_payment_card(booking))
    if can_modify:
        actions.append(_modify_card(booking))
    else:
        actions.append(card("Change or cancel", "<p class='hint'>This booking has already started, "
                                                "so it can no longer be edited or cancelled.</p>"))
    return "".join(actions)


def booking_detail(booking, breakdown, txns, logs, can_modify, notice=None):
    facts = _booking_facts(booking, breakdown)
    actions = _booking_actions(booking, can_modify)
    body = f"""
<p><a class="link" href="/bookings">&larr; Back to bookings</a></p>
<div class="grid-2-1">{card("Booking details", facts)}<div class="stack">{actions}</div></div>
<div class="grid-2">{card("Transactions", transactions_table(txns, "No transactions for this booking."))}
{card("History", activity_list(logs))}</div>"""
    return page(f"Booking {booking['reference']}", "bookings", body, notice,
                f"{booking['court_name']} on {booking['booking_date']}")


# --------------------------------------------------------------------------- payments

def payments_page(conn, txns, kind, start, end, audit, notice=None):
    s = analytics.summary(conn)
    kpis = "".join((
        kpi("Gross collected", pricing.format_sar(s["gross_collected"]), f"{s['payment_count']} payments"),
        kpi("Refunded", pricing.format_sar(s["refunded_amount"]), f"{s['refund_count']} refunds"),
        kpi("Net collected", pricing.format_sar(s["net_collected"]), "Gross minus refunds", "accent"),
        kpi("Outstanding", pricing.format_sar(s["outstanding"]), f"{s['unpaid']} unpaid bookings"),
    ))
    ok = audit["passed"]
    recon = (f"<div class='notice notice-{'success' if ok else 'error'}' role='status'>"
             f"Reconciliation {'passed' if ok else 'FAILED'}: net collected "
             f"{sar(s['net_collected'])} {'equals' if audit['ledger_difference'] == 0 else 'differs from'} "
             f"the value of confirmed paid bookings; {audit['bookings_with_duplicate_payments']} duplicate "
             f"payments; {audit['cancelled_bookings_not_refunded']} cancelled bookings awaiting refund.</div>")
    body = f"""
<section class="kpi-grid kpi-4" aria-label="Payment totals">{kpis}</section>
{recon}
<form class="filters" method="get" action="/payments">
  <label>Type <select name="kind"><option value="">All</option>
    {options([("payment", "Payments"), ("refund", "Refunds")], kind)}</select></label>
  <label>From <input type="date" name="from" value="{esc(start)}"></label>
  <label>To <input type="date" name="to" value="{esc(end)}"></label>
  <button class="btn btn-primary" type="submit">Apply</button>
  <a class="btn btn-link" href="/payments">Clear</a>
  <a class="btn btn-secondary" href="/payments/export.csv?kind={esc(kind)}&amp;from={esc(start)}&amp;to={esc(end)}">Export CSV</a>
</form>
{card(f"Transaction history ({len(txns)})", transactions_table(txns))}
"""
    return page("Payments and Transactions", "payments", body, notice,
                "Simulated ledger. Refunds are created automatically when paid bookings are cancelled.")
