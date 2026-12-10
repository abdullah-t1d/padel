"""Verification of the measurement toolkit.

The instruments are checked against the worked examples in the course
lectures and against small programs counted by hand.
"""

import ast
import textwrap
import unittest
from collections import Counter
from unittest import mock

from quality import cocomo, common, cyclomatic, function_points, halstead, loc
from tests.test_web import WebTestCase


class LectureExampleTests(unittest.TestCase):
    def test_cocomo_matches_lecture_example(self):
        # Chapter 4: 50 KLOC, organic -> 3.2 x 50^1.05 = 194.56 person-months
        self.assertAlmostEqual(cocomo.estimate(50, "organic")["effort_pm"], 194.56, delta=0.05)

    def test_function_points_match_spelling_checker_example(self):
        # Chapter 4: 2 EI, 3 EO, 2 EQ, 2 external files, 1 internal file, all average -> UFC 58
        items = ([{"type": "EI"}] * 2 + [{"type": "EO"}] * 3 + [{"type": "EQ"}] * 2
                 + [{"type": "EIF"}] * 2 + [{"type": "ILF"}])
        items = [dict(i, complexity="average") for i in items]
        ufc = function_points.ufc(items, function_points.COURSE_WEIGHTS)
        self.assertEqual(ufc, 58)
        tcf = 0.65 + 0.01 * (3 * 6 + 5 * 2)
        self.assertAlmostEqual(tcf, 0.93)
        self.assertAlmostEqual(ufc * tcf, 53.94, places=2)

    def test_halstead_formulas_match_lecture_example(self):
        # Chapter 4: n1 = 14, n2 = 10, N1 = 53, N2 = 38 -> V = 417.23, D = 26.6, T ~ 616 s
        operators = Counter({f"op{i}": 1 for i in range(13)})
        operators["op13"] = 53 - 13
        operands = Counter({f"x{i}": 1 for i in range(9)})
        operands["x9"] = 38 - 9
        m = halstead.metrics(operators, operands)
        self.assertEqual((m["n"], m["N"]), (24, 91))
        self.assertAlmostEqual(m["V"], 417.23, places=2)
        self.assertAlmostEqual(m["D"], 26.6, places=2)
        self.assertAlmostEqual(m["T_seconds"], 616.6, delta=1)


class LocCounterTests(unittest.TestCase):
    def test_python_line_classification(self):
        source = textwrap.dedent('''\
            """Module docstring
            on two lines."""

            # a comment line
            def f(x):  # inline comment
                """Docstring."""

                return x + 1
            ''')
        result = loc.classify_python(source)
        self.assertEqual(result["physical"], 8)
        self.assertEqual(result["blank"], 2)
        self.assertEqual(result["cloc"], 4)       # 2 module docstring + comment + docstring
        self.assertEqual(result["ncloc"], 2)      # def line and return line
        self.assertEqual(result["inline_comments"], 1)

    def test_css_and_js_comments(self):
        css = "/* header\n   block */\nbody { color: red; } /* inline */\n\n"
        self.assertEqual({k: loc.classify_c_like(css, False)[k] for k in ("cloc", "ncloc", "blank")},
                         {"cloc": 2, "ncloc": 1, "blank": 1})
        js = "// note\nvar a = 'http://x'; // c\n"
        result = loc.classify_c_like(js, True)
        self.assertEqual((result["cloc"], result["ncloc"]), (1, 1))


class HalsteadCountingTests(unittest.TestCase):
    def test_hand_counted_function(self):
        source = textwrap.dedent('''\
            def total(prices, discount):
                """Ignored docstring."""
                result = sum(prices) - discount
                if result < 0:
                    return 0
                return result
            ''')
        tree = ast.parse(source)
        skip = halstead.excluded_lines(tree)
        tokens = [t for t in halstead.significant_tokens(source) if t[2] not in skip]
        operators, operands = halstead.count_tokens(tokens)
        self.assertEqual(operators, Counter({"=": 1, "sum()": 1, "()": 1, "-": 1, "if": 1,
                                             "<": 1, ":": 1, "return": 2}))
        self.assertEqual(operands, Counter({"result": 3, "prices": 1, "discount": 1, "0": 2}))

    def test_unary_minus_and_fstring(self):
        tokens = list(halstead.significant_tokens('x = -1\ny = f"{x} items"\n'))
        operators, operands = halstead.count_tokens(tokens)
        self.assertEqual(operators["-u"], 1)
        self.assertIn('f"{x} items"', operands)


