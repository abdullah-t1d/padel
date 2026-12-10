"""Write the measurement results as CSV files in docs/analysis/csv/.

The CSV files are derived only from the JSON results written by the
measurement scripts in the same run, so they always match METRICS.md and the
quality page. Run ``python -m quality.run_all`` (which calls this module) or,
to regenerate the CSV files from existing JSON results only:

    python -m quality.export_csv
"""

import csv
import json

from . import common

CSV_DIR = common.RESULTS / "csv"


def write(name, header, rows):
    CSV_DIR.mkdir(parents=True, exist_ok=True)
    with open(CSV_DIR / name, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)
    return name, len(rows)


def pick(record, keys):
    return [record.get(key, "") for key in keys]


def gqm_files(gqm):
    rows = [[g["id"], g["name"], g["goal"], q["id"], q["text"], m["id"], m["name"],
             m["procedure"], m["operator"], m["target"], m["unit"], m["actual"],
             "yes" if m["met"] else "no", m["kind"], m["source"]]
            for g in gqm["goals"] for q in g["questions"] for m in q["metrics"]]
    req = gqm["requirements"]
    trace = [[r["id"], r["text"], r["tests_found"], r["tests_passed"],
              "yes" if r["covered"] else "no", "; ".join(r["tests"])] for r in req["items"]]
    return [
        write("gqm_metrics.csv", ["goal_id", "goal", "goal_statement", "question_id", "question",
                                  "metric_id", "metric", "procedure", "operator", "target", "unit",
                                  "actual", "met", "kind", "source"], rows),
        write("requirements_traceability.csv", ["requirement_id", "requirement", "tests_found",
                                                "tests_passed", "covered", "tests"], trace),
    ]


LOC_KEYS = ["physical", "blank", "cloc", "ncloc", "loc", "comment_density", "inline_comments",
            "es", "functions", "classes", "bytes", "characters"]


def loc_files(loc):
    files, totals = [], []
    for scope, group in loc["groups"].items():
        files += [[scope, f["file"], f["language"]] + pick(f, LOC_KEYS) for f in group["files"]]
        totals.append([scope, len(group["files"])] + pick(group["total"], LOC_KEYS))
    app = loc["application_total"]
    totals.append(["application_total (python + frontend)", app["files"]] + pick(app, LOC_KEYS))
    return [
        write("loc_files.csv", ["scope", "file", "language"] + LOC_KEYS, files),
        write("loc_summary.csv", ["scope", "files"] + LOC_KEYS, totals),
    ]


def fp_files(fp):
    items = [[i["id"], i["type"], i["name"], i.get("dets", ""), i.get("ftrs", ""), i.get("rets", ""),
              i["complexity"], i["weight"], i.get("requirement", ""), i.get("dets_list", ""),
              i.get("ftrs_list", ""), i.get("note", "")] for i in fp["items"]]
    table = [[t["type"], t["name"]] + [t[level][part] for level in ("simple", "average", "complex")
                                       for part in ("count", "weight", "points")] + [t["total"]]
             for t in fp["summary_table"]]
    gsc = [[g["id"], g["name"], g["rating"], g["reason"]] for g in fp["gsc"]]
    calc = [["UFC", "sum of count x weight over the 15 varieties", fp["ufc"]],
            ["sum(Fi)", "sum of the 14 GSC ratings (0-5)", fp["gsc_sum"]],
            ["TCF", f"0.65 + 0.01 x {fp['gsc_sum']}", fp["tcf"]],
            ["FP", f"{fp['ufc']} x {fp['tcf']}", fp["fp"]]]
    calc += [[f"sensitivity: {key}", "alternative assumption (see function_points.json)", value]
             for key, value in fp["sensitivity"].items()]
    return [
        write("function_points_items.csv", ["id", "type", "name", "dets", "ftrs", "rets",
                                            "complexity", "weight", "requirements", "dets_list",
                                            "ftrs_list", "note"], items),
        write("function_points_ufc_table.csv",
              ["type", "name", "simple_count", "simple_weight", "simple_points", "average_count",
               "average_weight", "average_points", "complex_count", "complex_weight",
               "complex_points", "total_points"], table),
        write("function_points_gsc.csv", ["id", "characteristic", "rating", "justification"], gsc),
        write("function_points_calculation.csv", ["quantity", "formula", "value"], calc),
    ]


COCOMO_KEYS = ["mode", "a", "b", "c", "d", "kloc", "effort_pm", "duration_months", "staff", "cost_sar"]


def cocomo_files(coc):
    selected = coc["selected"]["mode"]
    rows = [["application NCLOC", "yes" if m["mode"] == selected else "no"] + pick(m, COCOMO_KEYS)
            for m in coc["all_modes"]]
    rows += [[f"sensitivity: {name}", "no"] + pick(m, COCOMO_KEYS)
             for name, m in coc["sensitivity"].items()]
    return [write("cocomo.csv", ["size_basis", "selected"] + COCOMO_KEYS, rows)]


HAL_KEYS = ["n1", "n2", "N1", "N2", "n", "N", "V", "D", "E", "T_seconds"]


def halstead_files(hal):
    tokens = []
    for f in hal["key_functions"]:
        for kind in ("operators", "operands"):
            tokens += [[f["function"], f["file"], kind[:-1], token, count]
                       for token, count in sorted(f[kind].items(), key=lambda kv: (-kv[1], kv[0]))]
    return [
        write("halstead_functions.csv", ["file", "function", "line"] + HAL_KEYS,
              [pick(f, ["file", "function", "line"] + HAL_KEYS) for f in hal["functions"]]),
        write("halstead_modules.csv", ["file"] + HAL_KEYS,
              [pick(m, ["file"] + HAL_KEYS) for m in hal["modules"]]),
        write("halstead_key_functions.csv", ["function", "file", "line"] + HAL_KEYS,
              [pick(f, ["function", "file", "line"] + HAL_KEYS) for f in hal["key_functions"]]),
        write("halstead_key_tokens.csv", ["function", "file", "kind", "token", "count"], tokens),
    ]


