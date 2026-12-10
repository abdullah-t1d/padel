"""Maintainability Index (course Chapter 6).

    MI = 171 - 5.2 x ln(V) - 0.23 x CC - 16.2 x ln(LOC)

V is the Halstead volume, CC the cyclomatic complexity and LOC the number
of code lines (NCLOC) of the function. Course interpretation:
85-100 highly maintainable, 65-85 moderately maintainable, below 65 low.
Values above 100 are possible for very small functions and are reported
unchanged. Functions with V = 0 (fewer than two distinct tokens) are skipped
because ln(0) is undefined.
"""

import ast
import math

from . import common, loc


def band(mi):
    if mi >= 85:
        return "high"
    if mi >= 65:
        return "moderate"
    return "low"


def run():
    halstead = {(f["file"], f["function"], f["line"]): f
                for f in common.read_json("halstead.json")["functions"]}
    cyclomatic = {(f["file"], f["function"], f["line"]): f
                  for f in common.read_json("cyclomatic.json")["functions"]}
    rows, skipped = [], 0
    for path in common.files(common.APPLICATION_PYTHON):
        text = path.read_text(encoding="utf-8")
        tree = ast.parse(text)
        code, _ = loc.line_sets(text, tree)
        for func in ast.walk(tree):
            if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            key = (common.rel(path), func.name, func.lineno)
            volume = halstead[key]["V"]
            cc = cyclomatic[key]["cc"]
            ncloc = len([n for n in code if func.lineno <= n <= func.end_lineno])
            if volume <= 0:
                skipped += 1
                continue
            mi = 171 - 5.2 * math.log(volume) - 0.23 * cc - 16.2 * math.log(ncloc)
            rows.append({"file": key[0], "function": func.name, "line": func.lineno,
                         "V": volume, "CC": cc, "NCLOC": ncloc, "MI": round(mi, 2),
                         "band": band(mi)})
    values = [r["MI"] for r in rows]
    modules = {}
    for row in rows:
        modules.setdefault(row["file"], []).append(row)
    module_rows = []
    for file, items in modules.items():
        avg_v = sum(i["V"] for i in items) / len(items)
        avg_cc = sum(i["CC"] for i in items) / len(items)
        avg_loc = sum(i["NCLOC"] for i in items) / len(items)
        mi = 171 - 5.2 * math.log(avg_v) - 0.23 * avg_cc - 16.2 * math.log(avg_loc)
        module_rows.append({"file": file, "functions": len(items), "avg_V": round(avg_v, 1),
                            "avg_CC": round(avg_cc, 2), "avg_NCLOC": round(avg_loc, 1),
                            "MI": round(mi, 2), "band": band(mi)})
    result = {
        "method": __doc__, "functions": rows, "modules": module_rows,
        "summary": {"functions_measured": len(rows), "functions_skipped": skipped,
                    "mean_MI": round(sum(values) / len(values), 2), "min_MI": min(values),
                    "min_function": min(rows, key=lambda r: r["MI"])["function"],
                    "bands": {b: sum(1 for r in rows if r["band"] == b)
                              for b in ("high", "moderate", "low")},
                    "share_at_least_65": round(sum(1 for v in values if v >= 65) / len(values), 4)},
    }
    common.write_json("maintainability.json", result)
    return result


if __name__ == "__main__":
    print(run()["summary"])
