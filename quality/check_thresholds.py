"""Fail the build when measured quality falls below the project's agreed targets.

Reads the JSON results written by ``python -m quality.run_all`` and exits
non-zero if any threshold is violated. Used by the GitHub Actions workflow.
"""

import sys

from . import common

THRESHOLDS = {
    "all tests pass": lambda r: r["tests"]["successful"],
    "combined coverage >= 90%": lambda r: r["coverage"]["percent_combined"] >= 90,
    "max cyclomatic complexity <= 10": lambda r: r["cyclomatic"]["summary"]["max_cc"] <= 10,
}


def main():
    results = {name: common.read_json(f"{name}.json") for name in ("tests", "coverage", "cyclomatic")}
    missing = [name for name, value in results.items() if value is None]
    if missing:
        sys.exit(f"missing results: {', '.join(missing)}; run python -m quality.run_all first")
    failed = 0
    for label, check in THRESHOLDS.items():
        ok = bool(check(results))
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {label}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
