"""Software Quality Metrics page.

All values are loaded from the JSON files written by ``python -m
quality.run_all``; nothing on this page is typed in by hand. Each value is
tagged as measured (produced by running a tool), classified (depends on a
documented manual classification) or estimated (a model prediction).
"""

import json

from .layout import card, empty_state, esc, kpi, page, table

SECTIONS = (("gqm", "GQM"), ("loc", "LOC"), ("fp", "Function Points"), ("cocomo", "COCOMO"),
            ("halstead", "Halstead"), ("cc", "Cyclomatic complexity"), ("tests", "Tests & coverage"),
            ("mi", "Maintainability"), ("runtime", "Performance & reliability"),
            ("limits", "Limitations"))


def kind_tag(kind):
    return f"<span class='kind-tag kind-{esc(kind)}'>{esc(kind)}</span>"


MET_BADGES = {True: "<span class='badge badge-ok'>Met</span>",
              False: "<span class='badge badge-bad'>Not met</span>"}


def met_badge(met):
    return MET_BADGES[bool(met)]


def load(results_dir):
    data = {}
    for name in ("summary", "gqm", "function_points", "cocomo", "coverage"):
        path = results_dir / f"{name}.json"
        if not path.exists():
            return None
        data[name] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _headline(s):
    return "".join((
        kpi("Tests passed", f"{s['tests']['passed']} / {s['tests']['total']}", "measured"),
        kpi("Statement coverage", f"{s['coverage']['statement_percent']}%",
            f"branches {s['coverage']['branch_percent']}%"),
        kpi("Requirements covered", f"{s['requirements']['covered']} / {s['requirements']['total']}",
            "traceability matrix"),
        kpi("Function Points", f"{s['function_points']['fp']}", "classified"),
        kpi("Application NCLOC", f"{s['loc']['application']['ncloc']:,}", "measured"),
        kpi("GQM targets met", f"{s['gqm']['metrics_met']} / {s['gqm']['metrics_total']}",
            "see below", "accent"),
    ))


def _gqm_section(gqm):
    blocks = []
    for goal in gqm["goals"]:
        rows = []
        for question in goal["questions"]:
            for m in question["metrics"]:
                rows.append([f"{esc(question['id'])} {esc(question['text'])}",
                             f"<strong>{esc(m['id'])}</strong> {esc(m['name'])}"
                             f"<br><small class='hint'>{esc(m['procedure'])}</small>",
                             f"{esc(m['operator'])} {esc(m['target'])} {esc(m['unit'])}",
                             f"<strong>{esc(m['actual'])}</strong> {esc(m['unit'])}",
                             met_badge(m["met"]), kind_tag(m["kind"])])
        blocks.append(f"<div class='gqm-goal'><h3>{esc(goal['id'])} {esc(goal['name'])} "
                      f"{met_badge(goal['met'])}</h3><p>{esc(goal['goal'])}</p>"
                      + table(["Question", "Metric", "Target", "Actual", "Result", "Kind"], rows)
                      + "</div>")
    return "".join(blocks)


def _loc_section(s):
    rows = [[esc(m["file"]), esc(m["language"]), str(m["physical"]), str(m["blank"]), str(m["cloc"]),
             str(m["ncloc"]), str(m["loc"]), f"{100 * m['comment_density']:.1f}%"]
            for m in s["loc"]["modules"]]
    for label, t in (("Python total", s["loc"]["python"]), ("CSS + JS total", s["loc"]["frontend"]),
                     ("Application total", s["loc"]["application"])):
        rows.append([f"<strong>{label}</strong>", "", str(t["physical"]), str(t["blank"]),
                     str(t["cloc"]), f"<strong>{t['ncloc']}</strong>", str(t["loc"]),
                     f"{100 * t['comment_density']:.1f}%"])
    return ("<p class='formula'>LOC = NCLOC + CLOC &nbsp;&middot;&nbsp; comment density = CLOC / LOC"
            " &nbsp;&middot;&nbsp; blank lines excluded</p>"
            + table(["Module", "Language", "Physical", "Blank", "CLOC", "NCLOC", "LOC", "Density"], rows))


