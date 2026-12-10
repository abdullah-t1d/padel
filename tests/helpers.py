"""Shared fixtures for the Padel Desk test suite.

All tests use a fixed clock (FIXED_NOW) so results never depend on the day
the suite is executed.
"""

import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta

from padel_desk import db

FIXED_NOW = datetime(2030, 1, 15, 10, 30)
TODAY = FIXED_NOW.date()
TOMORROW = (TODAY + timedelta(days=1)).isoformat()


def booking_form(**overrides):
    form = {
        "customer_name": "Test Customer",
        "phone": "0551234567",
        "court_id": "1",
        "booking_date": TOMORROW,
        "start_hour": "16",
        "duration": "2",
        "notes": "",
    }
    form.update({key: str(value) for key, value in overrides.items()})
    return form


class DatabaseTestCase(unittest.TestCase):
    """Creates a fresh file-based SQLite database for every test."""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="padel_test_")
        self.db_path = os.path.join(self.tmpdir, "test.db")
        self.conn = db.connect(self.db_path)
        db.init_db(self.conn)

    def tearDown(self):
        self.conn.close()
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def new_connection(self):
        conn = db.connect(self.db_path)
        self.addCleanup(conn.close)
        return conn

    def count(self, sql, params=()):
        return self.conn.execute(sql, params).fetchone()[0]