DECISIONS = ["if", "loop", "except", "boolean", "hidden"]


def cyclomatic_files(cyc):
    rows = [pick(f, ["file", "function", "line", "end_line", "nodes", "edges", "components"])
            + [f["edges"] - f["nodes"] + 2 * f["components"], f["predicate_nodes"],
               f["predicate_nodes"] + 1, f["binary_decisions"] + 1, f["vg"]] + [f["decisions"][k] for k in DECISIONS]
            + [f["cc"], "yes" if f["consistent"] else "no", f["risk"]]
            for f in cyc["functions"]]
    edges, nodes, paths = [], [], []
    for f in cyc["key_functions"]:
        graph = f["graph"]
        nodes += [[f["function"], node, info["kind"], " ".join(map(str, info["lines"])), info["label"]]
                  for node, info in sorted(graph["nodes"].items(), key=lambda kv: int(kv[0]))]
        edges += [[f["function"], src, dst, label] for src, dst, label in graph["edges"]]
        paths += [[f["function"], index, " -> ".join(map(str, path))]
                  for index, path in enumerate(f["paths"], 1)]
    return [
        write("cyclomatic_functions.csv",
              ["file", "function", "line", "end_line", "N_nodes", "E_edges", "P_components",
               "vg_E_minus_N_plus_2P", "predicate_nodes", "predicates_plus_1",
               "sum_outdegree_minus_1_plus_1", "vg"]
              + [f"decisions_{k}" for k in DECISIONS] + ["cc_with_hidden", "consistent", "risk"],
              rows),
        write("flowgraph_nodes.csv", ["function", "node", "kind", "source_lines", "label"], nodes),
        write("flowgraph_edges.csv", ["function", "from_node", "to_node", "branch"], edges),
        write("flowgraph_basis_paths.csv", ["function", "path_no", "path"], paths),
    ]


def test_files(tests, cov):
    by_module = [[module, info["category"], info["passed"], info["failed"], info["error"],
                  info["skipped"]] for module, info in tests["by_module"].items()]
    by_module.append(["TOTAL", "", tests["passed"], tests["failed"], tests["errors"], tests["skipped"]])
    records = [[r["id"], r["module"], tests["by_module"][r["module"]]["category"], r["outcome"],
                r["seconds"], r["detail"]] for r in tests["records"]]
    files = [pick(f, ["file", "statements", "missing", "branches", "partial_branches", "percent"])
             + [" ".join(map(str, f["missing_lines"]))] for f in cov["files"]]
    t = cov["totals"]
    files.append(["TOTAL", t["statements"], t["missing"], t["branches"], t["partial_branches"],
                  cov["percent_combined"], ""])
    return [
        write("test_results.csv", ["test_id", "module", "category", "outcome", "seconds", "detail"],
              records),
        write("test_summary.csv", ["module", "category", "passed", "failed", "errors", "skipped"],
              by_module),
        write("coverage_files.csv", ["file", "statements", "missing_statements", "branches",
                                     "partial_branches", "combined_percent", "missing_lines"], files),
    ]


def supporting_files(mi, mut, work):
    out = [
        write("maintainability_functions.csv", ["file", "function", "line", "V", "CC", "NCLOC", "MI", "band"],
              [pick(f, ["file", "function", "line", "V", "CC", "NCLOC", "MI", "band"])
               for f in mi["functions"]]),
        write("mutation_results.csv", ["file", "mutant", "status"],
              [[m["file"], m["description"], m["status"]] for m in mut["mutants"]]),
    ]
    if work:
        pages = [[path] + pick(p, ["requests", "mean_ms", "median_ms", "p95_ms", "max_ms"])
                 for path, p in work["pages"].items()]
        pages.append(["POST /bookings (create)"] + pick(work["booking_creation"],
                     ["requests", "mean_ms", "median_ms", "p95_ms", "max_ms"]))
        rel = work["reliability"]
        reliability = [[key, rel[key]] for key in rel if not isinstance(rel[key], (dict, list))]
        reliability.append(["integrity_audit_passed", work["integrity_after_workload"]["passed"]])
        out += [write("workload_response_times.csv", ["request", "requests", "mean_ms", "median_ms",
                                                      "p95_ms", "max_ms"], pages),
                write("workload_reliability.csv", ["measure", "value"], reliability)]
    return out


def run():
    load = common.read_json
    if CSV_DIR.exists():
        for old in CSV_DIR.glob("*.csv"):
            old.unlink()
    written = []
    written += gqm_files(load("gqm.json"))
    written += loc_files(load("loc.json"))
    written += fp_files(load("function_points.json"))
    written += cocomo_files(load("cocomo.json"))
    written += halstead_files(load("halstead.json"))
    written += cyclomatic_files(load("cyclomatic.json"))
    written += test_files(load("tests.json"), load("coverage.json"))
    written += supporting_files(load("maintainability.json"), load("mutation.json"), load("workload.json"))
    index = [{"file": name, "rows": rows} for name, rows in written]
    (CSV_DIR / "index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    return index


if __name__ == "__main__":
    for entry in run():
        print(f"{entry['file']:40s} {entry['rows']:5d} rows")
