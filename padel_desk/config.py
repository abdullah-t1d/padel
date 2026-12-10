"""Business rules and constants shared by every module."""

CURRENCY = "SAR"

# Opening hours. A booking may start at OPEN_HOUR at the earliest and must
# finish by CLOSE_HOUR (24 means midnight).
OPEN_HOUR = 8
CLOSE_HOUR = 24

# Reservations are made in whole hours.
MIN_DURATION = 1
MAX_DURATION = 4

# Hours that start at or after PEAK_START_HOUR are charged at the peak rate.
PEAK_START_HOUR = 17

# Customers may book at most this many days ahead.
MAX_DAYS_AHEAD = 60

NAME_MIN_LENGTH = 2
NAME_MAX_LENGTH = 60
NOTES_MAX_LENGTH = 200

# Simulated payment methods. No card or bank details are ever collected.
PAYMENT_METHODS = {
    "cash": "Cash at front desk",
    "card": "Card terminal (simulated)",
    "transfer": "Bank transfer (simulated)",
}

BOOKING_STATUSES = ("confirmed", "cancelled")
PAYMENT_STATUSES = ("unpaid", "paid", "refunded")

HOURS_PER_DAY = CLOSE_HOUR - OPEN_HOUR
