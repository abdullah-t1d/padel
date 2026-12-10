"""Function Point analysis (course Chapter 4; Albrecht 1979).

Steps (as in the lecture)
-------------------------
1. Identify items of each type (EI, EO, EQ, internal files, external files).
2. Rate each item simple / average / complex.
3. Assign the weight from the course table.
4. UFC = sum of (count x weight) over the 15 varieties.
5. TCF = 0.65 + 0.01 x sum(F1..F14), each Fi rated 0..5.
6. FP  = UFC x TCF.

The classification itself (step 1) is manual and stored in fp_model.json.
Step 2 is derived reproducibly from the DET/FTR/RET counts using the IFPUG
4.3 complexity matrices, so that the "subjective" rating is documented.
"""

import json

from . import common

# Course table (Fenton & Bieman, Table 8.2). Note the course's order:
# external files 7/10/15 and internal files 5/7/10.
COURSE_WEIGHTS = {
    "EI": (3, 4, 6), "EO": (4, 5, 7), "EQ": (3, 4, 6),
    "EIF": (7, 10, 15), "ILF": (5, 7, 10),
}
# IFPUG Counting Practices Manual 4.3 weights, used only for sensitivity.
IFPUG_WEIGHTS = {
    "EI": (3, 4, 6), "EO": (4, 5, 7), "EQ": (3, 4, 6),
    "EIF": (5, 7, 10), "ILF": (7, 10, 15),
}
LEVELS = ("simple", "average", "complex")
TYPE_NAMES = {"EI": "External inputs", "EO": "External outputs", "EQ": "External inquiries",
              "ILF": "Internal logical files", "EIF": "External interface files"}


def _band(value, limits):
    """Return 0, 1 or 2 depending on which band ``value`` falls into."""
    if value <= limits[0]:
        return 0
    if value <= limits[1]:
        return 1
    return 2


MATRIX = (("simple", "simple", "average"),
          ("simple", "average", "complex"),
          ("average", "complex", "complex"))


def complexity(item):
    kind = item["type"]
    if kind == "EI":
        return MATRIX[_band(item["ftrs"], (1, 2))][_band(item["dets"], (4, 15))]
    if kind in ("EO", "EQ"):
        return MATRIX[_band(item["ftrs"], (1, 3))][_band(item["dets"], (5, 19))]
    return MATRIX[_band(item["rets"], (1, 5))][_band(item["dets"], (19, 50))]


def ufc(items, weights):
    return sum(weights[i["type"]][LEVELS.index(i["complexity"])] for i in items)


def run():
    model = json.loads((common.ROOT / "quality" / "fp_model.json").read_text(encoding="utf-8"))
    items = model["items"]
    for item in items:
        item["complexity"] = complexity(item)
        item["weight"] = COURSE_WEIGHTS[item["type"]][LEVELS.index(item["complexity"])]
    table = []
    for kind in ("EI", "EO", "EQ", "ILF", "EIF"):
        row = {"type": kind, "name": TYPE_NAMES[kind]}
        for level, weight in zip(LEVELS, COURSE_WEIGHTS[kind]):
            count = sum(1 for i in items if i["type"] == kind and i["complexity"] == level)
            row[level] = {"count": count, "weight": weight, "points": count * weight}
        row["total"] = sum(row[level]["points"] for level in LEVELS)
        table.append(row)
    total_ufc = sum(row["total"] for row in table)
    gsc_sum = sum(f["rating"] for f in model["gsc"])
    tcf = round(0.65 + 0.01 * gsc_sum, 2)
    fp = round(total_ufc * tcf, 2)
    ifpug_ufc = ufc(items, IFPUG_WEIGHTS)
    without_courts = [i for i in items if i["id"] != "ILF4"]
    loc = common.read_json("loc.json")
    ncloc = loc["application_total"]["ncloc"] if loc else None
    python_ncloc = loc["groups"]["application_python"]["total"]["ncloc"] if loc else None
    result = {
        "method": __doc__, "boundary": model["boundary"], "excluded": model["excluded"],
        "items": items, "summary_table": table, "ufc": total_ufc,
        "gsc": model["gsc"], "gsc_sum": gsc_sum, "tcf": tcf, "fp": fp,
        "fp_rounded": round(fp),
        "counts": {kind: sum(1 for i in items if i["type"] == kind) for kind in COURSE_WEIGHTS},
        "sensitivity": {
            "ifpug_weights_ufc": ifpug_ufc,
            "ifpug_weights_fp": round(ifpug_ufc * tcf, 2),
            "courts_excluded_ufc": ufc(without_courts, COURSE_WEIGHTS),
            "courts_excluded_fp": round(ufc(without_courts, COURSE_WEIGHTS) * tcf, 2),
            "all_average_ufc": sum(COURSE_WEIGHTS[i["type"]][1] for i in items),
        },
        "ncloc_per_fp": round(ncloc / fp, 1) if ncloc else None,
        "python_ncloc_per_fp": round(python_ncloc / fp, 1) if python_ncloc else None,
    }
    common.write_json("function_points.json", result)
    return result


if __name__ == "__main__":
    data = run()
    for row in data["summary_table"]:
        print(row["type"], {lvl: row[lvl]["count"] for lvl in LEVELS}, row["total"])
    print("UFC", data["ufc"], "TCF", data["tcf"], "FP", data["fp"], data["sensitivity"])
