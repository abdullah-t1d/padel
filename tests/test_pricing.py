"""Unit tests: automatic SAR price calculation."""

import unittest

from padel_desk import pricing


class PricingTests(unittest.TestCase):
    def test_off_peak_only(self):
        total, lines = pricing.calculate_price(120, 150, 8, 2)
        self.assertEqual(total, 240)
        self.assertEqual([line["peak"] for line in lines], [False, False])

    def test_peak_only(self):
        total, _ = pricing.calculate_price(90, 110, 18, 3)
        self.assertEqual(total, 330)

    def test_booking_crossing_into_peak(self):
        # 16:00 off-peak + 17:00 and 18:00 peak
        total, lines = pricing.calculate_price(120, 150, 16, 3)
        self.assertEqual(total, 120 + 150 + 150)
        self.assertEqual([line["hour"] for line in lines], [16, 17, 18])

    def test_peak_boundary_hour(self):
        self.assertFalse(pricing.is_peak(16))
        self.assertTrue(pricing.is_peak(17))

    def test_last_hour_of_day(self):
        total, _ = pricing.calculate_price(90, 110, 23, 1)
        self.assertEqual(total, 110)

    def test_out_of_range_input_rejected(self):
        for start, duration in ((16, 0), (16, 5), (7, 1), (22, 3)):
            with self.subTest(start=start, duration=duration):
                with self.assertRaises(ValueError):
                    pricing.calculate_price(90, 110, start, duration)

    def test_format_sar(self):
        self.assertEqual(pricing.format_sar(1250), "SAR 1,250")
        self.assertEqual(pricing.format_sar(0), "SAR 0")


if __name__ == "__main__":
    unittest.main()
