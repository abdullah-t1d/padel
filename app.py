"""Start the Padel Desk web application.

Usage:
    python app.py [--host HOST] [--port PORT] [--db FILE] [--no-seed]

Command-line options override the environment variables documented in
padel_desk/settings.py (PORT, HOST, DATABASE_PATH, SEED_DEMO_DATA, ...).
"""

import argparse
import os
from pathlib import Path

from padel_desk import db, seed, settings
from padel_desk.web.server import make_server


def main(argv=None):
    config = settings.load(default_db=str(Path(__file__).with_name("padel.db")))
    parser = argparse.ArgumentParser(description="Padel Desk court booking system")
    parser.add_argument("--host", default=config.host)
    parser.add_argument("--port", type=int, default=config.port)
    parser.add_argument("--db", default=config.database_path,
                        help="SQLite database file (created if missing)")
    parser.add_argument("--no-seed", action="store_true",
                        help="do not add fictional demonstration bookings")
    args = parser.parse_args(argv)

    directory = os.path.dirname(os.path.abspath(args.db))
    os.makedirs(directory, exist_ok=True)
    server = make_server(args.db, args.host, args.port, clock=config.clock,
                         rate_limit=config.rate_limit_per_minute, trust_proxy=config.trust_proxy)
    if config.seed_demo_data and not args.no_seed:
        conn = db.connect(args.db)
        created = seed.seed_demo_data(conn, config.clock())
        conn.close()
        if created:
            print(f"Added {created} fictional demonstration bookings.")
    print(f"Padel Desk is running at http://{args.host}:{args.port}  (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Padel Desk.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
