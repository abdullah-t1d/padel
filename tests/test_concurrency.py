"""Concurrency tests: simultaneous booking and payment attempts.

Each thread uses its own database connection, as the threaded web server
does. A barrier releases all threads at the same moment.
"""

import threading
import unittest
from unittest import mock

from padel_desk import bookings, db, payments
from padel_desk.errors import ConflictError, PaymentError
from tests.helpers import FIXED_NOW, DatabaseTestCase, booking_form

THREADS = 12


def run_concurrently(target, count=THREADS):
    barrier = threading.Barrier(count)
    outcomes = []
    lock = threading.Lock()

    def worker(index):
        barrier.wait()
        try:
            result = ("ok", target(index))
        except Exception as exc:  # collect every outcome for assertions
            result = ("error", exc)
        with lock:
            outcomes.append(result)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    return outcomes


class ConcurrentBookingTests(DatabaseTestCase):
    def test_only_one_of_many_simultaneous_bookings_for_a_slot_succeeds(self):
        def attempt(index):
            conn = db.connect(self.db_path)
            try:
                return bookings.create_booking(
                    conn, booking_form(customer_name=f"Player {chr(65 + index)}"), FIXED_NOW)
            finally:
                conn.close()

        outcomes = run_concurrently(attempt)
        successes = [o for o in outcomes if o[0] == "ok"]
        errors = [o[1] for o in outcomes if o[0] == "error"]
        self.assertEqual(len(successes), 1)
        self.assertEqual(len(errors), THREADS - 1)
        self.assertTrue(all(isinstance(e, ConflictError) for e in errors), errors)
        self.assertEqual(self.count("SELECT COUNT(*) FROM bookings"), 1)

    def test_simultaneous_bookings_for_different_slots_all_succeed(self):
        def attempt(index):
            conn = db.connect(self.db_path)
            try:
                court = 1 + index % 4
                start = 8 + 2 * (index // 4)
                return bookings.create_booking(
                    conn, booking_form(court_id=court, start_hour=start, duration=2), FIXED_NOW)
            finally:
                conn.close()

        outcomes = run_concurrently(attempt)
        self.assertTrue(all(o[0] == "ok" for o in outcomes), outcomes)
        refs = {o[1]["reference"] for o in outcomes}
        self.assertEqual(len(refs), THREADS)  # references are unique


class ConcurrentPaymentTests(DatabaseTestCase):
    def test_only_one_of_many_simultaneous_payments_is_captured(self):
        booking = bookings.create_booking(self.conn, booking_form(), FIXED_NOW)

        def attempt(index):
            conn = db.connect(self.db_path)
            try:
                return payments.process_payment(conn, booking["id"], "card",
                                                f"key-{index}", FIXED_NOW)
            finally:
                conn.close()

        outcomes = run_concurrently(attempt)
        successes = [o for o in outcomes if o[0] == "ok"]
        errors = [o[1] for o in outcomes if o[0] == "error"]
        self.assertEqual(len(successes), 1)
        self.assertTrue(all(isinstance(e, PaymentError) for e in errors), errors)
        self.assertEqual(self.count("SELECT COUNT(*) FROM transactions WHERE kind = 'payment'"), 1)

    def test_simultaneous_cancel_requests_refund_once(self):
        booking = bookings.create_booking(self.conn, booking_form(), FIXED_NOW)
        payments.process_payment(self.conn, booking["id"], "cash", now=FIXED_NOW)

        def attempt(index):
            conn = db.connect(self.db_path)
            try:
                return bookings.cancel_booking(conn, booking["id"], FIXED_NOW)
            finally:
                conn.close()

        outcomes = run_concurrently(attempt, 6)
        self.assertEqual(sum(1 for o in outcomes if o[0] == "ok"), 1)
        self.assertEqual(self.count("SELECT COUNT(*) FROM transactions WHERE kind = 'refund'"), 1)


class DefenceInDepthTests(DatabaseTestCase):
    """If the application-level check is bypassed (as in a lost race), the
    database constraints still reject the write and the user gets a clear
    message instead of a server error."""

    def test_trigger_converts_missed_overlap_into_conflict_error(self):
        bookings.create_booking(self.conn, booking_form(), FIXED_NOW)
        with mock.patch.object(bookings, "find_conflicts", return_value=[]):
            with self.assertRaises(ConflictError) as ctx:
                bookings.create_booking(self.conn, booking_form(), FIXED_NOW)
        self.assertIn("just reserved", ctx.exception.message)

    def test_trigger_protects_edits_too(self):
        bookings.create_booking(self.conn, booking_form(start_hour=18), FIXED_NOW)
        other = bookings.create_booking(self.conn, booking_form(start_hour=10), FIXED_NOW)
        with mock.patch.object(bookings, "find_conflicts", return_value=[]):
            with self.assertRaises(ConflictError):
                bookings.update_booking(self.conn, other["id"], booking_form(start_hour=18),
                                        FIXED_NOW)

    def test_unique_index_converts_missed_duplicate_into_payment_error(self):
        booking = bookings.create_booking(self.conn, booking_form(), FIXED_NOW)
        payments.process_payment(self.conn, booking["id"], "cash", now=FIXED_NOW)
        # Simulate a stale read: the booking looks unpaid although a payment exists.
        self.conn.execute("UPDATE bookings SET payment_status = 'unpaid' WHERE id = ?",
                          (booking["id"],))
        with self.assertRaises(PaymentError) as ctx:
            payments.process_payment(self.conn, booking["id"], "card", now=FIXED_NOW)
        self.assertIn("Duplicate payment was blocked", ctx.exception.message)


if __name__ == "__main__":
    unittest.main()
