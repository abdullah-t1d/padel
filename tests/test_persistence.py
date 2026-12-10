"""Persistence tests: records survive reconnection and the schema is stable."""

import unittest

from padel_desk import analytics, bookings, db, payments
from tests.helpers import FIXED_NOW, DatabaseTestCase, booking_form


class PersistenceTests(DatabaseTestCase):
    def test_records_survive_reconnect(self):
        booking = bookings.create_booking(self.conn, booking_form(), FIXED_NOW)
        payments.process_payment(self.conn, booking["id"], "cash", now=FIXED_NOW)
        self.conn.close()

        self.conn = db.connect(self.db_path)
        db.init_db(self.conn)  # re-initialising must not delete or duplicate data
        stored = bookings.get_booking(self.conn, booking["id"])
        self.assertEqual(stored["payment_status"], "paid")
        self.assertEqual(self.count("SELECT COUNT(*) FROM courts"), 5)
        self.assertEqual(self.count("SELECT COUNT(*) FROM transactions"), 1)
        self.assertEqual(self.count("SELECT COUNT(*) FROM activity_log"), 2)
        self.assertEqual(analytics.summary(self.conn)["net_collected"], booking["price"])

    def test_failed_transaction_is_rolled_back(self):
        with self.assertRaises(RuntimeError):
            with db.transaction(self.conn):
                self.conn.execute("UPDATE courts SET status = 'maintenance'")
                raise RuntimeError("simulated failure")
        self.assertEqual(self.count("SELECT COUNT(*) FROM courts WHERE status = 'active'"), 4)

    def test_schema_constraints(self):
        import sqlite3
        bad_rows = (
            "INSERT INTO bookings (reference, court_id, customer_name, phone, booking_date,"
            " start_hour, end_hour, price, created_at, updated_at)"
            " VALUES ('A', 1, 'n', 'p', '2030-01-01', 18, 17, 10, 'x', 'x')",   # end before start
            "INSERT INTO bookings (reference, court_id, customer_name, phone, booking_date,"
            " start_hour, end_hour, price, created_at, updated_at)"
            " VALUES ('B', 99, 'n', 'p', '2030-01-01', 10, 11, 10, 'x', 'x')",  # unknown court
            "INSERT INTO transactions (reference, booking_id, kind, method, amount, status,"
            " created_at) VALUES ('T', 1, 'payment', 'cash', -5, 'captured', 'x')",  # negative
        )
        for sql in bad_rows:
            with self.subTest(sql=sql[-60:]):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.conn.execute(sql)

    def test_in_memory_database_supported(self):
        conn = db.connect(":memory:")
        db.init_db(conn)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM courts").fetchone()[0], 5)
        conn.close()


if __name__ == "__main__":
    unittest.main()
