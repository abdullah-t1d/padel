"""Tests for the command-line launcher (app.py)."""

import os
import shutil
import tempfile
import unittest
from unittest import mock

import app


class FakeServer:
    def __init__(self):
        self.closed = False

    def serve_forever(self):
        raise KeyboardInterrupt

    def server_close(self):
        self.closed = True


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="padel_app_")
        self.db_path = os.path.join(self.tmpdir, "launch.db")

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def run_main(self, *extra):
        server = FakeServer()

        def fake_make_server(path, host, port, **kwargs):
            from padel_desk import db
            conn = db.connect(path)
            db.init_db(conn)
            conn.close()
            return server

        with mock.patch.object(app, "make_server", side_effect=fake_make_server), \
                mock.patch("builtins.print") as printed:
            app.main(["--db", self.db_path, "--port", "0", *extra])
        return server, " ".join(str(c.args[0]) for c in printed.call_args_list)

    def test_start_seeds_demo_data_and_stops_cleanly(self):
        server, output = self.run_main()
        self.assertTrue(server.closed)
        self.assertIn("fictional demonstration bookings", output)
        self.assertIn("Stopping Padel Desk", output)

    def test_no_seed_option(self):
        _, output = self.run_main("--no-seed")
        self.assertNotIn("demonstration bookings", output)


if __name__ == "__main__":
    unittest.main()
