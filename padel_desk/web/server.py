"""HTTP server and request routing (Python standard library only).

Every request opens its own SQLite connection, so the threaded server can
handle concurrent requests safely. POST requests follow the
Post/Redirect/Get pattern to avoid duplicate submissions on refresh.
"""

import json
import mimetypes
import re
import sys
import threading
import time
import traceback
from datetime import datetime, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

from .. import analytics, bookings, db, payments, validation
from ..errors import ConflictError, DomainError, NotFoundError
from . import exports, pages, quality_page, reports
from .layout import empty_state, page

ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = ROOT / "static"
MAX_BODY = 16 * 1024
MAX_DRAIN = 1024 * 1024


class Response:
    def __init__(self, body="", status=HTTPStatus.OK, content_type="text/html; charset=utf-8",
                 headers=None):
        self.body = body.encode("utf-8") if isinstance(body, str) else body
        self.status = status
        self.headers = {"Content-Type": content_type, **(headers or {})}


def redirect(location, message=None, kind="success"):
    if message:
        separator = "&" if "?" in location else "?"
        location += f"{separator}{kind}={quote(message)}"
    return Response("", HTTPStatus.SEE_OTHER, headers={"Location": location})


def notice_from(query):
    for kind in ("success", "error", "info"):
        if query.get(kind):
            return kind, query[kind][:300]
    return None


def first_values(raw):
    return {key: values[0] for key, values in raw.items()}