def _fp_section(fp):
    rows = [[f"{esc(r['type'])} &ndash; {esc(r['name'])}"]
            + [f"{r[level]['count']} &times; {r[level]['weight']}" for level in ("simple", "average", "complex")]
            + [str(r["total"])] for r in fp["summary_table"]]
    items = [[esc(i["id"]), esc(i["name"]), str(i["dets"]), str(i.get("ftrs", i.get("rets"))),
              esc(i["complexity"]), str(i["weight"])] for i in fp["items"]]
    sens = fp["sensitivity"]
    return (f"<p class='formula'>UFC = {fp['ufc']} &nbsp; TCF = 0.65 + 0.01 &times; {fp['gsc_sum']} = {fp['tcf']}"
            f" &nbsp; FP = UFC &times; TCF = {fp['ufc']} &times; {fp['tcf']} = <strong>{fp['fp']}</strong></p>"
            f"<p>{kind_tag('classified')} Item types, DET/FTR/RET counts and the 14 ratings are manual; "
            "complexity follows the IFPUG matrices and weights the course table.</p>"
            + table(["Type", "Simple", "Average", "Complex", "Points"], rows)
            + "<details class='chart-table'><summary>All counted items</summary>"
            + table(["ID", "Function", "DET", "FTR/RET", "Complexity", "Weight"], items) + "</details>"
            + f"<p class='hint'>Sensitivity: IFPUG file weights give FP {sens['ifpug_weights_fp']}; "
              f"excluding the Courts file gives FP {sens['courts_excluded_fp']}. "
              f"Application NCLOC per FP: {fp['ncloc_per_fp']}.</p>")


def _cocomo_section(c):
    sel = c["selected"]
    rows = [[esc(m["mode"].title()), f"{m['a']}, {m['b']}, {m['c']}, {m['d']}", str(m["effort_pm"]),
             str(m["duration_months"]), str(m["staff"]), f"SAR {m['cost_sar']:,.0f}"] for m in c["all_modes"]]
    return (f"<p class='formula'>E = a &times; KLOC<sup>b</sup> = {sel['a']} &times; {sel['kloc']}<sup>{sel['b']}</sup>"
            f" = <strong>{sel['effort_pm']} person-months</strong> &nbsp; TDEV = c &times; E<sup>d</sup> = "
            f"<strong>{sel['duration_months']} months</strong> &nbsp; staff = E / TDEV = <strong>{sel['staff']}</strong></p>"
            f"<p>{kind_tag('estimated')} Organic mode selected. {esc(c['mode_reason'])} Cost uses an assumed "
            f"SAR {c['cost_per_person_month_sar']:,} per person-month: <strong>SAR {sel['cost_sar']:,.0f}</strong>.</p>"
            + table(["Mode", "a, b, c, d", "Effort (PM)", "Duration (months)", "Staff", "Cost"], rows))


def _halstead_section(s):
    rows = [[f"{esc(f['title'])}<br><small class='hint'>{esc(f['function'])}()</small>", str(f["n1"]),
             str(f["n2"]), str(f["N1"]), str(f["N2"]), str(f["n"]), str(f["N"]), str(f["V"]), str(f["D"]),
             f"{f['E']:,.0f}", str(f["T_seconds"])] for f in s["halstead"]["key_functions"]]
    return ("<p class='formula'>n = n1 + n2 &nbsp; N = N1 + N2 &nbsp; V = N log<sub>2</sub> n &nbsp; "
            "D = (n1/2)(N2/n2) &nbsp; E = D &times; V &nbsp; T = E / 18 s</p>"
            + table(["Function", "n1", "n2", "N1", "N2", "n", "N", "V", "D", "E", "T (s)"], rows))


def _cc_section(s):
    cs = s["cyclomatic"]["summary"]
    rows = [[f"{esc(f['title'])}<br><small class='hint'>{esc(f['function'])}()</small>", str(f["nodes"]),
             str(f["edges"]), str(f["predicate_nodes"]), f"{f['edges']} &minus; {f['nodes']} + 2 = <strong>{f['vg']}</strong>",
             str(f["cc"])] for f in s["cyclomatic"]["key_functions"]]
    top = [[esc(f["function"]), esc(f["file"]), str(f["cc"]), esc(f["risk"])] for f in s["cyclomatic"]["top"]]
    images = "".join(
        f"<figure class='flowgraph'><img loading='lazy' src='/quality/flowgraphs/{esc(f['function'])}.png' "
        f"alt='Control-flow graph of {esc(f['function'])}'><figcaption class='hint'>{esc(f['title'])}</figcaption></figure>"
        for f in s["cyclomatic"]["key_functions"])
    return (f"<p class='formula'>V(G) = E &minus; N + 2P &nbsp;&middot;&nbsp; {cs['functions']} functions, mean "
            f"{cs['mean_cc']}, max {cs['max_cc']} ({esc(cs['max_cc_function'])}), above 10: {cs['over_10']}; "
            f"graph vs decision-count disagreements: {len(cs['graph_vs_count_mismatches'])}</p>"
            + table(["Function", "N", "E", "Predicates", "V(G)", "Decisions + 1"], rows)
            + "<details class='chart-table'><summary>Flowgraphs</summary>" + images + "</details>"
            + "<h3 class='hint'>Most complex functions</h3>" + table(["Function", "File", "CC", "Risk"], top))


