"""Goal-Question-Metric evaluation (course Chapter 3; Basili et al. 1994).

Goals follow the course template: Analyze <object> for the purpose of
<purpose> with respect to <quality focus> from the viewpoint of <people> in
the context of <environment>. Every metric states how it is measured, its
acceptance threshold and where the actual value comes from. Values are read
from the other result files; nothing is typed in by hand.

Kinds: "measured" = produced by executing a tool; "classified" = depends on a
documented manual classification; "estimated" = a model prediction.
"""

import json

from . import common

CONTEXT = "in the context of the CCSW 415 Padel Desk project (local single-club deployment)"


def _get(data, path):
    for key in path.split("."):
        data = data[key]
    return data


def requirements_coverage(tests):
    model = json.loads((common.ROOT / "quality" / "requirements.json").read_text(encoding="utf-8"))
    outcomes = {r["id"]: r["outcome"] for r in tests["records"]}
    items = []
    for req in model["requirements"]:
        found = [t for t in req["tests"] if t in outcomes]
        passed = [t for t in found if outcomes[t] == "passed"]
        items.append({"id": req["id"], "text": req["text"], "tests": req["tests"],
                      "tests_found": len(found), "tests_passed": len(passed),
                      "missing_tests": [t for t in req["tests"] if t not in outcomes],
                      "covered": bool(passed) and len(found) == len(req["tests"])})
    covered = sum(1 for i in items if i["covered"])
    return {"total": len(items), "covered": covered,
            "percent": round(100 * covered / len(items), 2), "items": items}


