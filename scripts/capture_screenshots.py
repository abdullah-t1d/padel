"""Capture documentation screenshots of every page with Playwright.

Starts a private Padel Desk server on a fresh temporary database filled with
fictional demonstration data, then:

1. captures every page at 1440 px width (device scale factor 2), plus
   validation-error, conflict and mobile views;
2. walks through the booking life cycle and captures before/after states:
   booking creation -> simulated payment -> cancellation with automatic
   refund, including the dashboard and court-availability changes.

Usage:
    python -m pip install playwright && python -m playwright install chromium
    python scripts/capture_screenshots.py [--out docs/screenshots]

The clock is frozen when the script starts so every screenshot in one run
shows a consistent "now". No real payment data is entered anywhere.
"""

import argparse
import json
import shutil
import sys
import tempfile
import threading
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright  # noqa: E402

from padel_desk import bookings, db, seed  # noqa: E402
from padel_desk.web.server import make_server  # noqa: E402

DESKTOP = {"width": 1440, "height": 900}
MOBILE = {"width": 390, "height": 844}
FLOW_COURT = 3


def start_server(db_path, now):
    conn = db.connect(db_path)
    db.init_db(conn)
    seed.seed_demo_data(conn, now)
    conn.close()
    server = make_server(db_path, "127.0.0.1", 0, clock=lambda: now, quiet=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


def free_slot(db_path, now):
    """First free two-hour evening slot on FLOW_COURT, starting three days ahead."""
    conn = db.connect(db_path)
    try:
        for offset in range(3, 30):
            day = (now.date() + timedelta(days=offset)).isoformat()
            for start in (18, 20, 16, 14, 10):
                if not bookings.find_conflicts(conn, FLOW_COURT, day, start, start + 2):
                    return day, start
    finally:
        conn.close()
    raise RuntimeError("no free slot found for the demonstration flow")


class Camera:
    def __init__(self, page, base, out):
        self.page, self.base, self.out = page, base, out
        self.taken = []

    def go(self, path):
        self.page.goto(self.base + path, wait_until="networkidle")

    def shot(self, name, caption, full_page=True):
        path = self.out / f"{name}.png"
        self.page.screenshot(path=str(path), full_page=full_page)
        self.taken.append({"file": f"{name}.png", "caption": caption, "url": self.page.url.replace(self.base, "")})
        print(f"  {name}.png  {caption}")


def capture_pages(cam, now):
    cam.go("/")
    cam.shot("01-dashboard", "Dashboard: KPIs, trends, utilisation and recent activity")
    tomorrow = (now.date() + timedelta(days=1)).isoformat()
    cam.go(f"/courts?date={tomorrow}")
    cam.shot("02-available-courts", "Available courts: hourly availability grid with prices")
    cam.go("/bookings/new")
    cam.shot("03-new-booking", "New booking form")
    cam.go("/bookings")
    cam.shot("04-manage-bookings", "Manage bookings: search, filter and status badges")
    first = cam.page.locator("table a[href^='/bookings/']").first
    first.click()
    cam.page.wait_for_load_state("networkidle")
    cam.shot("05-booking-detail", "Booking detail with payment and modification options")
    cam.go("/payments")
    cam.shot("06-payments", "Payments and transactions ledger (simulated payments and refunds)")
    cam.go("/reports")
    cam.shot("07-reports", "Reports and analytics with integrity audit")
    cam.go("/quality")
    cam.shot("08-quality-metrics", "Software quality metrics: GQM, LOC, FP, COCOMO, Halstead, flowgraphs")


def capture_errors(cam, db_path, now):
    cam.go("/bookings/new")
    cam.page.select_option("#court_id", str(FLOW_COURT))
    cam.page.fill("#booking_date", now.date().isoformat())
    cam.page.select_option("#start_hour", "8")
    cam.page.fill("#customer_name", "J")
    cam.page.fill("#phone", "12345")
    cam.page.click("button[type=submit]")
    cam.page.wait_for_load_state("networkidle")
    cam.shot("09-validation-errors", "Server-side validation: past start time, short name, invalid phone")

    conn = db.connect(db_path)
    taken = conn.execute(
        "SELECT court_id, booking_date, start_hour FROM bookings "
        "WHERE status = 'confirmed' AND booking_date > ? ORDER BY booking_date LIMIT 1",
        (now.date().isoformat(),)).fetchone()
    conn.close()
    cam.go("/bookings/new")
    cam.page.select_option("#court_id", str(taken[0]))
    cam.page.fill("#booking_date", taken[1])
    cam.page.select_option("#start_hour", str(taken[2]))
    cam.page.fill("#customer_name", "Demo Conflict")
    cam.page.fill("#phone", "0550000000")
    cam.page.click("button[type=submit]")
    cam.page.wait_for_load_state("networkidle")
    cam.shot("10-overlap-rejected", "Overlapping booking rejected with a clear conflict message")


def capture_flow(cam, db_path, now):
    day, start = free_slot(db_path, now)
    page = cam.page
    page.on("dialog", lambda dialog: dialog.accept())

    cam.go("/")
    cam.shot("flow-01-dashboard-before", "Before: dashboard totals")
    cam.go(f"/courts?date={day}")
    cam.shot("flow-02-courts-before", f"Before: court {FLOW_COURT} free at {start:02d}:00 on {day}")

    cam.go("/bookings/new")
    page.select_option("#court_id", str(FLOW_COURT))
    page.fill("#booking_date", day)
    page.select_option("#start_hour", str(start))
    page.select_option("#duration", "2")
    page.fill("#customer_name", "Demo Customer")
    page.fill("#phone", "0501234567")
    page.fill("#notes", "Fictional booking created for the documentation walkthrough.")
    page.wait_for_function("document.querySelector('[data-quote-total]').textContent.includes('SAR')")
    cam.shot("flow-03-booking-form-filled", "Booking creation: form with live SAR price estimate")
    page.click("button[type=submit]")
    page.wait_for_load_state("networkidle")
    detail = page.url
    cam.shot("flow-04-booking-created", "After creation: confirmed and unpaid booking")

    cam.go(f"/courts?date={day}")
    cam.shot("flow-05-courts-after-booking", "After creation: the slot is now unavailable")
    cam.go("/")
    cam.shot("flow-06-dashboard-after-booking", "After creation: confirmed and unpaid counts increase")

    page.goto(detail, wait_until="networkidle")
    page.check("input[name=method][value=card]")
    page.click("form[action$='/pay'] button[type=submit]")
    page.wait_for_load_state("networkidle")
    cam.shot("flow-07-payment-recorded", "After payment: simulated card payment captured, booking paid")
    cam.go("/")
    cam.shot("flow-08-dashboard-after-payment", "After payment: gross and net collected increase")

    page.goto(detail, wait_until="networkidle")
    page.click("form[action$='/cancel'] button[type=submit]")
    page.wait_for_load_state("networkidle")
    cam.shot("flow-09-booking-cancelled-refunded", "After cancellation: booking cancelled, payment refunded")
    cam.go("/payments")
    cam.shot("flow-10-payments-refund", "Ledger: the automatic refund appears next to the original payment")
    cam.go(f"/courts?date={day}")
    cam.shot("flow-11-courts-slot-released", "After cancellation: the slot is available again")
    cam.go("/")
    cam.shot("flow-12-dashboard-after-cancellation", "After cancellation: refunded total, cancellation rate update")


def capture_mobile(browser, base, out, taken):
    context = browser.new_context(viewport=MOBILE, device_scale_factor=3, is_mobile=True, has_touch=True)
    cam = Camera(context.new_page(), base, out)
    cam.go("/")
    cam.shot("11-mobile-dashboard", "Responsive layout: dashboard on a 390 px phone")
    cam.go("/bookings/new")
    cam.shot("12-mobile-new-booking", "Responsive layout: booking form on a phone")
    taken.extend(cam.taken)
    context.close()


SAMPLE_EXPORTS = {
    "bookings.csv": "/reports/bookings.csv",
    "payments_and_refunds.csv": "/payments/export.csv",
    "refunds.csv": "/payments/export.csv?kind=refund",
    "court_utilisation.csv": "/reports/utilisation.csv",
}


def save_sample_exports(base, out):
    """Download the application's CSV exports (fictional data) after the walkthrough."""
    out.mkdir(parents=True, exist_ok=True)
    for name, path in SAMPLE_EXPORTS.items():
        with urllib.request.urlopen(base + path) as response:
            (out / name).write_bytes(response.read())
        print(f"  {name}  <- {path}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(ROOT / "docs" / "screenshots"))
    parser.add_argument("--exports", default=str(ROOT / "docs" / "sample_exports"))
    args = parser.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.png"):
        old.unlink()

    now = datetime.now().replace(second=0, microsecond=0)
    tmpdir = tempfile.mkdtemp(prefix="padel_shots_")
    db_path = str(Path(tmpdir) / "screenshots.db")
    server, base = start_server(db_path, now)
    try:
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch()
            except Exception:  # bundled Chromium missing: fall back to installed Chrome
                browser = p.chromium.launch(channel="chrome")
            context = browser.new_context(viewport=DESKTOP, device_scale_factor=2)
            cam = Camera(context.new_page(), base, out)
            print("Pages:")
            capture_pages(cam, now)
            capture_errors(cam, db_path, now)
            print("Booking life-cycle walkthrough:")
            capture_flow(cam, db_path, now)
            context.close()
            print("Mobile:")
            capture_mobile(browser, base, out, cam.taken)
            browser.close()
        print("Sample CSV exports (fictional data):")
        save_sample_exports(base, Path(args.exports))
        index = {"captured_at": now.isoformat(timespec="minutes"),
                 "viewport": DESKTOP, "device_scale_factor": 2,
                 "data": "fictional demonstration data (seed 415) on a temporary database",
                 "screenshots": cam.taken}
        (out / "index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
        print(f"Saved {len(cam.taken)} screenshots to {out}")
    finally:
        server.shutdown()
        server.server_close()
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    main()