class App:
    """Maps (method, path) to handler functions."""

    def __init__(self, db_path, clock=datetime.now):
        self.db_path = db_path
        self.clock = clock
        self.routes = [
            ("GET", r"/", self.dashboard),
            ("GET", r"/courts", self.courts),
            ("GET", r"/bookings", self.bookings_list),
            ("GET", r"/bookings/new", self.new_booking),
            ("POST", r"/bookings", self.create_booking),
            ("GET", r"/bookings/(\d+)", self.booking_detail),
            ("GET", r"/bookings/(\d+)/edit", self.edit_booking),
            ("POST", r"/bookings/(\d+)/edit", self.update_booking),
            ("POST", r"/bookings/(\d+)/cancel", self.cancel_booking),
            ("POST", r"/bookings/(\d+)/pay", self.pay_booking),
            ("GET", r"/payments", self.payments),
            ("GET", r"/reports", self.reports),
            ("GET", r"/reports/(?:export|bookings)\.csv", self.export_bookings),
            ("GET", r"/reports/utilisation\.csv", self.export_utilisation),
            ("GET", r"/payments/export\.csv", self.export_transactions),
            ("GET", r"/quality", self.quality),
            ("GET", r"/quality/flowgraphs/(\w+)\.png", self.flowgraph_image),
            ("GET", r"/api/quote", self.api_quote),
            ("GET", r"/health", self.health),
        ]

    def handle(self, method, path, query, form):
        for route_method, pattern, handler in self.routes:
            match = re.fullmatch(pattern, path)
            if match and route_method == method:
                conn = db.connect(self.db_path)
                try:
                    return handler(conn, query, form, *match.groups())
                finally:
                    conn.close()
        if any(re.fullmatch(p, path) for _, p, _ in self.routes):
            return Response("Method not allowed", HTTPStatus.METHOD_NOT_ALLOWED, "text/plain")
        return not_found()

    # ----------------------------------------------------------------- pages
    def dashboard(self, conn, query, form):
        today = self.clock().date()
        upcoming = bookings.search_bookings(conn, {"status": "confirmed",
                                                   "date_from": today.isoformat()}, limit=200)
        upcoming = sorted(upcoming, key=lambda r: (r["booking_date"], r["start_hour"]))[:8]
        return Response(pages.dashboard(conn, today, upcoming, notice_from(query)))

    def courts(self, conn, query, form):
        today = self.clock().date()
        selected = validation.parse_date(query.get("date")) or today
        grid = bookings.availability(conn, selected.isoformat(), self.clock())
        return Response(pages.courts_page(grid, selected, today, notice_from(query)))

    def new_booking(self, conn, query, form):
        today = self.clock().date()
        values = {"court_id": query.get("court", ""),
                  "booking_date": query.get("date", today.isoformat()),
                  "start_hour": query.get("start", ""), "duration": "2"}
        return Response(pages.booking_form(bookings.list_courts(conn), values, {}, today,
                                           notice=notice_from(query)))

    def create_booking(self, conn, query, form):
        try:
            booking = bookings.create_booking(conn, form, self.clock())
        except DomainError as exc:
            return self._form_error(conn, form, exc)
        return redirect(f"/bookings/{booking['id']}",
                        f"Booking {booking['reference']} confirmed. Amount due: SAR {booking['price']:,}.")

    def _form_error(self, conn, form, exc, booking=None):
        status = HTTPStatus.CONFLICT if isinstance(exc, ConflictError) else HTTPStatus.BAD_REQUEST
        html = pages.booking_form(bookings.list_courts(conn), form, exc.field_errors,
                                  self.clock().date(), booking, ("error", exc.message))
        return Response(html, status)

    def bookings_list(self, conn, query, form):
        filters = validation.clean_filters(query)
        rows = bookings.search_bookings(conn, filters)
        return Response(pages.bookings_list(rows, filters, bookings.list_courts(conn),
                                            notice_from(query)))

    def booking_detail(self, conn, query, form, booking_id):
        booking = bookings.get_booking(conn, int(booking_id))
        _, breakdown = bookings.quote(conn, booking["court_id"], booking["start_hour"],
                                      booking["end_hour"] - booking["start_hour"])
        txns = conn.execute(
            "SELECT t.*, b.reference AS booking_reference, b.customer_name FROM transactions t"
            " JOIN bookings b ON b.id = t.booking_id WHERE t.booking_id = ? ORDER BY t.id DESC",
            (booking["id"],)).fetchall()
        logs = conn.execute(
            "SELECT * FROM activity_log WHERE (entity = 'booking' AND entity_id = ?) OR"
            " (entity = 'transaction' AND entity_id IN"
            " (SELECT id FROM transactions WHERE booking_id = ?)) ORDER BY id DESC",
            (booking["id"], booking["id"])).fetchall()
        can_modify = (booking["status"] == "confirmed"
                      and bookings.starts_at(booking) > self.clock())
        return Response(pages.booking_detail(booking, breakdown, txns, logs, can_modify,
                                             notice_from(query)))

    def edit_booking(self, conn, query, form, booking_id):
        booking = bookings.get_booking(conn, int(booking_id))
        if booking["status"] != "confirmed":
            return redirect(f"/bookings/{booking_id}", "Cancelled bookings cannot be edited.",
                            "error")
        values = dict(booking)
        values["duration"] = booking["end_hour"] - booking["start_hour"]
        return Response(pages.booking_form(bookings.list_courts(conn), values, {},
                                           self.clock().date(), booking, notice_from(query)))

    def update_booking(self, conn, query, form, booking_id):
        booking = bookings.get_booking(conn, int(booking_id))
        try:
            updated = bookings.update_booking(conn, booking["id"], form, self.clock())
        except DomainError as exc:
            return self._form_error(conn, form, exc, booking)
        message = f"Booking {updated['reference']} updated."
        if booking["payment_status"] == "paid" and updated["payment_status"] == "unpaid":
            message += (f" The price changed, so SAR {booking['price']:,} was refunded;"
                        f" SAR {updated['price']:,} is now due.")
        return redirect(f"/bookings/{booking_id}", message)

    def cancel_booking(self, conn, query, form, booking_id):
        try:
            booking = bookings.cancel_booking(conn, int(booking_id), self.clock())
        except NotFoundError:
            raise
        except DomainError as exc:
            return redirect(f"/bookings/{booking_id}", exc.message, "error")
        message = f"Booking {booking['reference']} cancelled and the slot released."
        if booking["payment_status"] == "refunded":
            message += f" SAR {booking['price']:,} was refunded (simulated)."
        return redirect(f"/bookings/{booking_id}", message)

    def pay_booking(self, conn, query, form, booking_id):
        try:
            txn = payments.process_payment(conn, int(booking_id), form.get("method"),
                                           form.get("idempotency_key") or None, self.clock())
        except NotFoundError:
            raise
        except DomainError as exc:
            return redirect(f"/bookings/{booking_id}", exc.message, "error")
        return redirect(f"/bookings/{booking_id}",
                        f"Simulated payment {txn['reference']} of SAR {txn['amount']:,} recorded.")

    def payments(self, conn, query, form):
        kind = query.get("kind", "")
        start = validation.parse_date(query.get("from"))
        end = validation.parse_date(query.get("to"))
        txns = payments.list_transactions(conn, kind, start and start.isoformat(),
                                          end and end.isoformat())
        return Response(pages.payments_page(
            conn, txns, kind, start.isoformat() if start else "",
            end.isoformat() if end else "", analytics.integrity_audit(conn), notice_from(query)))

    def _report_range(self, query):
        today = self.clock().date()
        return validation.clean_date_range(query, today - timedelta(days=29),
                                           today + timedelta(days=7))

    def reports(self, conn, query, form):
        start, end = self._report_range(query)
        return Response(reports.reports_page(conn, start, end, notice_from(query)))

    def export_bookings(self, conn, query, form):
        start, end = self._report_range(query)
        return csv_response(exports.bookings_csv(conn, start, end), f"bookings_{start}_{end}.csv")

    def export_utilisation(self, conn, query, form):
        start, end = self._report_range(query)
        return csv_response(exports.utilisation_csv(conn, start, end),
                            f"court_utilisation_{start}_{end}.csv")

    def export_transactions(self, conn, query, form):
        """Same filters as the Payments page: no dates means the whole ledger."""
        kind = query.get("kind", "") if query.get("kind") in ("payment", "refund") else ""
        start = validation.parse_date(query.get("from"))
        end = validation.parse_date(query.get("to"))
        if start and end and start > end:
            start, end = end, start
        name = {"payment": "payments", "refund": "refunds"}.get(kind, "transactions")
        period = f"{start or 'start'}_{end or 'today'}"
        return csv_response(exports.transactions_csv(conn, kind, start, end),
                            f"{name}_{period}.csv")

    def quality(self, conn, query, form):
        return Response(quality_page.render(ROOT / "docs" / "analysis"))

    def flowgraph_image(self, conn, query, form, name):
        target = ROOT / "docs" / "analysis" / "flowgraphs" / f"{name}.png"
        if not target.is_file():
            return not_found("Flowgraph image not found. Run python -m quality.run_all.")
        return Response(target.read_bytes(), content_type="image/png")

    def api_quote(self, conn, query, form):
        court, e1 = validation.clean_int(query.get("court"), "Court")
        start, e2 = validation.clean_start_hour(query.get("start"))
        duration, e3 = validation.clean_duration(query.get("duration"))
        if e1 or e2 or e3:
            return json_response({"ok": False, "error": e1 or e2 or e3}, HTTPStatus.BAD_REQUEST)
        try:
            total, lines = bookings.quote(conn, court, start, duration)
        except (DomainError, ValueError) as exc:
            return json_response({"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)
        return json_response({"ok": True, "total": total, "lines": lines})

    def health(self, conn, query, form):
        conn.execute("SELECT 1").fetchone()
        return json_response({"status": "ok", "time": self.clock().isoformat(timespec="seconds")})


def csv_response(text, filename):
    return Response(text, content_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})


def json_response(data, status=HTTPStatus.OK):
    return Response(json.dumps(data), status, "application/json")


def not_found(message="The page you requested does not exist."):
    body = empty_state(message, "/", "Back to dashboard")
    return Response(page("Not found", "", body), HTTPStatus.NOT_FOUND)


def server_error():
    body = empty_state("Something went wrong while processing your request. "
                       "No changes were saved. Please try again.", "/", "Back to dashboard")
    return Response(page("Unexpected error", "", body), HTTPStatus.INTERNAL_SERVER_ERROR)


def static_file(path):
    target = (STATIC_DIR / path).resolve()
    if STATIC_DIR.resolve() not in target.parents or not target.is_file():
        return not_found()
    content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
    if content_type.startswith("text/") or content_type.endswith("javascript"):
        content_type += "; charset=utf-8"
    return Response(target.read_bytes(), content_type=content_type,
                    headers={"Cache-Control": "no-cache"})


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": ("default-src 'self'; img-src 'self' data:; "
                                "style-src 'self' 'unsafe-inline'; script-src 'self'; "
                                "form-action 'self'; frame-ancestors 'none'; base-uri 'self'"),
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
}


