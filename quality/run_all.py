"""Regenerate every measurement result from the current source code.

Usage:
    python -m quality.run_all              # everything (about 2-3 minutes)
    python -m quality.run_all --quick      # skip the mutation check and workload

Order matters: tests and coverage first, then size and structure metrics,
then the models (FP, COCOMO, MI), the runtime workload, the mutation check
and finally the GQM evaluation that combines them.
"""

import argparse
import json
import subprocess
import sys

from . import (cocomo, common, cyclomatic, export_csv, function_points, gqm, halstead, loc,
               maintainability, mutation, workload)

TOOLS = {
    "sourcemonitor": "SourceMonitor 3.5.16 is installed on the development machine, but it supports "
                     "only C++, C, C#, VB.NET, Delphi, Java, Visual Basic 6 and HTML (vendor README). "
                     "Padel Desk is written in Python with CSS and JavaScript, so SourceMonitor could "
                     "not measure it. All metrics were therefore computed with the scripts in quality/, "
                     "which use Python's own tokenize and ast modules and can be re-run by anyone.",
    "coverage": "coverage.py (statement and branch coverage)",
    "plots": "matplotlib (flowgraph images)",
}

LIMITATIONS = [
    "Function Point classification (item types, DET/FTR/RET counts, the 14 GSC ratings) is a manual, "
    "subjective judgement; a different analyst could reasonably obtain a slightly different count.",
    "COCOMO was calibrated on large 1970s projects; for about 2 KLOC its estimate is only indicative, "
    "and the cost in SAR depends entirely on the stated person-month cost assumption.",
    "Halstead counting rules for Python were adapted from the lecture's C rules; other tools that use "
    "different rules give different absolute values.",
    "Performance values were measured on one development laptop with a local SQLite file and no network; "
    "they are not production benchmarks.",
    "Mutation testing used a small hand-written set of mutants that target the business rules, not an "
    "exhaustive automatic mutant generator.",
    "The application has no authentication or CSRF protection because it is a local single-user academic "
    "demo; these would be required before any real deployment.",
    "Payments are simulated ledger records; no payment provider, card data or real money is involved.",
]

RECOMMENDATIONS = [
    "Add authentication, roles (manager, front desk) and CSRF tokens before multi-user deployment.",
    "Move HTML generation into template files to reduce the size of the view functions (largest "
    "Halstead volumes are in the web layer).",
    "Raise comment density in the web layer by documenting the remaining view helpers.",
    "Track defects found after delivery to measure defect density (defects per KLOC and per FP).",
    "Repeat the workload on the deployment hardware and add an end-to-end browser test.",
]


def build_summary(results):
    app_loc = results["loc"]["application_total"]
    key = [{k: f[k] for k in ("title", "function", "file", "n1", "n2", "N1", "N2", "n", "N",
                               "V", "D", "E", "T_seconds")}
           for f in results["halstead"]["key_functions"]]
    flows = [{k: f[k] for k in ("title", "function", "file", "nodes", "edges", "predicate_nodes",
                                 "vg", "cc", "image")} for f in results["cyclomatic"]["key_functions"]]
    return {
        "environment": common.environment(),
        "tools": TOOLS,
        "loc": {"application": app_loc,
                "python": results["loc"]["groups"]["application_python"]["total"],
                "frontend": results["loc"]["groups"]["application_frontend"]["total"],
                "tests": results["loc"]["groups"]["tests"]["total"],
                "modules": results["loc"]["groups"]["application_python"]["files"]
                + results["loc"]["groups"]["application_frontend"]["files"]},
        "halstead": {"key_functions": key, "module_sum": results["halstead"]["module_sum"]},
        "cyclomatic": {"summary": results["cyclomatic"]["summary"], "key_functions": flows,
                       "top": sorted(results["cyclomatic"]["functions"], key=lambda f: -f["cc"])[:12]},
        "function_points": {k: results["fp"][k] for k in
                            ("ufc", "gsc_sum", "tcf", "fp", "fp_rounded", "counts", "summary_table",
                             "sensitivity", "ncloc_per_fp")},
        "cocomo": {"selected": results["cocomo"]["selected"],
                   "all_modes": results["cocomo"]["all_modes"],
                   "sensitivity": results["cocomo"]["sensitivity"],
                   "cost_per_person_month_sar": results["cocomo"]["cost_per_person_month_sar"],
                   "mode_reason": results["cocomo"]["mode_reason"]},
        "maintainability": results["maintainability"]["summary"],
        "tests": {k: results["tests"][k] for k in ("total", "passed", "failed", "errors", "skipped",
                                                   "duration_seconds", "pass_rate", "by_module")},
        "coverage": {k: results["coverage"][k] for k in ("tool", "percent_combined",
                                                         "statement_percent", "branch_percent", "totals")},
        "requirements": {k: results["gqm"]["requirements"][k] for k in ("total", "covered", "percent")},
        "mutation": {k: results["mutation"][k] for k in ("total", "killed", "score")},
        "workload": {"worst_page_p95_ms": results["workload"]["worst_page_p95_ms"],
                     "booking_creation_p95_ms": results["workload"]["booking_creation"]["p95_ms"],
                     "reliability": {k: v for k, v in results["workload"]["reliability"].items()
                                     if k not in ("by_operation", "failure_examples")},
                     "integrity": results["workload"]["integrity_after_workload"]},
        "gqm": {"metrics_total": results["gqm"]["metrics_total"],
                "metrics_met": results["gqm"]["metrics_met"],
                "goals": [{"id": g["id"], "name": g["name"], "met": g["met"]} for g in results["gqm"]["goals"]]},
        "limitations": LIMITATIONS, "recommendations": RECOMMENDATIONS,
    }