def goals(r):
    """Return the GQM tree with actual values filled in from results ``r``."""
    return [
        {"id": "G1", "name": "Functional correctness",
         "goal": "Analyze the Padel Desk application for the purpose of evaluation with respect to "
                 "functional correctness from the viewpoint of the development team " + CONTEXT + ".",
         "questions": [
             {"id": "Q1.1", "text": "Do all automated tests pass on the final code?",
              "metrics": [("M1.1", "Test pass rate", "passed tests / executed tests x 100",
                           ">=", 100, "%", 100 * r["tests"]["pass_rate"], "measured", "tests.json")]},
             {"id": "Q1.2", "text": "Is every functional requirement verified by a passing test?",
              "metrics": [("M1.2", "Requirements coverage", "requirements with all mapped tests passing / requirements x 100",
                           ">=", 100, "%", r["requirements"]["percent"], "classified", "requirements.json + tests.json")]},
             {"id": "Q1.3", "text": "How much of the code do the tests exercise?",
              "metrics": [("M1.3", "Statement coverage", "covered statements / statements x 100 (coverage.py)",
                           ">=", 80, "%", r["coverage"]["statement_percent"], "measured", "coverage.json"),
                          ("M1.4", "Branch coverage", "covered branches / branches x 100 (coverage.py)",
                           ">=", 80, "%", r["coverage"]["branch_percent"], "measured", "coverage.json")]},
             {"id": "Q1.4", "text": "Would the tests detect faults injected into the business rules?",
              "metrics": [("M1.5", "Mutation score", "killed mutants / mutants x 100",
                           ">=", 80, "%", 100 * r["mutation"]["score"], "measured", "mutation.json")]},
         ]},
        {"id": "G2", "name": "Reliability",
         "goal": "Analyze the running system for the purpose of evaluation with respect to reliability "
                 "under concurrent and erroneous use from the viewpoint of the front-desk user " + CONTEXT + ".",
         "questions": [
             {"id": "Q2.1", "text": "How often does the system fail under a randomised concurrent workload?",
              "metrics": [("M2.1", "Failure rate", "failed operations / operations x 100 (8 threads, mixed operations)",
                           "<=", 0.1, "%", 100 * r["workload"]["reliability"]["failure_rate"], "measured", "workload.json"),
                          ("M2.2", "Server errors (HTTP 5xx)", "count of 5xx responses during the workload",
                           "<=", 0, "", r["workload"]["reliability"]["server_errors"], "measured", "workload.json")]},
             {"id": "Q2.2", "text": "Are invalid inputs rejected safely with a message?",
              "metrics": [("M2.3", "Invalid inputs rejected", "invalid requests answered with 400 / invalid requests x 100",
                           ">=", 100, "%", _ratio(r["workload"]["reliability"]["invalid_inputs_rejected"],
                                                  r["workload"]["reliability"]["invalid_inputs"]),
                           "measured", "workload.json")]},
         ]},
        {"id": "G3", "name": "Maintainability",
         "goal": "Analyze the source code for the purpose of assessment with respect to maintainability "
                 "from the viewpoint of future maintainers " + CONTEXT + ".",
         "questions": [
             {"id": "Q3.1", "text": "Are functions simple enough to test and change?",
              "metrics": [("M3.1", "Maximum cyclomatic complexity", "max V(G) over all functions",
                           "<=", 10, "", r["cyclomatic"]["summary"]["max_cc"], "measured", "cyclomatic.json"),
                          ("M3.2", "Mean cyclomatic complexity", "sum V(G) / functions",
                           "<=", 5, "", r["cyclomatic"]["summary"]["mean_cc"], "measured", "cyclomatic.json")]},
             {"id": "Q3.2", "text": "Is the code easy to understand and modify?",
              "metrics": [("M3.3", "Functions with MI >= 65", "functions with MI >= 65 / functions x 100",
                           ">=", 100, "%", 100 * r["maintainability"]["summary"]["share_at_least_65"],
                           "measured", "maintainability.json"),
                          ("M3.4", "Mean Maintainability Index", "mean of 171 - 5.2 ln V - 0.23 CC - 16.2 ln LOC",
                           ">=", 85, "", r["maintainability"]["summary"]["mean_MI"], "measured", "maintainability.json"),
                          ("M3.5", "Comment density", "CLOC / LOC x 100 (application code)",
                           ">=", 10, "%", 100 * r["loc"]["application_total"]["comment_density"],
                           "measured", "loc.json")]},
         ]},
        {"id": "G4", "name": "Performance efficiency",
         "goal": "Analyze the web application for the purpose of evaluation with respect to time behaviour "
                 "from the viewpoint of the front-desk user " + CONTEXT + ".",
         "questions": [
             {"id": "Q4.1", "text": "Do pages respond quickly enough for counter use?",
              "metrics": [("M4.1", "Worst page p95 response time", "95th percentile of 40 requests per page, worst page",
                           "<=", 200, "ms", r["workload"]["worst_page_p95_ms"], "measured", "workload.json"),
                          ("M4.2", "Booking creation p95 time", "95th percentile of 40 POST /bookings requests",
                           "<=", 200, "ms", r["workload"]["booking_creation"]["p95_ms"], "measured", "workload.json")]},
             {"id": "Q4.2", "text": "Can the system serve several simultaneous users?",
              "metrics": [("M4.3", "Throughput under 8 concurrent clients", "operations / elapsed seconds",
                           ">=", 50, "req/s", r["workload"]["reliability"]["throughput_rps"], "measured", "workload.json")]},
         ]},
        {"id": "G5", "name": "Booking integrity",
         "goal": "Analyze the booking process for the purpose of assurance with respect to slot integrity "
                 "from the viewpoint of the club manager " + CONTEXT + ".",
         "questions": [
             {"id": "Q5.1", "text": "Can two confirmed bookings ever overlap?",
              "metrics": [("M5.1", "Overlapping booking pairs after workload", "self-join count of overlapping confirmed bookings",
                           "<=", 0, "", r["workload"]["integrity_after_workload"]["overlapping_booking_pairs"],
                           "measured", "workload.json"),
                          ("M5.2", "Conflicting requests rejected", "conflicting requests answered 409 / conflicting requests x 100",
                           ">=", 100, "%", _ratio(r["workload"]["reliability"]["conflicts_rejected"],
                                                  r["workload"]["reliability"]["conflicts_attempted"]),
                           "measured", "workload.json")]},
             {"id": "Q5.2", "text": "Do concurrency and release tests pass?",
              "metrics": [("M5.3", "Integrity test pass rate", "passed / executed tests in test_concurrency and OverlapTests",
                           ">=", 100, "%", _module_rate(r["tests"], ("test_concurrency", "OverlapTests")),
                           "measured", "tests.json")]},
         ]},
        {"id": "G6", "name": "Payment consistency",
         "goal": "Analyze the simulated payment ledger for the purpose of assurance with respect to financial "
                 "consistency from the viewpoint of the club accountant " + CONTEXT + ".",
         "questions": [
             {"id": "Q6.1", "text": "Can a booking be paid more than once?",
              "metrics": [("M6.1", "Bookings with duplicate captured payments", "count after the concurrent workload",
                           "<=", 0, "", r["workload"]["integrity_after_workload"]["bookings_with_duplicate_payments"],
                           "measured", "workload.json")]},
             {"id": "Q6.2", "text": "Are cancelled paid bookings refunded exactly?",
              "metrics": [("M6.2", "Cancelled bookings without refund", "count of cancelled bookings still holding a captured payment",
                           "<=", 0, "", r["workload"]["integrity_after_workload"]["cancelled_bookings_not_refunded"],
                           "measured", "workload.json"),
                          ("M6.3", "Refunds not matching payment", "refunds whose amount differs from the original payment",
                           "<=", 0, "", r["workload"]["integrity_after_workload"]["refunds_not_matching_payment"],
                           "measured", "workload.json")]},
             {"id": "Q6.3", "text": "Do the financial statistics reconcile?",
              "metrics": [("M6.4", "Ledger difference", "|net collected - value of confirmed paid bookings| in SAR",
                           "<=", 0, "SAR", abs(r["workload"]["integrity_after_workload"]["ledger_difference"]),
                           "measured", "workload.json")]},
         ]},
    ]


