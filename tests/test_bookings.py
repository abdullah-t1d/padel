"""Service tests: creating, editing, searching and cancelling bookings."""

import sqlite3
import unittest
from datetime import timedelta

from padel_desk import bookings, payments
from padel_desk.errors import ConflictError, NotFoundError, ValidationError
from tests.helpers import FIXED_NOW, TODAY, TOMORROW, DatabaseTestCase, booking_form


class CreateBookingTests(DatabaseTestCase):
    def test_valid_booking_is_stored_confirmed_and_unpaid(self):
        booking = bookings.create_booking(self.conn, booking_form(), FIXED_NOW)
        self.assertEqual(booking["reference"], "PD-00001")
        self.assertEqual(booking["status"], "confirmed")
        self.assertEqual(booking["payment_status"], "unpaid")
        self.assertEqual(booking["price"], 120 + 150)  # 16:00 off-peak, 17:00 peak on Court 01
        self.assertEqual(self.count("SELECT COUNT(*) FROM activity_log"
                                    " WHERE action = 'booking_created'"), 1)

    def test_invalid_booking_is_not_stored(self):
        with self.assertRaises(ValidationError):
            bookings.create_booking(self.conn, booking_form(phone="x"), FIXED_NOW)
        self.assertEqual(self.count("SELECT COUNT(*) FROM bookings"), 0)
        self.assertEqual(self.count("SELECT COUNT(*) FROM activity_log"), 0)

    def test_unknown_court_rejected(self):
        with self.assertRaises(ValidationError) as ctx:
            bookings.create_booking(self.conn, booking_form(court_id=99), FIXED_NOW)
        self.assertIn("court_id", ctx.exception.field_errors)

    def test_court_under_maintenance_rejected(self):
        with self.assertRaises(ValidationError) as ctx:
            bookings.create_booking(self.conn, booking_form(court_id=5), FIXED_NOW)
        self.assertIn("maintenance", ctx.exception.message)


class OverlapTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.first = bookings.create_booking(self.conn, booking_form(start_hour=16, duration=2),
                                             FIXED_NOW)

    def test_exact_overlap_rejected(self):
        with self.assertRaises(ConflictError) as ctx:
            bookings.create_booking(self.conn, booking_form(start_hour=16, duration=2), FIXED_NOW)
        self.assertIn("PD-00001", ctx.exception.message)

    def test_partial_overlaps_rejected(self):
        for start, duration in ((15, 2), (17, 1), (17, 3), (14, 4), (16, 1)):
            with self.subTest(start=start, duration=duration):
                with self.assertRaises(ConflictError):
                    bookings.create_booking(self.conn, booking_form(start_hour=start,
                                                                    duration=duration), FIXED_NOW)
        self.assertEqual(self.count("SELECT COUNT(*) FROM bookings"), 1)

    def test_adjacent_bookings_allowed(self):
        before = bookings.create_booking(self.conn, booking_form(start_hour=14, duration=2), FIXED_NOW)
        after = bookings.create_booking(self.conn, booking_form(start_hour=18, duration=2), FIXED_NOW)
        self.assertEqual((before["end_hour"], after["start_hour"]), (16, 18))

    def test_same_time_other_court_or_day_allowed(self):
        bookings.create_booking(self.conn, booking_form(court_id=2), FIXED_NOW)
        other_day = (TODAY + timedelta(days=2)).isoformat()
        bookings.create_booking(self.conn, booking_form(booking_date=other_day), FIXED_NOW)
        self.assertEqual(self.count("SELECT COUNT(*) FROM bookings"), 3)

    def test_find_conflicts_excludes_the_booking_itself(self):
        found = bookings.find_conflicts(self.conn, 1, TOMORROW, 16, 18)
        self.assertEqual([row["id"] for row in found], [self.first["id"]])
        self.assertEqual(bookings.find_conflicts(self.conn, 1, TOMORROW, 16, 18,
                                                 exclude_id=self.first["id"]), [])

    def test_database_trigger_blocks_overlap_written_directly(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO bookings (reference, court_id, customer_name, phone, booking_date,"
                " start_hour, end_hour, price, created_at, updated_at)"
                " VALUES ('X', 1, 'Direct Insert', '0550000000', ?, 17, 19, 100, 'now', 'now')",
                (TOMORROW,))

    def test_cancelled_slot_is_released(self):
        bookings.cancel_booking(self.conn, self.first["id"], FIXED_NOW)
        again = bookings.create_booking(self.conn, booking_form(start_hour=16, duration=2), FIXED_NOW)
        self.assertEqual(again["status"], "confirmed")


class EditBookingTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.booking = bookings.create_booking(self.conn, booking_form(), FIXED_NOW)

    def test_edit_moves_booking_and_recalculates_price(self):
        updated = bookings.update_booking(self.conn, self.booking["id"],
                                          booking_form(court_id=3, start_hour=10, duration=3),
                                          FIXED_NOW)
        self.assertEqual((updated["court_id"], updated["start_hour"], updated["end_hour"]), (3, 10, 13))
        self.assertEqual(updated["price"], 3 * 90)
        self.assertEqual(updated["reference"], self.booking["reference"])

    def test_edit_within_own_slot_is_not_a_conflict(self):
        updated = bookings.update_booking(self.conn, self.booking["id"],
                                          booking_form(start_hour=17, duration=1), FIXED_NOW)
        self.assertEqual(updated["start_hour"], 17)

    def test_edit_into_another_booking_rejected(self):
        bookings.create_booking(self.conn, booking_form(start_hour=19, duration=2), FIXED_NOW)
        with self.assertRaises(ConflictError):
            bookings.update_booking(self.conn, self.booking["id"],
                                    booking_form(start_hour=18, duration=2), FIXED_NOW)
        unchanged = bookings.get_booking(self.conn, self.booking["id"])
        self.assertEqual(unchanged["start_hour"], 16)

    def test_paid_edit_with_new_price_refunds_payment(self):
        payments.process_payment(self.conn, self.booking["id"], "card", now=FIXED_NOW)
        updated = bookings.update_booking(self.conn, self.booking["id"],
                                          booking_form(start_hour=18, duration=3), FIXED_NOW)
        self.assertEqual(updated["payment_status"], "unpaid")
        self.assertEqual(updated["price"], 450)
        refund = self.conn.execute("SELECT * FROM transactions WHERE kind = 'refund'").fetchone()
        self.assertEqual(refund["amount"], 270)
        # the new amount can now be paid
        payments.process_payment(self.conn, self.booking["id"], "cash", now=FIXED_NOW)
        self.assertEqual(bookings.get_booking(self.conn, self.booking["id"])["payment_status"], "paid")

    def test_paid_edit_with_same_price_keeps_payment(self):
        payments.process_payment(self.conn, self.booking["id"], "card", now=FIXED_NOW)
        updated = bookings.update_booking(self.conn, self.booking["id"],
                                          booking_form(court_id=2, customer_name="New Name"),
                                          FIXED_NOW)
        self.assertEqual(updated["payment_status"], "paid")
        self.assertEqual(self.count("SELECT COUNT(*) FROM transactions WHERE kind = 'refund'"), 0)

    def test_cancelled_booking_cannot_be_edited(self):
        bookings.cancel_booking(self.conn, self.booking["id"], FIXED_NOW)
        with self.assertRaises(ValidationError):
            bookings.update_booking(self.conn, self.booking["id"], booking_form(), FIXED_NOW)

    def test_started_booking_cannot_be_edited(self):
        later = FIXED_NOW + timedelta(days=1, hours=6)  # tomorrow 16:30
        with self.assertRaises(ValidationError) as ctx:
            bookings.update_booking(self.conn, self.booking["id"],
                                    booking_form(booking_date=(TODAY + timedelta(days=3)).isoformat()),
                                    later)
        self.assertIn("already started", ctx.exception.message)


class CancelBookingTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.booking = bookings.create_booking(self.conn, booking_form(), FIXED_NOW)

    def test_cancel_unpaid_booking(self):
        cancelled = bookings.cancel_booking(self.conn, self.booking["id"], FIXED_NOW)
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(cancelled["payment_status"], "unpaid")
        self.assertIsNotNone(cancelled["cancelled_at"])
        self.assertEqual(self.count("SELECT COUNT(*) FROM transactions"), 0)

    def test_cancel_twice_rejected(self):
        bookings.cancel_booking(self.conn, self.booking["id"], FIXED_NOW)
        with self.assertRaises(ValidationError):
            bookings.cancel_booking(self.conn, self.booking["id"], FIXED_NOW)

    def test_cancel_started_booking_rejected(self):
        with self.assertRaises(ValidationError):
            bookings.cancel_booking(self.conn, self.booking["id"],
                                    FIXED_NOW + timedelta(days=1, hours=6))

    def test_cancel_unknown_booking(self):
        with self.assertRaises(NotFoundError):
            bookings.cancel_booking(self.conn, 999, FIXED_NOW)


class SearchAndAvailabilityTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.a = bookings.create_booking(self.conn, booking_form(customer_name="Sara Alharbi"), FIXED_NOW)
        self.b = bookings.create_booking(self.conn, booking_form(customer_name="Omar Alghamdi",
                                                                 court_id=3, phone="0559999999"),
                                         FIXED_NOW)
        bookings.cancel_booking(self.conn, self.b["id"], FIXED_NOW)

    def test_search_by_name_reference_and_phone(self):
        self.assertEqual([r["id"] for r in bookings.search_bookings(self.conn, {"q": "sara"})],
                         [self.a["id"]])
        self.assertEqual(len(bookings.search_bookings(self.conn, {"q": "PD-00002"})), 1)
        self.assertEqual(len(bookings.search_bookings(self.conn, {"q": "0559999"})), 1)

    def test_filters(self):
        self.assertEqual(len(bookings.search_bookings(self.conn, {"status": "cancelled"})), 1)
        self.assertEqual(len(bookings.search_bookings(self.conn, {"payment": "unpaid"})), 2)
        self.assertEqual(len(bookings.search_bookings(self.conn, {"court": 3})), 1)
        self.assertEqual(len(bookings.search_bookings(self.conn, {"date_from": TOMORROW,
                                                                  "date_to": TOMORROW})), 2)
        self.assertEqual(bookings.search_bookings(self.conn, {"date_to": TODAY.isoformat()}), [])

    def test_availability_grid_states(self):
        grid = {row["court"]["id"]: row for row in bookings.availability(self.conn, TOMORROW, FIXED_NOW)}
        states = {slot["hour"]: slot["state"] for slot in grid[1]["slots"]}
        self.assertEqual(states[16], "booked")
        self.assertEqual(states[17], "booked")
        self.assertEqual(states[18], "available")
        self.assertEqual(grid[1]["free"], 14)
        self.assertEqual(grid[3]["free"], 16)  # cancelled booking released its slots
        self.assertTrue(all(s["state"] == "maintenance" for s in grid[5]["slots"]))

    def test_availability_marks_past_hours_today(self):
        grid = bookings.availability(self.conn, TODAY.isoformat(), FIXED_NOW)
        states = {slot["hour"]: slot["state"] for slot in grid[0]["slots"]}
        self.assertEqual(states[10], "past")
        self.assertEqual(states[11], "available")


if __name__ == "__main__":
    unittest.main()
