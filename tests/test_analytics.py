"""Dashboard and report accuracy: statistics must follow every state change."""

import unittest
from datetime import timedelta

from padel_desk import analytics, bookings, payments, seed
from tests.helpers import FIXED_NOW, TODAY, DatabaseTestCase, booking_form

TOMORROW = TODAY + timedelta(days=1)


class EmptyDatabaseTests(DatabaseTestCase):
    def test_empty_database_gives_zeroes(self):
        s = analytics.summary(self.conn)
        for key in ("total", "confirmed", "cancelled", "paid", "unpaid", "booked_revenue",
                    "gross_collected", "refunded_amount", "net_collected", "outstanding"):
            self.assertEqual(s[key], 0, key)
        self.assertEqual(s["cancellation_rate"], 0.0)
        self.assertEqual(s["available_courts"], 4)
        self.assertEqual(s["total_courts"], 5)
        self.assertTrue(analytics.integrity_audit(self.conn)["passed"])
        self.assertEqual(analytics.popular_courts(self.conn, TODAY, TOMORROW), [])


class LifecycleStatisticsTests(DatabaseTestCase):
    """Walk one booking through its life cycle and check every figure."""

    def test_statistics_follow_create_pay_edit_cancel(self):
        a = bookings.create_booking(self.conn, booking_form(start_hour=16, duration=2), FIXED_NOW)  # 270
        b = bookings.create_booking(self.conn, booking_form(court_id=3, start_hour=10), FIXED_NOW)  # 180
        s = analytics.summary(self.conn)
        self.assertEqual((s["total"], s["confirmed"], s["unpaid"], s["paid"]), (2, 2, 2, 0))
        self.assertEqual((s["booked_revenue"], s["outstanding"], s["gross_collected"]), (450, 450, 0))

        payments.process_payment(self.conn, a["id"], "card", now=FIXED_NOW)
        s = analytics.summary(self.conn)
        self.assertEqual((s["paid"], s["unpaid"]), (1, 1))
        self.assertEqual((s["gross_collected"], s["net_collected"], s["outstanding"]), (270, 270, 180))

        # Edit the paid booking so its price changes: 270 refunded, now 450 due.
        bookings.update_booking(self.conn, a["id"], booking_form(start_hour=18, duration=3), FIXED_NOW)
        s = analytics.summary(self.conn)
        self.assertEqual((s["paid"], s["unpaid"]), (0, 2))
        self.assertEqual((s["booked_revenue"], s["outstanding"]), (630, 630))
        self.assertEqual((s["gross_collected"], s["refunded_amount"], s["net_collected"]), (270, 270, 0))

        payments.process_payment(self.conn, a["id"], "cash", now=FIXED_NOW)
        bookings.cancel_booking(self.conn, a["id"], FIXED_NOW)
        s = analytics.summary(self.conn)
        self.assertEqual((s["total"], s["confirmed"], s["cancelled"]), (2, 1, 1))
        self.assertEqual(s["cancellation_rate"], 50.0)
        self.assertEqual((s["booked_revenue"], s["outstanding"]), (180, 180))
        self.assertEqual((s["gross_collected"], s["refunded_amount"], s["net_collected"]),
                         (720, 720, 0))
        self.assertEqual((s["payment_count"], s["refund_count"]), (2, 2))
        self.assertEqual(s["refunded_bookings"], 1)
        self.assertTrue(analytics.integrity_audit(self.conn)["passed"])
        self.assertEqual(b["price"], 180)


class TrendAndUtilisationTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.a = bookings.create_booking(self.conn, booking_form(start_hour=16, duration=2), FIXED_NOW)
        self.b = bookings.create_booking(self.conn, booking_form(court_id=2, start_hour=18,
                                                                 duration=4), FIXED_NOW)
        payments.process_payment(self.conn, self.a["id"], "cash", now=FIXED_NOW)
        cancelled = bookings.create_booking(self.conn, booking_form(court_id=3), FIXED_NOW)
        bookings.cancel_booking(self.conn, cancelled["id"], FIXED_NOW)

    def test_booking_trend_has_one_point_per_day(self):
        series = analytics.booking_trend(self.conn, TODAY, TOMORROW)
        self.assertEqual([p["day"] for p in series], [TODAY.isoformat(), TOMORROW.isoformat()])
        self.assertEqual((series[0]["confirmed"], series[1]["confirmed"], series[1]["cancelled"]),
                         (0, 2, 1))
        self.assertEqual(series[1]["revenue"], self.a["price"] + self.b["price"])

    def test_revenue_trend_by_transaction_date(self):
        series = analytics.revenue_trend(self.conn, TODAY, TOMORROW)
        self.assertEqual(series[0], {"day": TODAY.isoformat(), "collected": self.a["price"],
                                     "refunded": 0, "net": self.a["price"]})
        self.assertEqual(series[1]["collected"], 0)

    def test_court_utilisation(self):
        util = {row["id"]: row for row in analytics.court_utilization(self.conn, TOMORROW, TOMORROW)}
        self.assertEqual(util[1]["hours"], 2)
        self.assertEqual(util[1]["capacity"], 16)
        self.assertEqual(util[1]["utilization"], 12.5)
        self.assertEqual(util[2]["utilization"], 25.0)
        self.assertEqual(util[3]["hours"], 0)  # cancelled booking does not count
        self.assertEqual(util[5]["capacity"], 0)  # maintenance court

    def test_popular_courts_and_hourly_demand(self):
        popular = analytics.popular_courts(self.conn, TODAY, TOMORROW)
        self.assertEqual([p["id"] for p in popular], [2, 1])  # equal bookings, higher value first
        demand = {d["hour"]: d["count"] for d in analytics.hourly_demand(self.conn, TOMORROW, TOMORROW)}
        self.assertEqual((demand[16], demand[18], demand[21], demand[10]), (1, 1, 1, 0))

    def test_counts_distinguish_confirmed_and_cancelled(self):
        # Added after the mutation check: counts must differ to expose swapped statuses.
        s = analytics.summary(self.conn)
        self.assertEqual((s["total"], s["confirmed"], s["cancelled"]), (3, 2, 1))
        self.assertEqual((s["paid"], s["unpaid"]), (1, 1))
        self.assertEqual(s["cancellation_rate"], 33.3)

    def test_date_filtered_summary(self):
        s = analytics.summary(self.conn, TOMORROW, TOMORROW)
        self.assertEqual(s["total"], 3)
        self.assertEqual(s["gross_collected"], 0)  # payment was made today, outside the range
        s = analytics.summary(self.conn, TODAY, TODAY)
        self.assertEqual((s["total"], s["gross_collected"]), (0, self.a["price"]))


class SeededDataIntegrityTests(DatabaseTestCase):
    def test_seeded_demo_data_is_consistent(self):
        created = seed.seed_demo_data(self.conn, FIXED_NOW)
        self.assertGreater(created, 50)
        audit = analytics.integrity_audit(self.conn)
        self.assertTrue(audit["passed"], audit)
        s = analytics.summary(self.conn)
        self.assertEqual(s["booked_revenue"], s["net_collected"] + s["outstanding"])
        self.assertEqual(seed.seed_demo_data(self.conn, FIXED_NOW), 0)  # idempotent

    def test_audit_detects_corrupted_ledger(self):
        booking = bookings.create_booking(self.conn, booking_form(), FIXED_NOW)
        self.conn.execute("UPDATE bookings SET payment_status = 'paid' WHERE id = ?", (booking["id"],))
        audit = analytics.integrity_audit(self.conn)
        self.assertFalse(audit["passed"])
        self.assertEqual(audit["paid_bookings_without_payment"], 1)
        self.assertEqual(audit["ledger_difference"], -booking["price"])


if __name__ == "__main__":
    unittest.main()
