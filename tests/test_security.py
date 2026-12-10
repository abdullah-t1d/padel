"""Tests for runtime settings and public-demo protections (headers, origin, rate limit)."""

import http.client
import os
import shutil
import tempfile
import threading
import unittest
from datetime import datetime
from urllib.parse import urlencode

from padel_desk import settings
from padel_desk.web.exports import safe_cell as _safe_cell
from padel_desk.web.server import RateLimiter, make_server
from tests.helpers import FIXED_NOW, booking_form


class SettingsTests(unittest.TestCase):
    def test_local_defaults(self):
        config = settings.load({}, default_db="x.db")
        self.assertEqual((config.host, config.port, config.database_path), ("127.0.0.1", 8000, "x.db"))
        self.assertTrue(config.seed_demo_data)
        self.assertFalse(config.trust_proxy)
        self.assertEqual(config.rate_limit_per_minute, 60)
        self.assertEqual(config.clock, datetime.now)

    def test_railway_style_environment(self):
        config = settings.load({"PORT": "9123", "DATABASE_PATH": "/data/padel.db",
                                "SEED_DEMO_DATA": "false", "TRUST_PROXY": "true",
                                "RATE_LIMIT_PER_MINUTE": "5", "APP_UTC_OFFSET": "3"})
        self.assertEqual((config.host, config.port), ("0.0.0.0", 9123))
        self.assertEqual(config.database_path, "/data/padel.db")
        self.assertFalse(config.seed_demo_data)
        self.assertTrue(config.trust_proxy)
        self.assertEqual(config.rate_limit_per_minute, 5)
        self.assertEqual(config.utc_offset, 3.0)

    def test_invalid_numbers_fall_back_to_defaults(self):
        config = settings.load({"PORT": "abc", "RATE_LIMIT_PER_MINUTE": ""})
        self.assertEqual((config.port, config.rate_limit_per_minute), (8000, 60))

    def test_offset_clock_returns_naive_time_close_to_utc_plus_offset(self):
        utc = settings.make_clock(0)()
        riyadh = settings.make_clock(3)()
        self.assertIsNone(riyadh.tzinfo)
        self.assertAlmostEqual((riyadh - utc).total_seconds(), 3 * 3600, delta=5)


class RateLimiterTests(unittest.TestCase):
    def test_sliding_window(self):
        limiter = RateLimiter(2)
        self.assertTrue(limiter.allow("a", now=0))
        self.assertTrue(limiter.allow("a", now=1))
        self.assertFalse(limiter.allow("a", now=2))
        self.assertTrue(limiter.allow("b", now=2))  # other clients unaffected
        self.assertTrue(limiter.allow("a", now=61))  # window expired

    def test_zero_disables_limit(self):
        limiter = RateLimiter(0)
        self.assertTrue(all(limiter.allow("a", now=0) for _ in range(500)))


class CsvExportSafetyTests(unittest.TestCase):
    def test_formula_like_text_is_neutralised(self):
        for dangerous in ("=SUM(A1:A9)", "+1", "-2+3", "@cmd"):
            self.assertEqual(_safe_cell(dangerous), "'" + dangerous)

    def test_ordinary_values_are_unchanged(self):
        self.assertEqual(_safe_cell("Court 01"), "Court 01")
        self.assertEqual(_safe_cell(270), 270)
        self.assertEqual(_safe_cell(-220), -220)  # refunds stay numeric


class ServerProtectionTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="padel_sec_")
        self.server = make_server(os.path.join(self.tmpdir, "s.db"), "127.0.0.1", 0,
                                  clock=lambda: FIXED_NOW, quiet=True, rate_limit=3, trust_proxy=True)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def request(self, method, path, form=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        body = urlencode(form) if form is not None else None
        all_headers = {"Content-Type": "application/x-www-form-urlencoded", **(headers or {})}
        conn.request(method, path, body=body, headers=all_headers)
        response = conn.getresponse()
        response.read()
        conn.close()
        return response

    def test_security_headers_on_every_response(self):
        response = self.request("GET", "/")
        self.assertEqual(response.getheader("X-Frame-Options"), "DENY")
        self.assertIn("frame-ancestors 'none'", response.getheader("Content-Security-Policy"))
        self.assertEqual(response.getheader("X-Content-Type-Options"), "nosniff")

    def test_cross_site_post_is_rejected(self):
        response = self.request("POST", "/bookings", booking_form(),
                                {"Origin": "https://evil.example"})
        self.assertEqual(response.status, 403)

    def test_same_origin_post_is_accepted(self):
        response = self.request("POST", "/bookings", booking_form(),
                                {"Origin": f"http://127.0.0.1:{self.port}"})
        self.assertEqual(response.status, 303)

    def test_rate_limit_per_forwarded_client(self):
        statuses = [self.request("POST", "/bookings", {}, {"X-Forwarded-For": "203.0.113.7"}).status
                    for _ in range(4)]
        self.assertEqual(statuses[-1], 429)
        self.assertNotIn(429, statuses[:3])
        other = self.request("POST", "/bookings", {}, {"X-Forwarded-For": "198.51.100.2"})
        self.assertNotEqual(other.status, 429)

    def test_get_requests_are_not_rate_limited(self):
        statuses = {self.request("GET", "/health").status for _ in range(6)}
        self.assertEqual(statuses, {200})


if __name__ == "__main__":
    unittest.main()
