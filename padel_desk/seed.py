"""Fictional demonstration data.

All names and phone numbers are invented. Records are created through the
normal service functions with an injected clock, so the activity log, the
transaction ledger and every statistic remain consistent with the rules.
"""

import random
from datetime import datetime, timedelta

from . import bookings, payments
from .errors import DomainError

FIRST_NAMES = ("Ahmed", "Sara", "Khalid", "Noura", "Faisal", "Lama", "Omar", "Reem",
               "Yousef", "Hala", "Majed", "Dana", "Turki", "Jood", "Nasser", "Rana")
LAST_NAMES = ("Alharbi", "Alzahrani", "Alghamdi", "Alqahtani", "Alotaibi", "Alshehri",
              "Almutairi", "Aldossary", "Alsulami", "Alamri")
METHODS = ("cash", "card", "transfer")


def seed_demo_data(conn, now=None, seed=415):
    """Populate an empty database with about five weeks of activity."""
    if conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0]:
        return 0
    now = now if now is not None else datetime.now()
    today = now.date()
    rng = random.Random(seed)
    created = 0
    for offset in range(-24, 11):
        day = today + timedelta(days=offset)
        booked_at = datetime.combine(day - timedelta(days=rng.randint(1, 4)),
                                     datetime.min.time()).replace(hour=rng.randint(9, 21))
        booked_at = min(booked_at, now - timedelta(minutes=5))
        for _ in range(rng.randint(2, 6)):
            created += _seed_one(conn, rng, day, booked_at, now)
    return created


def _seed_one(conn, rng, day, booked_at, now):
    form = {
        "customer_name": f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}",
        "phone": "05" + "".join(str(rng.randint(0, 9)) for _ in range(8)),
        "court_id": str(rng.choice((1, 1, 2, 2, 3, 4))),
        "booking_date": day.isoformat(),
        "start_hour": str(rng.choice((8, 10, 14, 16, 17, 18, 19, 20, 21, 22))),
        "duration": str(rng.choice((1, 2, 2, 2, 3))),
        "notes": "",
    }
    try:
        booking = bookings.create_booking(conn, form, now=booked_at)
    except DomainError:
        return 0
    roll = rng.random()
    later = booked_at + timedelta(hours=rng.randint(1, 20))
    later = min(later, now - timedelta(minutes=1))
    if day < now.date() or roll < 0.55:
        payments.process_payment(conn, booking["id"], rng.choice(METHODS), now=later)
    if roll > 0.88:
        try:
            bookings.cancel_booking(conn, booking["id"], now=min(later + timedelta(minutes=30), now))
        except DomainError:
            pass  # the booking had already started at the simulated time
    return 1