def _ratio(part, whole):
    return round(100 * part / whole, 2) if whole else 100.0


def _module_rate(tests, names):
    records = [t for t in tests["records"] if any(name in t["id"] for name in names)]
    return _ratio(sum(1 for t in records if t["outcome"] == "passed"), len(records))


def evaluate(results):
    tree = goals(results)
    met_total = count = 0
    for goal in tree:
        goal_met = True
        for question in goal["questions"]:
            rendered = []
            for mid, name, procedure, op, target, unit, actual, kind, source in question["metrics"]:
                actual = round(actual, 2) if isinstance(actual, float) else actual
                met = actual >= target if op == ">=" else actual <= target
                rendered.append({"id": mid, "name": name, "procedure": procedure, "operator": op,
                                 "target": target, "unit": unit, "actual": actual, "met": met,
                                 "kind": kind, "source": source})
                goal_met &= met
                met_total += met
                count += 1
            question["metrics"] = rendered
        goal["met"] = goal_met
    return {"method": __doc__, "goals": tree, "metrics_total": count, "metrics_met": met_total}


def run():
    tests = common.read_json("tests.json")
    results = {
        "tests": tests, "coverage": common.read_json("coverage.json"),
        "mutation": common.read_json("mutation.json"), "workload": common.read_json("workload.json"),
        "cyclomatic": common.read_json("cyclomatic.json"),
        "maintainability": common.read_json("maintainability.json"),
        "loc": common.read_json("loc.json"), "requirements": requirements_coverage(tests),
    }
    output = evaluate(results)
    output["requirements"] = results["requirements"]
    common.write_json("gqm.json", output)
    return output


if __name__ == "__main__":
    data = run()
    for goal in data["goals"]:
        print(goal["id"], goal["name"], "MET" if goal["met"] else "NOT MET")
        for q in goal["questions"]:
            for m in q["metrics"]:
                print(f"   {m['id']} {m['name']}: {m['actual']}{m['unit']} (target {m['operator']} {m['target']}) "
                      f"{'ok' if m['met'] else 'NOT MET'}")
    print(data["metrics_met"], "/", data["metrics_total"], "requirements", data["requirements"]["percent"])
