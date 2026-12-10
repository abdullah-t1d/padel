"""Server-side validation of all user input.

Every clean_* helper returns a (value, error) pair. ``error`` is None when the
value is valid, otherwise it is a message that can be shown next to the field.
"""

import re
from datetime import date, datetime, time, timedelta

from . import config
from .errors import ValidationError

DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
NAME_PATTERN = re.compile(r"^[A-Za-z؀-ۿ][A-Za-z؀-ۿ .'-]*$")
PHONE_PATTERN = re.compile(r"^(?:05\d{8}|\+9665\d{8})$")
INT_PATTERN = re.compile(r"^\d{1,3}$")


def _text(raw):
    """Return a stripped string for any raw form value (None becomes '')."""
    return "" if raw is None else str(raw).strip()


def clean_int(raw, label):
    """Parse a small non-negative integer submitted as text."""
    text = _text(raw)
    if not INT_PATTERN.match(text):
        return None, f"{label} must be a whole number."
    return int(text), None


def clean_name(raw):
    name = " ".join(_text(raw).split())
    if len(name) < config.NAME_MIN_LENGTH:
        return None, "Customer name is required (at least 2 characters)."
    if len(name) > config.NAME_MAX_LENGTH:
        return None, f"Customer name must not exceed {config.NAME_MAX_LENGTH} characters."
    if not NAME_PATTERN.match(name):
        return None, "Customer name may contain only letters, spaces, apostrophes, dots and hyphens."
    return name, None


def clean_phone(raw):
    phone = re.sub(r"[\s-]", "", _text(raw))
    if not PHONE_PATTERN.match(phone):
        return None, "Enter a Saudi mobile number such as 0551234567 or +966551234567."
    return phone, None


def clean_notes(raw):
    notes = " ".join(_text(raw).split())
    if len(notes) > config.NOTES_MAX_LENGTH:
        return None, f"Notes must not exceed {config.NOTES_MAX_LENGTH} characters."
    return notes, None


def parse_date(raw):
    """Parse a strict YYYY-MM-DD string; return None when malformed."""
    text = _text(raw)
    if not DATE_PATTERN.match(text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def clean_booking_date(raw, today):
    value = parse_date(raw)
    if value is None:
        return None, "Enter a valid date in the format YYYY-MM-DD."
    if value < today:
        return None, "Bookings cannot be made for past dates."
    if value > today + timedelta(days=config.MAX_DAYS_AHEAD):
        return None, f"Bookings can be made at most {config.MAX_DAYS_AHEAD} days ahead."
    return value, None


def clean_start_hour(raw):
    hour, error = clean_int(raw, "Start time")
    if error:
        return None, error
    if hour < config.OPEN_HOUR or hour >= config.CLOSE_HOUR:
        return None, (f"Start time must be between {config.OPEN_HOUR:02d}:00 "
                      f"and {config.CLOSE_HOUR - 1:02d}:00.")
    return hour, None


def clean_duration(raw):
    hours, error = clean_int(raw, "Duration")
    if error:
        return None, error
    if hours < config.MIN_DURATION or hours > config.MAX_DURATION:
        return None, f"Duration must be {config.MIN_DURATION} to {config.MAX_DURATION} hours."
    return hours, None


def schedule_errors(cleaned, now):
    """Check the rules that combine the date, start time and duration."""
    start = cleaned["start_hour"]
    if start + cleaned["duration"] > config.CLOSE_HOUR:
        return {"duration": "The reservation must finish by midnight (24:00)."}
    starts_at = datetime.combine(cleaned["booking_date"], time(start))
    if starts_at <= now:
        return {"start_hour": "This time has already started or passed today."}
    return {}


def validate_booking(form, now):
    """Validate a booking form and return cleaned values.

    ``now`` is the current local datetime; it is injected so that the rules
    about past dates and elapsed hours can be tested deterministically.
    Raises ValidationError with per-field messages when any rule fails.
    """
    errors = {}
    cleaned = {}
    checks = (
        ("customer_name", clean_name(form.get("customer_name"))),
        ("phone", clean_phone(form.get("phone"))),
        ("notes", clean_notes(form.get("notes"))),
        ("court_id", clean_int(form.get("court_id"), "Court")),
        ("booking_date", clean_booking_date(form.get("booking_date"), now.date())),
        ("start_hour", clean_start_hour(form.get("start_hour"))),
        ("duration", clean_duration(form.get("duration"))),
    )
    for field, (value, error) in checks:
        if error:
            errors[field] = error
        else:
            cleaned[field] = value
    if not errors:
        errors = schedule_errors(cleaned, now)
    if errors:
        raise ValidationError("Please correct the highlighted fields.", errors)
    cleaned["end_hour"] = cleaned["start_hour"] + cleaned["duration"]
    cleaned["booking_date"] = cleaned["booking_date"].isoformat()
    return cleaned


def clean_payment_method(raw):
    method = _text(raw)
    if method not in config.PAYMENT_METHODS:
        raise ValidationError("Choose a valid simulated payment method.",
                              {"method": "Choose a valid simulated payment method."})
    return method


def clean_filters(query):
    """Validate search and filter parameters for the bookings list."""
    filters = {"q": _text(query.get("q"))[:60]}
    status = _text(query.get("status"))
    payment = _text(query.get("payment"))
    filters["status"] = status if status in config.BOOKING_STATUSES else ""
    filters["payment"] = payment if payment in config.PAYMENT_STATUSES else ""
    court, error = clean_int(query.get("court"), "Court")
    filters["court"] = court if error is None else None
    for key in ("date_from", "date_to"):
        parsed = parse_date(query.get(key))
        filters[key] = parsed.isoformat() if parsed else ""
    return filters


def clean_date_range(query, default_from, default_to):
    """Return a validated (from, to) pair of dates for reports."""
    start = parse_date(query.get("from")) or default_from
    end = parse_date(query.get("to")) or default_to
    if start > end:
        start, end = end, start
    if (end - start).days > 366:
        start = end - timedelta(days=366)
    return start, end
