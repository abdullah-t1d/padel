"""Run the automated test suite with statement and branch coverage.

Writes docs/analysis/tests.json, coverage.json and test_log.txt.
Exit status is non-zero when any test fails, so CI fails as well.
"""

import io
import json
import sys
import time
import unittest

import coverage

from . import common

CATEGORIES = {
    "test_validation": "Validation, invalid input and boundary values",
    "test_pricing": "Price calculation",
    "test_bookings": "Booking creation, overlap, modification and cancellation",
    "test_payments": "Simulated payments, duplicates and refunds",
    "test_concurrency": "Concurrent booking and payment attempts",
    "test_analytics": "Dashboard and report accuracy",
    "test_persistence": "Database persistence and constraints",
    "test_web": "HTTP integration tests and CSV exports",
    "test_security": "Settings, security headers, origin check, rate limit, CSV safety",
    "test_app": "Command-line launcher",
    "test_quality_tools": "Measurement toolkit verification",
}


class RecordingResult(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.records = []
        self._started = {}

    def startTest(self, test):
        super().startTest(test)
        self._started[test.id()] = time.perf_counter()

    def _record(self, test, outcome, detail=""):
        started = self._started.get(test.id(), time.perf_counter())
        module = test.id().split(".")[1] if test.id().startswith("tests.") else test.id()
        self.records.append({"id": test.id(), "module": module, "outcome": outcome,
                             "seconds": round(time.perf_counter() - started, 4),
                             "detail": detail[-2000:]})

    def addSuccess(self, test):
        super().addSuccess(test)
        self._record(test, "passed")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._record(test, "failed", self._exc_info_to_string(err, test))

    def addError(self, test, err):
        super().addError(test, err)
        self._record(test, "error", self._exc_info_to_string(err, test))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._record(test, "skipped", reason)

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self._record(subtest, "failed", self._exc_info_to_string(err, test))


def run():
    cov = coverage.Coverage(branch=True, data_file=None,
                            include=[str(common.ROOT / "padel_desk" / "*"),
                                     str(common.ROOT / "app.py")])
    cov.start()
    suite = unittest.defaultTestLoader.discover(str(common.ROOT / "tests"),
                                                top_level_dir=str(common.ROOT))
    result = RecordingResult()
    started = time.perf_counter()
    suite.run(result)
    duration = time.perf_counter() - started
    cov.stop()

    outcomes = [r["outcome"] for r in result.records]
    by_module = {}
    for record in result.records:
        entry = by_module.setdefault(record["module"], {
            "category": CATEGORIES.get(record["module"], record["module"]),
            "passed": 0, "failed": 0, "error": 0, "skipped": 0})
        entry[record["outcome"]] += 1
    tests = {
        "total": result.testsRun, "passed": outcomes.count("passed"),
        "failed": len(result.failures), "errors": len(result.errors),
        "skipped": len(result.skipped), "duration_seconds": round(duration, 2),
        "pass_rate": round(outcomes.count("passed") / result.testsRun, 4) if result.testsRun else 0,
        "successful": result.wasSuccessful(), "by_module": by_module,
        "records": result.records, "environment": common.environment(),
    }
    common.write_json("tests.json", tests)

    raw_path = common.RESULTS / "coverage_raw.json"
    cov.json_report(outfile=str(raw_path))
    raw = json.loads(raw_path.read_text(encoding="utf-8"))
    raw_path.unlink()
    text_buffer = io.StringIO()
    cov.report(file=text_buffer, show_missing=True)
    t = raw["totals"]
    files = [{"file": common.rel(common.ROOT / name), "statements": data["summary"]["num_statements"],
              "missing": data["summary"]["missing_lines"],
              "branches": data["summary"]["num_branches"],
              "partial_branches": data["summary"]["num_partial_branches"],
              "percent": round(data["summary"]["percent_covered"], 2),
              "missing_lines": data["missing_lines"]}
             for name, data in sorted(raw["files"].items())]
    coverage_result = {
        "tool": f"coverage.py {coverage.__version__}",
        "percent_combined": round(t["percent_covered"], 2),
        "statement_percent": round(100 * t["covered_lines"] / t["num_statements"], 2),
        "branch_percent": round(100 * t["covered_branches"] / t["num_branches"], 2),
        "totals": {"statements": t["num_statements"], "covered_statements": t["covered_lines"],
                   "missing": t["missing_lines"], "branches": t["num_branches"],
                   "covered_branches": t["covered_branches"],
                   "partial_branches": t["num_partial_branches"]},
        "files": files, "text_report": text_buffer.getvalue(),
    }
    common.write_json("coverage.json", coverage_result)

    log = [f"Padel Desk automated test log - {tests['environment']['generated_at']}",
           f"Python {tests['environment']['python']} on {tests['environment']['platform']}", ""]
    for record in result.records:
        log.append(f"{record['outcome'].upper():<8} {record['seconds']:>7.3f}s  {record['id']}")
    log += ["", f"Ran {tests['total']} tests in {tests['duration_seconds']}s: "
                f"{tests['passed']} passed, {tests['failed']} failed, {tests['errors']} errors, "
                f"{tests['skipped']} skipped.", "", coverage_result["text_report"]]
    (common.RESULTS / "test_log.txt").write_text("\n".join(log), encoding="utf-8")
    return tests, coverage_result


if __name__ == "__main__":
    t, c = run()
    print(f"{t['passed']}/{t['total']} passed in {t['duration_seconds']}s; "
          f"coverage {c['percent_combined']}% (statements {c['statement_percent']}%, "
          f"branches {c['branch_percent']}%)")
    sys.exit(0 if t["successful"] else 1)
