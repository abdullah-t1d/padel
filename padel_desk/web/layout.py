"""Page shell and reusable HTML components.

Every dynamic value is passed through ``esc`` before it reaches the page.
"""

from html import escape

from .. import config, pricing

NAV = (
    ("/", "dashboard", "Dashboard"),
    ("/courts", "courts", "Available Courts"),
    ("/bookings/new", "new", "New Booking"),
    ("/bookings", "bookings", "Manage Bookings"),
    ("/payments", "payments", "Payments"),
    ("/reports", "reports", "Reports & Analytics"),
    ("/quality", "quality", "Software Quality"),
)

ICONS = {
    "dashboard": "M3 3h7v9H3zM14 3h7v5h-7zM14 12h7v9h-7zM3 16h7v5H3z",
    "courts": "M3 4h18v16H3zM12 4v16M3 12h18",
    "new": "M12 5v14M5 12h14",
    "bookings": "M4 6h16M4 12h16M4 18h10",
    "payments": "M2 6h20v12H2zM2 10h20M6 15h4",
    "reports": "M4 20V10M10 20V4M16 20v-7M22 20H2",
    "quality": "M12 2l3 6 6 1-4.5 4.4 1 6.6L12 17l-5.5 3 1-6.6L3 9l6-1z",
}


def esc(value):
    return escape("" if value is None else str(value), quote=True)


def sar(amount):
    return esc(pricing.format_sar(amount or 0))


def hour_label(hour):
    return f"{hour:02d}:00"


def icon(name):
    return (f"<svg class='icon' viewBox='0 0 24 24' aria-hidden='true'>"
            f"<path d='{ICONS[name]}'/></svg>")


def page(title, active, body, notice=None, subtitle=""):
    nav = "".join(
        f"<a href='{href}' class='nav-link{' active' if key == active else ''}'"
        f"{' aria-current=page' if key == active else ''}>{icon(key)}<span>{label}</span></a>"
        for href, key, label in NAV)
    sub = f"<p class='subtitle'>{esc(subtitle)}</p>" if subtitle else ""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} | Padel Desk</title>
<link rel="stylesheet" href="/static/style.css">
<link rel="icon" href="/static/favicon.svg" type="image/svg+xml">
</head>
<body>
<a class="skip-link" href="#main">Skip to content</a>
<div class="shell">
<aside class="sidebar">
  <a class="brand" href="/"><span class="brand-mark" aria-hidden="true">P</span>
  <span><strong>Padel Desk</strong><small>Court management</small></span></a>
  <nav aria-label="Main navigation">{nav}</nav>
  <p class="sidebar-note">Payments are simulated. No real money or card data are processed.</p>
</aside>
<main id="main" class="content">
  <header class="page-header"><div><h1>{esc(title)}</h1>{sub}</div></header>
  {notice_html(notice)}
  {body}
</main>
</div>
<script src="/static/app.js" defer></script>
</body>
</html>"""


def notice_html(notice):
    if not notice:
        return ""
    kind, message = notice
    role = "alert" if kind == "error" else "status"
    return f"<div class='notice notice-{esc(kind)}' role='{role}'>{esc(message)}</div>"


STATUS_LABELS = {
    "confirmed": ("Confirmed", "ok"),
    "cancelled": ("Cancelled", "muted"),
    "paid": ("Paid", "ok"),
    "unpaid": ("Unpaid", "warn"),
    "refunded": ("Refunded", "info"),
    "captured": ("Captured", "ok"),
    "completed": ("Completed", "info"),
    "payment": ("Payment", "ok"),
    "refund": ("Refund", "info"),
    "active": ("Active", "ok"),
    "maintenance": ("Maintenance", "muted"),
}


def badge(status):
    label, tone = STATUS_LABELS.get(status, (status.title(), "muted"))
    return f"<span class='badge badge-{tone}'>{esc(label)}</span>"


def kpi(label, value, note="", tone=""):
    note_html = f"<span class='kpi-note'>{esc(note)}</span>" if note else ""
    return (f"<div class='kpi {tone}'><span class='kpi-label'>{esc(label)}</span>"
            f"<strong class='kpi-value'>{esc(value)}</strong>{note_html}</div>")


def card(title, inner, actions="", extra_class=""):
    head = f"<div class='card-head'><h2>{esc(title)}</h2>{actions}</div>" if title else ""
    return f"<section class='card {extra_class}'>{head}{inner}</section>"


def empty_state(message, action_href="", action_label=""):
    action = (f"<a class='btn btn-secondary' href='{esc(action_href)}'>{esc(action_label)}</a>"
              if action_href else "")
    return f"<div class='empty'><p>{esc(message)}</p>{action}</div>"


def table(headers, rows, empty_message="No records found."):
    if not rows:
        return empty_state(empty_message)
    head = "".join(f"<th scope='col'>{h}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>"
                   for row in rows)
    return (f"<div class='table-wrap'><table><thead><tr>{head}</tr></thead>"
            f"<tbody>{body}</tbody></table></div>")


def field_error(errors, name):
    message = errors.get(name)
    return f"<p class='field-error' id='{name}-error'>{esc(message)}</p>" if message else ""


def described_by(errors, name):
    return f" aria-invalid='true' aria-describedby='{name}-error'" if errors.get(name) else ""


def options(choices, selected):
    return "".join(
        f"<option value='{esc(value)}'{' selected' if str(value) == str(selected) else ''}>"
        f"{esc(label)}</option>" for value, label in choices)


def hour_choices():
    return [(h, hour_label(h)) for h in range(config.OPEN_HOUR, config.CLOSE_HOUR)]


def duration_choices():
    return [(d, f"{d} hour{'s' if d > 1 else ''}")
            for d in range(config.MIN_DURATION, config.MAX_DURATION + 1)]
