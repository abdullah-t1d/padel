"""Unit tests: server-side input validation, including boundary values."""

import unittest
from datetime import timedelta

from padel_desk import validation
from padel_desk.errors import ValidationError
from tests.helpers import FIXED_NOW, TODAY, booking_form


class ValidBookingTests(unittest.TestCase):
    def test_valid_booking_is_cleaned(self):
        data = validation.validate_booking(booking_form(customer_name="  Sara   Alharbi "), FIXED_NOW)
        self.assertEqual(data["customer_name"], "Sara Alharbi")
        self.assertEqual(data["start_hour"], 16)
        self.assertEqual(data["end_hour"], 18)
        self.assertEqual(data["court_id"], 1)

    def test_phone_formats_are_normalised(self):
        for raw, expected in (("055 123 4567", "0551234567"), ("+966-55-123-4567", "+966551234567")):
            data = validation.validate_booking(booking_form(phone=raw), FIXED_NOW)
            self.assertEqual(data["phone"], expected)

    def test_arabic_name_is_accepted(self):
        data = validation.validate_booking(booking_form(customer_name="سارة الحربي"), FIXED_NOW)
        self.assertEqual(data["customer_name"], "سارة الحربي")


class InvalidBookingTests(unittest.TestCase):
    def assert_field_error(self, field, **overrides):
        with self.assertRaises(ValidationError) as ctx:
            validation.validate_booking(booking_form(**overrides), FIXED_NOW)
        self.assertIn(field, ctx.exception.field_errors)
        return ctx.exception

    def test_missing_fields_are_reported_together(self):
        with self.assertRaises(ValidationError) as ctx:
            validation.validate_booking({}, FIXED_NOW)
        self.assertEqual(set(ctx.exception.field_errors),
                         {"customer_name", "phone", "court_id", "booking_date",
                          "start_hour", "duration"})
        self.assertEqual(ctx.exception.message, "Please correct the highlighted fields.")

    def test_invalid_names(self):
        for name in ("", "A", "x" * 61, "Robert'); DROP TABLE bookings;--", "<script>", "John3"):
            with self.subTest(name=name):
                self.assert_field_error("customer_name", customer_name=name)

    def test_invalid_phones(self):
        for phone in ("", "12345", "0451234567", "05512345678", "+96655123456", "abcdefghij"):
            with self.subTest(phone=phone):
                self.assert_field_error("phone", phone=phone)

    def test_invalid_dates(self):
        for value in ("", "15/01/2030", "2030-02-30", "20300116", "2030-1-16", "tomorrow"):
            with self.subTest(value=value):
                self.assert_field_error("booking_date", booking_date=value)

    def test_past_date_rejected(self):
        error = self.assert_field_error("booking_date",
                                        booking_date=(TODAY - timedelta(days=1)).isoformat())
        self.assertIn("past", error.field_errors["booking_date"])

    def test_non_numeric_values_rejected(self):
        self.assert_field_error("court_id", court_id="one")
        self.assert_field_error("start_hour", start_hour="16:00")
        self.assert_field_error("duration", duration="-1")
        self.assert_field_error("duration", duration="1.5")

    def test_notes_too_long(self):
        self.assert_field_error("notes", notes="n" * 201)


class BoundaryTests(unittest.TestCase):
    """Boundary value analysis on every numeric and length rule."""

    def valid(self, **overrides):
        return validation.validate_booking(booking_form(**overrides), FIXED_NOW)

    def invalid(self, field, **overrides):
        with self.assertRaises(ValidationError) as ctx:
            validation.validate_booking(booking_form(**overrides), FIXED_NOW)
        self.assertIn(field, ctx.exception.field_errors)

    def test_opening_hour_boundaries(self):
        self.invalid("start_hour", start_hour=7, duration=1)
        self.assertEqual(self.valid(start_hour=8, duration=1)["start_hour"], 8)
        self.assertEqual(self.valid(start_hour=23, duration=1)["end_hour"], 24)
        self.invalid("start_hour", start_hour=24, duration=1)

    def test_closing_time_boundary(self):
        self.assertEqual(self.valid(start_hour=20, duration=4)["end_hour"], 24)
        self.invalid("duration", start_hour=21, duration=4)
        self.invalid("duration", start_hour=23, duration=2)

    def test_duration_boundaries(self):
        self.invalid("duration", duration=0)
        self.assertEqual(self.valid(duration=1)["end_hour"], 17)
        self.assertEqual(self.valid(duration=4)["end_hour"], 20)
        self.invalid("duration", duration=5)

    def test_days_ahead_boundaries(self):
        self.valid(booking_date=(TODAY + timedelta(days=60)).isoformat())
        self.invalid("booking_date", booking_date=(TODAY + timedelta(days=61)).isoformat())

    def test_same_day_elapsed_hours(self):
        # FIXED_NOW is 10:30, so 10:00 has started and 11:00 is the first valid hour.
        self.invalid("start_hour", booking_date=TODAY.isoformat(), start_hour=10, duration=1)
        self.assertEqual(self.valid(booking_date=TODAY.isoformat(), start_hour=11)["start_hour"], 11)

    def test_name_length_boundaries(self):
        self.invalid("customer_name", customer_name="A")
        self.valid(customer_name="Al")
        self.valid(customer_name="A" * 60)
        self.invalid("customer_name", customer_name="A" * 61)

    def test_notes_length_boundary(self):
        self.valid(notes="n" * 200)


class FilterValidationTests(unittest.TestCase):
    def test_unknown_filter_values_are_ignored(self):
        filters = validation.clean_filters({"status": "deleted", "payment": "x", "court": "abc",
                                            "date_from": "2030-13-01", "q": " Sara "})
        self.assertEqual(filters, {"q": "Sara", "status": "", "payment": "", "court": None,
                                   "date_from": "", "date_to": ""})

    def test_date_range_is_ordered_and_bounded(self):
        start, end = validation.clean_date_range({"from": "2030-03-01", "to": "2030-01-01"},
                                                 TODAY, TODAY)
        self.assertLess(start, end)
        start, end = validation.clean_date_range({"from": "2020-01-01", "to": "2030-01-01"},
                                                 TODAY, TODAY)
        self.assertEqual((end - start).days, 366)

    def test_payment_method_must_be_known(self):
        self.assertEqual(validation.clean_payment_method("cash"), "cash")
        with self.assertRaises(ValidationError):
            validation.clean_payment_method("bitcoin")


if __name__ == "__main__":
    unittest.main()
