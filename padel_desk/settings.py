"""Runtime settings read from environment variables (12-factor style).

Variable               Default                     Purpose
PORT                   8000                        TCP port (set automatically by Railway)
HOST                   0.0.0.0 if PORT is set,     Interface to bind
                       otherwise 127.0.0.1
DATABASE_PATH          ./padel.db                  SQLite file; use a mounted volume in production
SEED_DEMO_DATA         true                        Add fictional demo bookings to an empty database
APP_UTC_OFFSET         (system local time)         Business-time offset in hours, e.g. 3 for Riyadh
RATE_LIMIT_PER_MINUTE  60                          Max POST requests per client IP per minute (0 = off)
TRUST_PROXY            false                       Use X-Forwarded-For for the client IP (true on Railway)
"""

import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

TRUE_VALUES = {"1", "true", "yes", "on"}


def env_bool(environ, name, default):
    value = environ.get(name)
    return default if value is None else value.strip().lower() in TRUE_VALUES


def env_int(environ, name, default):
    value = environ.get(name, "").strip()
    return int(value) if value.lstrip("-").isdigit() else default


def make_clock(offset_hours):
    """Return a function giving naive local business time."""
    if offset_hours is None:
        return datetime.now
    zone = timezone(timedelta(hours=offset_hours))
    return lambda: datetime.now(zone).replace(tzinfo=None)


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    database_path: str
    seed_demo_data: bool
    utc_offset: float | None
    rate_limit_per_minute: int
    trust_proxy: bool

    @property
    def clock(self):
        return make_clock(self.utc_offset)


def load(environ=None, default_db=None):
    environ = os.environ if environ is None else environ
    offset = environ.get("APP_UTC_OFFSET", "").strip()
    default_db = default_db or str(Path.cwd() / "padel.db")
    return Settings(
        host=environ.get("HOST") or ("0.0.0.0" if environ.get("PORT") else "127.0.0.1"),
        port=env_int(environ, "PORT", 8000),
        database_path=environ.get("DATABASE_PATH") or default_db,
        seed_demo_data=env_bool(environ, "SEED_DEMO_DATA", True),
        utc_offset=float(offset) if offset else None,
        rate_limit_per_minute=env_int(environ, "RATE_LIMIT_PER_MINUTE", 60),
        trust_proxy=env_bool(environ, "TRUST_PROXY", False),
    )