def _tests_section(s, coverage):
    rows = [[esc(m), esc(v["category"]), str(v["passed"]), str(v["failed"] + v["error"])]
            for m, v in s["tests"]["by_module"].items()]
    cov_rows = [[esc(f["file"]), str(f["statements"]), str(f["missing"]), str(f["branches"]),
                 f"{f['percent']}%"] for f in coverage["files"]]
    return (f"<p>{kind_tag('measured')} {s['tests']['passed']} of {s['tests']['total']} tests passed in "
            f"{s['tests']['duration_seconds']} s. {esc(s['coverage']['tool'])}: statements "
            f"{s['coverage']['statement_percent']}%, branches {s['coverage']['branch_percent']}%. "
            f"Mutation score {s['mutation']['killed']}/{s['mutation']['total']}.</p>"
            + table(["Test module", "Area", "Passed", "Failed"], rows)
            + "<details class='chart-table'><summary>Coverage per file</summary>"
            + table(["File", "Statements", "Missed", "Branches", "Coverage"], cov_rows) + "</details>")


def _runtime_section(s):
    w = s["workload"]
    rel = w["reliability"]
    audit_rows = [[esc(k.replace("_", " ").capitalize()), str(v)]
                  for k, v in w["integrity"].items() if k != "passed"]
    return (f"<p>{kind_tag('measured')} Worst page p95 response time <strong>{w['worst_page_p95_ms']} ms</strong>; "
            f"booking creation p95 <strong>{w['booking_creation_p95_ms']} ms</strong>. "
            f"{rel['operations']} operations from {rel['threads']} concurrent clients: "
            f"<strong>{rel['failures']}</strong> failures, {rel['server_errors']} server errors, "
            f"{rel['throughput_rps']} requests/s.</p>"
            + table(["Integrity check after workload", "Violations"], audit_rows))


def render(results_dir):
    data = load(results_dir)
    if data is None:
        body = empty_state("No measurement results found. Run: python -m quality.run_all")
        return page("Software Quality Metrics", "quality", body)
    s = data["summary"]
    mi = s["maintainability"]
    toc = "".join(f"<a href='#{key}'>{label}</a>" for key, label in SECTIONS)
    limits = "".join(f"<li>{esc(x)}</li>" for x in s["limitations"])
    recs = "".join(f"<li>{esc(x)}</li>" for x in s["recommendations"])
    body = f"""
<nav class="toc" aria-label="Sections">{toc}</nav>
<section class="kpi-grid" aria-label="Headline results">{_headline(s)}</section>
<p class="hint">{kind_tag('measured')} produced by running a tool &nbsp; {kind_tag('classified')} depends on a
documented manual classification &nbsp; {kind_tag('estimated')} model prediction.
Results generated {esc(s['environment']['generated_at'])} (Python {esc(s['environment']['python'])}).</p>
<div id="gqm">{card("Goal-Question-Metric evaluation", _gqm_section(data['gqm']))}</div>
<div id="loc">{card("Lines of code", _loc_section(s))}</div>
<div class="grid-2"><div id="fp">{card("Function Points", _fp_section(data['function_points']))}</div>
<div id="cocomo">{card("Basic COCOMO", _cocomo_section(data['cocomo']))}</div></div>
<div id="halstead">{card("Halstead metrics (key functions)", _halstead_section(s))}</div>
<div id="cc">{card("Flowgraphs and cyclomatic complexity", _cc_section(s))}</div>
<div id="tests">{card("Automated tests and coverage", _tests_section(s, data['coverage']))}</div>
<div class="grid-2"><div id="mi">{card("Maintainability Index", f"<p class='formula'>MI = 171 &minus; 5.2 ln V &minus; 0.23 CC &minus; 16.2 ln LOC</p><p>{kind_tag('measured')} Mean MI <strong>{mi['mean_MI']}</strong>, minimum {mi['min_MI']} ({esc(mi['min_function'])}). High: {mi['bands']['high']}, moderate: {mi['bands']['moderate']}, low: {mi['bands']['low']}.</p>")}</div>
<div id="runtime">{card("Performance and reliability", _runtime_section(s))}</div></div>
<div id="limits" class="grid-2">{card("Limitations", f"<ul>{limits}</ul><p class='hint'>{esc(s['tools']['sourcemonitor'])}</p>")}
{card("Recommendations", f"<ul>{recs}</ul>")}</div>
"""
    return page("Software Quality Metrics", "quality", body, None,
                "Reproducible results from python -m quality.run_all (CCSW 415 measurement techniques).")