class FlowgraphTests(unittest.TestCase):
    def analyse(self, source):
        func = ast.parse(textwrap.dedent(source)).body[0]
        return cyclomatic.analyse_function(func, common.ROOT / "app.py")

    def test_sequence_has_complexity_one(self):
        result = self.analyse("def f(a):\n    b = a\n    return b\n")
        self.assertEqual((result["nodes"], result["edges"], result["vg"]), (3, 2, 1))

    def test_compound_condition_loop_and_try(self):
        result = self.analyse('''
            def f(items, limit):
                total = 0
                for item in items:
                    if item > 0 and item < limit:
                        total += item
                try:
                    return 100 // total
                except ZeroDivisionError:
                    return 0
            ''')
        # decisions: for, if, and, except = 4 -> V(G) = 5
        self.assertEqual(result["vg"], 5)
        self.assertEqual(result["cc"], 5)
        self.assertEqual(result["edges"] - result["nodes"] + 2, result["vg"])
        self.assertTrue(result["consistent"])

    def test_while_break_continue(self):
        result = self.analyse('''
            def f(n):
                while n > 0:
                    n -= 1
                    if n == 5:
                        continue
                    if n == 2:
                        break
                return n
            ''')
        self.assertEqual(result["vg"], 4)

    def test_hidden_decisions_are_reported(self):
        result = self.analyse("def f(xs):\n    return [x for x in xs if x] or None\n")
        self.assertEqual(result["vg"], 1)
        self.assertEqual(result["decisions"]["hidden"], 3)
        self.assertEqual(result["cc"], 4)

    def test_basis_paths_count_equals_vg(self):
        source = "def f(a, b):\n    if a:\n        x = 1\n    if b:\n        x = 2\n    return 0\n"
        result = self.analyse(source)
        nodes = result["graph"]["nodes"]
        paths, _ = cyclomatic.basis_paths(nodes, result["graph"]["edges"], 1, len(nodes), result["vg"])
        self.assertEqual(len(paths), result["vg"])


class FunctionPointComplexityTests(unittest.TestCase):
    def test_ifpug_matrices(self):
        cases = [({"type": "EI", "dets": 4, "ftrs": 1}, "simple"),
                 ({"type": "EI", "dets": 16, "ftrs": 2}, "complex"),
                 ({"type": "EI", "dets": 3, "ftrs": 3}, "average"),
                 ({"type": "EO", "dets": 19, "ftrs": 3}, "average"),
                 ({"type": "EQ", "dets": 20, "ftrs": 4}, "complex"),
                 ({"type": "ILF", "dets": 19, "rets": 1}, "simple"),
                 ({"type": "EIF", "dets": 51, "rets": 6}, "complex")]
        for item, expected in cases:
            with self.subTest(item=item):
                self.assertEqual(function_points.complexity(item), expected)


class QualityPageTests(WebTestCase):
    def test_quality_page_shows_measured_values(self):
        summary = common.read_json("summary.json")
        if summary is None:
            self.skipTest("measurement results not generated yet")
        status, html, _ = self.get("/quality")
        self.assertEqual(status, 200)
        self.assertIn(f"{summary['tests']['passed']} / {summary['tests']['total']}", html)
        self.assertIn(str(summary["function_points"]["fp"]), html)
        self.assertIn("Goal-Question-Metric", html)

    def test_flowgraph_images_served(self):
        if not (common.FLOWGRAPHS / "validate_booking.png").exists():
            self.skipTest("flowgraphs not generated yet")
        self.assertEqual(self.get("/quality/flowgraphs/validate_booking.png")[0], 200)
        self.assertEqual(self.get("/quality/flowgraphs/missing.png")[0], 404)

    def test_unexpected_error_shows_friendly_page(self):
        app = self.server.RequestHandlerClass.app
        with mock.patch.object(app, "routes", [("GET", r"/", self._boom)]), \
                mock.patch("traceback.print_exc"):
            status, html, _ = self.get("/")
        self.assertEqual(status, 500)
        self.assertIn("No changes were saved", html)
        self.assertNotIn("Traceback", html)

    @staticmethod
    def _boom(*args):
        raise RuntimeError("simulated defect")


class MeasurementCsvTests(unittest.TestCase):
    """The CSV files must reproduce the JSON results they are derived from."""

    @classmethod
    def setUpClass(cls):
        from quality import common
        if common.read_json("gqm.json") is None:
            raise unittest.SkipTest("no measurement results yet; run python -m quality.run_all")
        cls.common = common

    def read(self, name):
        import csv
        path = self.common.RESULTS / "csv" / name
        with open(path, newline="", encoding="utf-8") as handle:
            return list(csv.DictReader(handle))

    def test_csv_rows_match_json(self):
        from quality import export_csv
        export_csv.run()
        gqm = self.common.read_json("gqm.json")
        self.assertEqual(len(self.read("gqm_metrics.csv")), gqm["metrics_total"])
        cyc = self.common.read_json("cyclomatic.json")
        rows = self.read("cyclomatic_functions.csv")
        self.assertEqual(len(rows), cyc["summary"]["functions"])
        for row in rows:
            # E - N + 2P always equals sum(out-degree - 1) + 1; it equals P + 1
            # whenever every predicate node is two-way.
            self.assertEqual(row["vg_E_minus_N_plus_2P"], row["sum_outdegree_minus_1_plus_1"])
        multiway = [r for r in rows if r["predicates_plus_1"] != r["vg"]]
        self.assertTrue(all(int(r["predicates_plus_1"]) < int(r["vg"]) for r in multiway))
        fp = self.common.read_json("function_points.json")
        calc = {r["quantity"]: r["value"] for r in self.read("function_points_calculation.csv")}
        self.assertEqual(float(calc["FP"]), fp["fp"])
        tests = self.common.read_json("tests.json")
        self.assertEqual(len(self.read("test_results.csv")), tests["total"])


if __name__ == "__main__":
    unittest.main()
