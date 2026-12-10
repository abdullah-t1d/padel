"""Integration tests: the real HTTP server, exercised over a socket."""

import csv
import http.client
import json
import os
import re
import shutil
import tempfile
import threading
import unittest
from urllib.parse import urlencode

from padel_desk import analytics, db
from padel_desk.web.server import make_server
from tests.helpers import FIXED_NOW, TOMORROW, booking_form


class WebTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="padel_web_")
        cls.db_path = os.path.join(cls.tmpdir, "web.db")
        cls.server = make_server(cls.db_path, "127.0.0.1", 0, clock=lambda: FIXED_NOW, quiet=True)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def request(self, method, path, form=None, raw_body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        body = raw_body if raw_body is not None else (urlencode(form) if form is not None else None)
        headers = {"Content-Type": "application/x-www-form-urlencoded"} if body is not None else {}
        conn.request(method, path, body=body, headers=headers)
        response = conn.getresponse()
        text = response.read().decode("utf-8", "replace")
        location = response.getheader("Location")
        conn.close()
        return response.status, text, location

    def get(self, path):
        return self.request("GET", path)

    def post(self, path, form):
        return self.request("POST", path, form)

    def create(self, **overrides):
        status, _, location = self.post("/bookings", booking_form(**overrides))
        self.assertEqual(status, 303)
        return int(re.search(r"/bookings/(\d+)", location).group(1)), location


class PageTests(WebTestCase):
    def test_all_pages_render(self):
        for path in ("/", "/courts", f"/courts?date={TOMORROW}", "/bookings/new", "/bookings",
                     "/bookings?q=x&status=cancelled", "/payments", "/payments?kind=refund",
                     "/reports", "/reports?from=2030-01-01&to=2030-01-31", "/quality"):
            with self.subTest(path=path):
                status, html, _ = self.get(path)
                self.assertEqual(status, 200)
                self.assertIn("<nav aria-label=\"Main navigation\">", html)

    def test_static_files_and_traversal(self):
        self.assertEqual(self.get("/static/style.css")[0], 200)
        self.assertEqual(self.get("/static/../padel_desk/db.py")[0], 404)
        self.assertEqual(self.get("/static/missing.css")[0], 404)

    def test_not_found_and_method_not_allowed(self):
        self.assertEqual(self.get("/does-not-exist")[0], 404)
        self.assertEqual(self.get("/bookings/987654")[0], 404)
        self.assertEqual(self.request("POST", "/payments", {})[0], 405)

    def test_health_and_quote_api(self):
        status, body, _ = self.get("/health")
        self.assertEqual((status, json.loads(body)["status"]), (200, "ok"))
        status, body, _ = self.get("/api/quote?court=1&start=16&duration=3")
        self.assertEqual(json.loads(body)["total"], 120 + 150 + 150)
        status, body, _ = self.get("/api/quote?court=1&start=22&duration=4")
        self.assertEqual(status, 400)
        status, body, _ = self.get("/api/quote?court=abc&start=16&duration=1")
        self.assertEqual((status, json.loads(body)["ok"]), (400, False))
        self.assertEqual(self.get("/api/quote?court=77&start=16&duration=1")[0], 400)

    def test_oversized_body_rejected(self):
        status, _, _ = self.request("POST", "/bookings", raw_body="x=" + "a" * 20000)
        self.assertEqual(status, 400)


class BookingFlowTests(WebTestCase):
    def test_full_booking_payment_cancellation_flow(self):
        booking_id, location = self.create(court_id=4, start_hour=20, duration=2)
        status, html, _ = self.get(location)
        self.assertEqual(status, 200)
        self.assertIn("confirmed", html)
        self.assertIn("SAR 220", html)

        key = re.search(r"name=\"idempotency_key\" value=\"(\w+)\"", html).group(1)
        status, _, location = self.post(f"/bookings/{booking_id}/pay",
                                        {"method": "card", "idempotency_key": key})
        self.assertEqual(status, 303)
        self.assertIn("success=", location)
        # Re-submitting the same form (e.g. double click) does not charge twice.
        self.post(f"/bookings/{booking_id}/pay", {"method": "card", "idempotency_key": key})
        # A different payment attempt is blocked with a clear message.
        status, _, location = self.post(f"/bookings/{booking_id}/pay", {"method": "cash"})
        self.assertIn("error=", location)
        self.assertIn("already%20been%20paid", location)

        status, _, location = self.post(f"/bookings/{booking_id}/cancel", {})
        self.assertIn("refunded", location)
        conn = db.connect(self.db_path)
        try:
            row = conn.execute("SELECT status, payment_status FROM bookings WHERE id = ?",
                               (booking_id,)).fetchone()
            self.assertEqual(tuple(row), ("cancelled", "refunded"))
            counts = conn.execute("SELECT kind, COUNT(*) FROM transactions WHERE booking_id = ?"
                                  " GROUP BY kind ORDER BY kind", (booking_id,)).fetchall()
            self.assertEqual([tuple(r) for r in counts], [("payment", 1), ("refund", 1)])
            self.assertTrue(analytics.integrity_audit(conn)["passed"])
        finally:
            conn.close()
        status, _, location = self.post(f"/bookings/{booking_id}/cancel", {})
        self.assertIn("already%20cancelled", location)

    def test_invalid_submission_shows_messages_and_keeps_input(self):
        status, html, _ = self.post("/bookings", booking_form(customer_name="Sara <b>", phone="123"))
        self.assertEqual(status, 400)
        self.assertIn("Please correct the highlighted fields.", html)
        self.assertIn("Enter a Saudi mobile number", html)
        self.assertIn("Sara &lt;b&gt;", html)  # user input is escaped, never executed
        self.assertNotIn("Sara <b>", html)

    def test_overlapping_submission_returns_conflict(self):
        self.create(court_id=2, start_hour=9, duration=2)
        status, html, _ = self.post("/bookings", booking_form(court_id=2, start_hour=10, duration=1))
        self.assertEqual(status, 409)
        self.assertIn("already reserved", html)

    def test_edit_booking_via_form(self):
        booking_id, _ = self.create(court_id=3, start_hour=8, duration=1)
        self.assertEqual(self.get(f"/bookings/{booking_id}/edit")[0], 200)
        status, _, location = self.post(f"/bookings/{booking_id}/edit",
                                        booking_form(court_id=3, start_hour=12, duration=2))
        self.assertEqual(status, 303)
        status, html, _ = self.get(location)
        self.assertIn("12:00&ndash;14:00", html)
        status, html, _ = self.post(f"/bookings/{booking_id}/edit",
                                    booking_form(court_id=3, start_hour=12, duration=9))
        self.assertEqual(status, 400)

    def test_dashboard_reflects_new_booking(self):
        before = self.get("/")[1]
        total_before = int(re.search(r"Total bookings</span><strong class='kpi-value'>(\d+)", before).group(1))
        self.create(court_id=1, start_hour=8, duration=1, booking_date="2030-01-20")
        after = self.get("/")[1]
        total_after = int(re.search(r"Total bookings</span><strong class='kpi-value'>(\d+)", after).group(1))
        self.assertEqual(total_after, total_before + 1)

    def test_csv_export(self):
        self.create(court_id=1, start_hour=21, duration=1, booking_date="2030-01-25")
        status, body, _ = self.get("/reports/export.csv?from=2030-01-25&to=2030-01-25")
        self.assertEqual(status, 200)
        lines = body.strip().splitlines()
        self.assertEqual(lines[0].split(",")[0], "reference")
        self.assertEqual(len(lines), 2)

    def csv_rows(self, path):
        status, body, _ = self.get(path)
        self.assertEqual(status, 200)
        return list(csv.DictReader(body.splitlines()))

    def test_payment_and_refund_exports(self):
        booking_id, _ = self.create(court_id=2, start_hour=18, duration=2, booking_date="2030-01-27")
        reference = self.csv_rows("/reports/bookings.csv?from=2030-01-27&to=2030-01-27")[0]["reference"]
        self.post(f"/bookings/{booking_id}/pay", {"method": "transfer", "idempotency_key": "csv-test"})
        self.post(f"/bookings/{booking_id}/cancel", {})
        rows = [r for r in self.csv_rows("/payments/export.csv") if r["booking_reference"] == reference]
        self.assertEqual([r["type"] for r in rows], ["payment", "refund"])
        self.assertEqual([r["ledger_effect_sar"] for r in rows], ["300", "-300"])
        self.assertEqual(rows[1]["related_transaction"], rows[0]["reference"])
        refunds = self.csv_rows("/payments/export.csv?kind=refund")
        self.assertTrue(refunds)
        self.assertEqual({r["type"] for r in refunds}, {"refund"})
        payments_only = self.csv_rows("/payments/export.csv?kind=payment")
        self.assertEqual({r["type"] for r in payments_only}, {"payment"})
        cancelled = self.csv_rows("/reports/bookings.csv?from=2030-01-27&to=2030-01-27")[0]
        self.assertEqual((cancelled["status"], cancelled["payment_status"]), ("cancelled", "refunded"))

    def test_utilisation_export_lists_every_court(self):
        self.create(court_id=3, start_hour=10, duration=2, booking_date="2030-01-28")
        rows = self.csv_rows("/reports/utilisation.csv?from=2030-01-28&to=2030-01-28")
        self.assertEqual(len(rows), 5)
        court3 = next(r for r in rows if r["court"] == "Court 03")
        self.assertEqual((court3["booked_hours"], court3["capacity_hours"]), ("2", "16"))
        self.assertEqual(court3["utilisation_percent"], "12.5")
        maintenance = next(r for r in rows if r["status"] == "maintenance")
        self.assertEqual(maintenance["capacity_hours"], "0")

    def test_export_links_on_pages(self):
        reports = self.get("/reports")[1]
        for path in ("/reports/bookings.csv", "/payments/export.csv", "/reports/utilisation.csv"):
            self.assertIn(path, reports)
        self.assertIn("/payments/export.csv?kind=refund", self.get("/payments?kind=refund")[1])

    def test_cancelled_booking_edit_redirects(self):
        booking_id, _ = self.create(court_id=4, start_hour=8, duration=1, booking_date="2030-01-26")
        self.post(f"/bookings/{booking_id}/cancel", {})
        status, _, location = self.get(f"/bookings/{booking_id}/edit")
        self.assertEqual(status, 303)
        self.assertIn("error=", location)

    def test_pay_unknown_booking_is_404(self):
        self.assertEqual(self.post("/bookings/55555/pay", {"method": "cash"})[0], 404)
        self.assertEqual(self.post("/bookings/55555/cancel", {})[0], 404)


if __name__ == "__main__":
    unittest.main()
