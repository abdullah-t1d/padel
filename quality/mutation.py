"""Mutation check: do the tests detect deliberately injected faults?

Each mutant changes one business rule in a temporary copy of the project.
The whole test suite is run against the copy; the mutant is "killed" when at
least one test fails. Mutation score = killed / total mutants.
The original source files are never modified.
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import common

MUTANTS = [
    ("padel_desk/bookings.py", 'if row["start_hour"] < end_hour and start_hour < row["end_hour"]:',
     'if row["start_hour"] <= end_hour and start_hour < row["end_hour"]:',
     "Conflict check treats back-to-back bookings as overlapping"),
    ("padel_desk/bookings.py", 'if row["id"] == exclude_id:', 'if False:',
     "Edit no longer ignores the booking being edited"),
    ("padel_desk/bookings.py", 'if payment_status == "paid":\n            refund',
     'if False:\n            refund', "Cancellation does not refund paid bookings"),
    ("padel_desk/bookings.py", 'if payment_status == "paid" and price != booking["price"]:',
     'if payment_status == "paid" and price == booking["price"]:',
     "Edit refunds when the price is unchanged instead of when it changes"),
    ("padel_desk/validation.py", "    if value < today:", "    if value < today - timedelta(days=1):",
     "Yesterday accepted as a booking date"),
    ("padel_desk/validation.py", "if hours < config.MIN_DURATION or hours > config.MAX_DURATION:",
     "if hours < config.MIN_DURATION or hours > config.MAX_DURATION + 1:",
     "Five-hour bookings accepted"),
    ("padel_desk/validation.py", "    if starts_at <= now:", "    if starts_at < now - timedelta(hours=1):",
     "Hours that already started today accepted"),
    ("padel_desk/pricing.py", "return hour >= config.PEAK_START_HOUR",
     "return hour > config.PEAK_START_HOUR", "Peak pricing starts one hour late"),
    ("padel_desk/payments.py", 'if booking["payment_status"] == "paid":', 'if False:',
     "Application-level duplicate payment check removed"),
    ("padel_desk/payments.py", 'if booking["status"] != "confirmed":', 'if False:',
     "Cancelled bookings can be paid"),
    ("padel_desk/analytics.py",
     'stats["net_collected"] = stats["gross_collected"] - stats["refunded_amount"]',
     'stats["net_collected"] = stats["gross_collected"]', "Net revenue ignores refunds"),
    ("padel_desk/analytics.py",
     '" SUM(status = \'cancelled\') AS cancelled,"\n        " SUM(status = \'confirmed\' AND',
     '" SUM(status = \'confirmed\') AS cancelled,"\n        " SUM(status = \'confirmed\' AND',
     "Cancelled count uses the wrong status"),
    ("padel_desk/db.py", '        WHERE b.court_id = NEW.court_id\n          AND b.booking_date',
     '        WHERE b.court_id = -1\n          AND b.booking_date',
     "Database overlap trigger disabled (insert)"),
    ("padel_desk/db.py", 'conn.execute("BEGIN IMMEDIATE")', 'conn.execute("BEGIN")',
     "Write lock taken lazily instead of at transaction start"),
]


def run_suite(workdir):
    completed = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", ".", "-q"],
        cwd=workdir, capture_output=True, text=True, timeout=300)
    return completed.returncode


def run():
    results = []
    with tempfile.TemporaryDirectory(prefix="padel_mutation_") as tmp:
        base = Path(tmp) / "project"
        shutil.copytree(common.ROOT, base, ignore=shutil.ignore_patterns(
            ".venv", ".git", "__pycache__", "results", "docs", "report", "*.db*"))
        baseline = run_suite(base)
        if baseline != 0:
            raise RuntimeError("the unmodified test suite must pass before mutation testing")
        for file, original, replacement, description in MUTANTS:
            target = base / file
            source = target.read_text(encoding="utf-8")
            if source.count(original) != 1:
                raise RuntimeError(f"mutation anchor not unique in {file}: {original!r}")
            target.write_text(source.replace(original, replacement), encoding="utf-8")
            try:
                code = run_suite(base)
            finally:
                target.write_text(source, encoding="utf-8")
            results.append({"file": file, "description": description,
                            "status": "killed" if code != 0 else "survived"})
    killed = sum(1 for r in results if r["status"] == "killed")
    output = {"method": __doc__, "mutants": results, "total": len(results), "killed": killed,
              "score": round(killed / len(results), 4)}
    common.write_json("mutation.json", output)
    return output


if __name__ == "__main__":
    data = run()
    for item in data["mutants"]:
        print(f"{item['status']:<9} {item['description']}")
    print("mutation score", data["score"])
