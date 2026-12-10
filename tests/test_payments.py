"""Service tests: simulated payments, duplicate prevention and refunds."""

import sqlite3
import unittest

from padel_desk import bookings, payments
from padel_desk.errors import NotFoundError, PaymentError, ValidationError
from tests.helpers import FIXED_NOW, DatabaseTestCase, booking_form


class PaymentTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.booking = bookings.create_booking(self.conn, booking_form(), FIXED_NOW)

    def test_successful_payment(self):
        txn = payments.process_payment(self.conn, self.booking["id"], "card", now=FIXED_NOW)
        self.assertEqual(txn["reference"], "TX-000001")
        self.assertEqual(txn["amount"], self.booking["price"])
        self.assertEqual(txn["status"], "captured")
        self.assertEqual(txn["booking_reference"], "PD-00001")
        self.assertEqual(bookings.get_booking(self.conn, self.booking["id"])["payment_status"], "paid")
        self.assertEqual(self.count("SELECT COUNT(*) FROM activity_log"
                                    " WHERE action = 'payment_captured'"), 1)

    def test_duplicate_payment_rejected(self):
        payments.process_payment(self.conn, self.booking["id"], "card", now=FIXED_NOW)
        with self.assertRaises(PaymentError) as ctx:
            payments.process_payment(self.conn, self.booking["id"], "cash", now=FIXED_NOW)
        self.assertIn("already been paid", ctx.exception.message)
        self.assertEqual(self.count("SELECT COUNT(*) FROM transactions"), 1)

    def test_repeated_submission_with_same_key_is_idempotent(self):
        first = payments.process_payment(self.conn, self.booking["id"], "card", "key-1", FIXED_NOW)
        second = payments.process_payment(self.conn, self.booking["id"], "card", "key-1", FIXED_NOW)
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(self.count("SELECT COUNT(*) FROM transactions"), 1)

    def test_unique_index_blocks_second_captured_payment(self):
        payments.process_payment(self.conn, self.booking["id"], "card", now=FIXED_NOW)
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO transactions (reference, booking_id, kind, method, amount, status,"
                " created_at) VALUES ('TX-X', ?, 'payment', 'cash', 10, 'captured', 'now')",
                (self.booking["id"],))

    def test_cancelled_booking_cannot_be_paid(self):
        bookings.cancel_booking(self.conn, self.booking["id"], FIXED_NOW)
        with self.assertRaises(PaymentError):
            payments.process_payment(self.conn, self.booking["id"], "cash", now=FIXED_NOW)

    def test_unknown_booking_and_method(self):
        with self.assertRaises(NotFoundError):
            payments.process_payment(self.conn, 404, "cash", now=FIXED_NOW)
        with self.assertRaises(ValidationError):
            payments.process_payment(self.conn, self.booking["id"], "crypto", now=FIXED_NOW)
        self.assertEqual(self.count("SELECT COUNT(*) FROM transactions"), 0)

    def test_get_unknown_transaction(self):
        with self.assertRaises(NotFoundError):
            payments.get_transaction(self.conn, 1)


class RefundTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.booking = bookings.create_booking(self.conn, booking_form(duration=3), FIXED_NOW)
        self.payment = payments.process_payment(self.conn, self.booking["id"], "transfer",
                                                now=FIXED_NOW)

    def test_cancelling_paid_booking_refunds_exact_amount(self):
        cancelled = bookings.cancel_booking(self.conn, self.booking["id"], FIXED_NOW)
        self.assertEqual(cancelled["payment_status"], "refunded")
        refund = self.conn.execute("SELECT * FROM transactions WHERE kind = 'refund'").fetchone()
        self.assertEqual(refund["amount"], self.payment["amount"])
        self.assertEqual(refund["related_id"], self.payment["id"])
        self.assertEqual(refund["method"], "transfer")
        original = payments.get_transaction(self.conn, self.payment["id"])
        self.assertEqual(original["status"], "refunded")

    def test_refund_is_logged(self):
        bookings.cancel_booking(self.conn, self.booking["id"], FIXED_NOW)
        actions = [row[0] for row in self.conn.execute(
            "SELECT action FROM activity_log ORDER BY id")]
        self.assertEqual(actions, ["booking_created", "payment_captured", "payment_refunded",
                                   "booking_cancelled"])

    def test_refund_without_captured_payment_returns_none(self):
        other = bookings.create_booking(self.conn, booking_form(court_id=2), FIXED_NOW)
        self.assertIsNone(payments.refund_captured_payment(self.conn, other["id"], FIXED_NOW, "test"))

    def test_list_transactions_filters(self):
        bookings.cancel_booking(self.conn, self.booking["id"], FIXED_NOW)
        self.assertEqual(len(payments.list_transactions(self.conn)), 2)
        self.assertEqual(len(payments.list_transactions(self.conn, "refund")), 1)
        day = FIXED_NOW.date().isoformat()
        self.assertEqual(len(payments.list_transactions(self.conn, "", day, day)), 2)
        self.assertEqual(len(payments.list_transactions(self.conn, "", "2031-01-01")), 0)


if __name__ == "__main__":
    unittest.main()