def markdown(summary, results):
    s = summary
    lines = ["# Padel Desk - Software Measurement Results", "",
             f"Generated {s['environment']['generated_at']} with Python {s['environment']['python']} "
             f"on {s['environment']['platform']}. Regenerate with `python -m quality.run_all`.", "",
             "## Tests and coverage", "",
             f"- Tests: **{s['tests']['passed']} / {s['tests']['total']} passed** "
             f"({s['tests']['failed']} failed, {s['tests']['errors']} errors) in {s['tests']['duration_seconds']} s",
             f"- Coverage ({s['coverage']['tool']}): statements **{s['coverage']['statement_percent']}%**, "
             f"branches **{s['coverage']['branch_percent']}%**, combined {s['coverage']['percent_combined']}%",
             f"- Requirements coverage: **{s['requirements']['covered']} / {s['requirements']['total']}** "
             f"({s['requirements']['percent']}%)",
             f"- Mutation score: **{s['mutation']['killed']} / {s['mutation']['total']}**", "",
             "## Lines of code (application)", "",
             "| Scope | Files | Physical | Blank | CLOC | NCLOC | LOC = NCLOC + CLOC | Comment density |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for name, row in (("Python", s["loc"]["python"]), ("CSS + JavaScript", s["loc"]["frontend"]),
                      ("Application total", s["loc"]["application"]), ("Tests (not application)", s["loc"]["tests"])):
        lines.append(f"| {name} | {row['files']} | {row['physical']} | {row['blank']} | {row['cloc']} | "
                     f"{row['ncloc']} | {row['loc']} | {100 * row['comment_density']:.1f}% |")
    fp = s["function_points"]
    lines += ["", "## Function Points", "",
              f"UFC = **{fp['ufc']}**, sum(Fi) = {fp['gsc_sum']}, TCF = 0.65 + 0.01 x {fp['gsc_sum']} = "
              f"**{fp['tcf']}**, FP = {fp['ufc']} x {fp['tcf']} = **{fp['fp']}**", "",
              "| Type | Simple | Average | Complex | Points |", "|---|---:|---:|---:|---:|"]
    for row in fp["summary_table"]:
        lines.append(f"| {row['type']} | {row['simple']['count']} x {row['simple']['weight']} | "
                     f"{row['average']['count']} x {row['average']['weight']} | "
                     f"{row['complex']['count']} x {row['complex']['weight']} | {row['total']} |")
    c = s["cocomo"]["selected"]
    lines += ["", "## Basic COCOMO (organic)", "",
              f"KLOC = {c['kloc']}; E = {c['a']} x {c['kloc']}^{c['b']} = **{c['effort_pm']} person-months**; "
              f"TDEV = {c['c']} x {c['effort_pm']}^{c['d']} = **{c['duration_months']} months**; "
              f"staff = **{c['staff']}**; cost = {c['effort_pm']} x SAR {s['cocomo']['cost_per_person_month_sar']:,} "
              f"= **SAR {c['cost_sar']:,.0f}** (assumed rate)", "",
              "## Halstead (key functions)", "",
              "| Function | n1 | n2 | N1 | N2 | n | N | V | D | E | T (s) |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for f in s["halstead"]["key_functions"]:
        lines.append(f"| {f['function']} | {f['n1']} | {f['n2']} | {f['N1']} | {f['N2']} | {f['n']} | "
                     f"{f['N']} | {f['V']} | {f['D']} | {f['E']} | {f['T_seconds']} |")
    cs = s["cyclomatic"]["summary"]
    lines += ["", "## Cyclomatic complexity", "",
              f"{cs['functions']} functions; mean {cs['mean_cc']}; max {cs['max_cc']} ({cs['max_cc_function']}); "
              f"functions above 10: {cs['over_10']}; flowgraph and decision-count methods disagree for "
              f"{len(cs['graph_vs_count_mismatches'])} functions.", "",
              "| Function | N | E | V(G) = E - N + 2 | Decisions + 1 |", "|---|---:|---:|---:|---:|"]
    for f in s["cyclomatic"]["key_functions"]:
        lines.append(f"| {f['function']} | {f['nodes']} | {f['edges']} | {f['vg']} | {f['cc']} |")
    mi = s["maintainability"]
    lines += ["", "## Maintainability Index", "",
              f"Mean MI {mi['mean_MI']}, minimum {mi['min_MI']} ({mi['min_function']}); bands {mi['bands']}.", "",
              "## Workload (performance and reliability)", "",
              f"- Worst page p95: {s['workload']['worst_page_p95_ms']} ms; booking creation p95: "
              f"{s['workload']['booking_creation_p95_ms']} ms",
              f"- {s['workload']['reliability']['operations']} concurrent operations, "
              f"{s['workload']['reliability']['failures']} failures, "
              f"{s['workload']['reliability']['server_errors']} server errors; integrity audit "
              f"{'passed' if s['workload']['integrity']['passed'] else 'FAILED'}", "",
              "## GQM", "",
              f"{s['gqm']['metrics_met']} of {s['gqm']['metrics_total']} metrics meet their targets.", "",
              "| Goal | Metric | Target | Actual | Met | Kind |", "|---|---|---|---|---|---|"]
    for goal in results["gqm"]["goals"]:
        for q in goal["questions"]:
            for m in q["metrics"]:
                lines.append(f"| {goal['id']} {goal['name']} | {m['id']} {m['name']} | {m['operator']} "
                             f"{m['target']} {m['unit']} | {m['actual']} {m['unit']} | "
                             f"{'yes' if m['met'] else 'no'} | {m['kind']} |")
    lines += ["", "## Tools", "", s["tools"]["sourcemonitor"], ""]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true", help="skip mutation check and workload")
    args = parser.parse_args(argv)
    common.RESULTS.mkdir(parents=True, exist_ok=True)
    print("1/10 tests and coverage")
    # A fresh interpreter guarantees that coverage starts before any
    # application module is imported (this script imports them itself).
    subprocess.run([sys.executable, "-m", "quality.run_tests"], cwd=common.ROOT, check=False)
    tests, cov = common.read_json("tests.json"), common.read_json("coverage.json")
    print(f"     {tests['passed']}/{tests['total']} passed, coverage {cov['percent_combined']}%")
    print("2/10 lines of code")
    loc_result = loc.run()
    print("3/10 Halstead")
    hal = halstead.run()
    print("4/10 cyclomatic complexity and flowgraphs")
    cyc = cyclomatic.run()
    print("5/10 function points")
    fp = function_points.run()
    print("6/10 COCOMO")
    coc = cocomo.run()
    print("7/10 maintainability index")
    mi = maintainability.run()
    if args.quick:
        print("8-9/10 skipped (--quick); reusing previous workload and mutation results")
        work, mut = common.read_json("workload.json"), common.read_json("mutation.json")
        if work is None or mut is None:
            sys.exit("no previous workload/mutation results: run without --quick once")
    else:
        print("8/10 performance and reliability workload")
        work = workload.run()
        print("9/10 mutation check")
        mut = mutation.run()
    print("10/10 GQM")
    gqm_result = gqm.run()
    results = {"loc": loc_result, "halstead": hal, "cyclomatic": cyc, "fp": fp, "cocomo": coc,
               "maintainability": mi, "tests": tests, "coverage": cov, "workload": work,
               "mutation": mut, "gqm": gqm_result}
    summary = build_summary(results)
    common.write_json("summary.json", summary)
    (common.RESULTS / "METRICS.md").write_text(markdown(summary, results), encoding="utf-8")
    csv_index = export_csv.run()
    print(f"     wrote {len(csv_index)} CSV files to docs/analysis/csv/")
    print(json.dumps({"tests": f"{tests['passed']}/{tests['total']}",
                      "coverage": cov["percent_combined"], "fp": fp["fp"],
                      "cocomo_pm": coc["selected"]["effort_pm"],
                      "max_cc": cyc["summary"]["max_cc"],
                      "gqm": f"{gqm_result['metrics_met']}/{gqm_result['metrics_total']}"}))
    return 0 if tests["successful"] else 1


if __name__ == "__main__":
    sys.exit(main())