class RateLimiter:
    """Sliding one-minute window of POST requests per client address."""

    def __init__(self, limit):
        self.limit = limit
        self.hits = {}
        self.lock = threading.Lock()

    def allow(self, client, now=None):
        if self.limit <= 0:
            return True
        now = time.monotonic() if now is None else now
        with self.lock:
            recent = [t for t in self.hits.get(client, []) if now - t < 60]
            allowed = len(recent) < self.limit
            if allowed:
                recent.append(now)
            self.hits[client] = recent
            if len(self.hits) > 10000:  # bound memory on a public demo
                self.hits = {client: recent}
        return allowed


def forbidden(message, status=HTTPStatus.FORBIDDEN):
    return Response(page("Request blocked", "", empty_state(message, "/", "Back to dashboard")),
                    status)


class Handler(BaseHTTPRequestHandler):
    app = None
    quiet = False
    limiter = RateLimiter(0)
    trust_proxy = False

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def client_address_key(self):
        forwarded = self.headers.get("X-Forwarded-For", "")
        if self.trust_proxy and forwarded:
            return forwarded.split(",")[0].strip()
        return self.client_address[0]

    def cross_site(self):
        """True when a browser reports an Origin that differs from this host."""
        origin = self.headers.get("Origin")
        if not origin or origin == "null":
            return origin == "null"
        return urlsplit(origin).netloc != self.headers.get("Host", "")

    def _guard_post(self):
        if self.cross_site():
            return forbidden("Cross-site form submissions are not accepted.")
        if not self.limiter.allow(self.client_address_key()):
            return forbidden("Too many changes in a short time. Please wait a minute and try again.",
                             HTTPStatus.TOO_MANY_REQUESTS)
        return None

    def _dispatch(self, method):
        parts = urlsplit(self.path)
        try:
            blocked = self._guard_post() if method == "POST" else None
            if blocked:
                self._discard_body()
                response = blocked
            elif method == "GET" and parts.path.startswith("/static/"):
                response = static_file(parts.path[len("/static/"):])
            else:
                query = first_values(parse_qs(parts.query))
                form = self._read_form() if method == "POST" else {}
                response = self.app.handle(method, parts.path.rstrip("/") or "/", query, form)
        except NotFoundError as exc:
            response = not_found(exc.message)
        except ValueError:
            response = Response("Bad request", HTTPStatus.BAD_REQUEST, "text/plain")
        except Exception:  # last-resort handler: never leak a traceback to users
            traceback.print_exc(file=sys.stderr)
            response = server_error()
        self._send(response)

    def _discard_body(self):
        """Read and drop an unwanted request body, then close the connection.

        Answering before the body is read makes some TCP stacks (notably
        Windows) reset the connection, so the client would never see the
        error response. Bodies above MAX_DRAIN are not read.
        """
        try:
            remaining = min(int(self.headers.get("Content-Length") or 0), MAX_DRAIN)
        except ValueError:
            remaining = 0
        while remaining > 0:
            chunk = self.rfile.read(min(remaining, 65536))
            if not chunk:
                break
            remaining -= len(chunk)
        self.close_connection = True

    def _read_form(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            self._discard_body()
            raise ValueError("request body too large")
        raw = self.rfile.read(length).decode("utf-8")
        return first_values(parse_qs(raw, keep_blank_values=True))

    def _send(self, response):
        self.send_response(response.status)
        for key, value in {**SECURITY_HEADERS, **response.headers}.items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(response.body)))
        self.end_headers()
        self.wfile.write(response.body)

    def log_message(self, fmt, *args):
        if not self.quiet:
            super().log_message(fmt, *args)


class PadelHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows SO_REUSEADDR lets two processes bind the same port silently.
    allow_reuse_address = sys.platform != "win32"


def make_server(db_path, host="127.0.0.1", port=8000, clock=datetime.now, quiet=False,
                rate_limit=0, trust_proxy=False):
    conn = db.connect(db_path)
    db.init_db(conn)
    conn.close()
    handler = type("PadelHandler", (Handler,), {
        "app": App(db_path, clock), "quiet": quiet, "limiter": RateLimiter(rate_limit),
        "trust_proxy": trust_proxy})
    server = PadelHTTPServer((host, port), handler)
    return server
