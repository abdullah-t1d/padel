"""Basic COCOMO estimate (course Chapter 4; Boehm 1981).

    Effort   E    = a x KLOC^b        person-months
    Duration TDEV = c x E^d           months
    Staffing S    = E / TDEV          average persons
    Cost     C    = E x (cost of one person-month)

Constants from the course table:
    organic        a = 3.2  b = 1.05  c = 2.5  d = 0.38
    semi-detached  a = 3.0  b = 1.12  c = 2.5  d = 0.35
    embedded       a = 2.8  b = 1.20  c = 2.5  d = 0.32

Size input: delivered application code measured as NCLOC (comments and
blank lines excluded, tests and measurement scripts excluded).
"""

from . import common

MODES = {
    "organic": (3.2, 1.05, 2.5, 0.38),
    "semi-detached": (3.0, 1.12, 2.5, 0.35),
    "embedded": (2.8, 1.20, 2.5, 0.32),
}
SELECTED_MODE = "organic"
# Explicit assumption (not a measured value): a fully loaded monthly cost for
# one junior developer in Saudi Arabia, used only to convert effort to SAR.
COST_PER_PERSON_MONTH_SAR = 15000
MODE_REASON = ("Small team of two students, a well-understood problem (booking and payment "
               "records), no hardware or real-time constraints and no regulated external "
               "interfaces: this matches the course description of an organic project.")


def estimate(kloc, mode):
    a, b, c, d = MODES[mode]
    effort = a * kloc ** b
    duration = c * effort ** d
    staff = effort / duration
    return {"mode": mode, "a": a, "b": b, "c": c, "d": d, "kloc": round(kloc, 3),
            "effort_pm": round(effort, 2), "duration_months": round(duration, 2),
            "staff": round(staff, 2),
            "cost_sar": round(effort * COST_PER_PERSON_MONTH_SAR, -2)}


def run():
    loc = common.read_json("loc.json")
    app = loc["application_total"]["ncloc"]
    python_only = loc["groups"]["application_python"]["total"]["ncloc"]
    with_tests = app + loc["groups"]["tests"]["total"]["ncloc"]
    kloc = app / 1000
    result = {
        "method": __doc__, "mode_reason": MODE_REASON,
        "cost_per_person_month_sar": COST_PER_PERSON_MONTH_SAR,
        "size_ncloc": app,
        "selected": estimate(kloc, SELECTED_MODE),
        "all_modes": [estimate(kloc, mode) for mode in MODES],
        "sensitivity": {
            "python_only": estimate(python_only / 1000, SELECTED_MODE),
            "including_tests": estimate(with_tests / 1000, SELECTED_MODE),
        },
    }
    common.write_json("cocomo.json", result)
    return result


if __name__ == "__main__":
    data = run()
    print(data["selected"])
    for row in data["all_modes"]:
        print(row)
