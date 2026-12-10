# Verification of the measurement techniques against the course materials

This document checks every formula, constant and counting rule used by the
measurement toolkit in [`quality/`](../../quality) against the CCSW 415
lecture slides (Software Quality and Metrics, University of Jeddah). The
lectures cite Fenton & Bieman, *Software Metrics: A Rigorous and Practical
Approach* (chapters 8 and 9).

The slides themselves are copyrighted course material and are **not** included
in this repository. Each item below gives only the slide reference and the
fact being checked.

The verification has three parts:

1. **Reading the slides.** The text of the slides was extracted and read for
   this document.
2. **Comparing with the code.** Each slide's formula and constants were
   compared with the code.
3. **Re-running the lecture examples.** Every worked example in the lectures
   was re-run through the toolkit as an automated unit test, in the
   `LectureExampleTests` class of
   [`tests/test_quality_tools.py`](../../tests/test_quality_tools.py). If the
   toolkit ever disagrees with a lecture example, the test suite fails.

The measured values themselves are in [`METRICS.md`](METRICS.md) and the JSON
files in this folder.

| # | Technique | Lecture reference | Implementation | Status |
|---|-----------|-------------------|----------------|--------|
| 1 | GQM | Ch. 3, slides 28–40 | `quality/gqm.py`, `quality/requirements.json` | Verified |
| 2 | Function Points | Ch. 4, slides 41–53 | `quality/function_points.py`, `quality/fp_model.json` | Verified (lecture example reproduced) |
| 3 | COCOMO | Ch. 4, slides 62–70 | `quality/cocomo.py` | Verified (lecture example reproduced) |
| 4 | LOC | Ch. 4, slides 11–28 | `quality/loc.py` | Verified (hand count reproduced) |
| 5 | Halstead | Ch. 4, slides 29–40 | `quality/halstead.py` | Verified (lecture example reproduced) |
| 6 | Flowgraphs and V(G) | Ch. 5, slides 22–42 | `quality/cyclomatic.py`, `quality/flowgraph_draw.py` | Verified (two independent counts agree) |
| + | Maintainability Index (supporting) | Ch. 6, slide 28 | `quality/maintainability.py` | Verified |

---

## 1. Goal–Question–Metric (GQM)

**Course definition (Ch. 3, slides 29 and 40):**

- Identify the overall goals, generate questions whose answers you want to
  know, then analyse each question to identify metrics.
- Goals follow the template *"To (characterize / evaluate / predict / …) the
  (process / product / …) in order to (understand / improve / …) it"*.

**Implementation:**

- Six goals are each written in the template form: correctness, booking
  integrity, payment integrity, maintainability, performance and usability of
  the evidence.
- Each goal has questions, and each question has metrics with an explicit
  target.
- `quality/gqm.py` evaluates every metric from the generated measurement files
  rather than from hand-typed numbers.
- Each metric carries a kind tag: *measured* (observed by running the code),
  *classified* (a counted judgement such as FP complexity) or *estimated*
  (model output such as COCOMO).
- The quality page and `gqm.json` show the GQM tree with the actual value and a
  met/not-met badge for each metric.

**Honesty check:** any metric that misses its target is reported as not met
(for example, comment density). Targets were not changed to make results pass.

## 2. Function Points

**Course definition (Ch. 4, slides 43–53):**

- **Step 1:** count the external inputs, outputs, inquiries, internal files and
  external interface files.
- **Step 2:** rate each item simple, average or complex.
- **Steps 3–4:** UFC is the weighted sum over the 15 varieties.
- **Step 5:** TCF = 0.65 + 0.01 × ΣFᵢ, with 14 factors each rated 0–5.
- **Step 6:** FP = UFC × TCF.

**Implementation:**

- **Counting is manual and documented.** The model in `quality/fp_model.json`
  lists every counted item, the reason it was counted and its DET/FTR/RET
  figures.
- **Complexity follows standard thresholds.** It is derived from the standard
  IFPUG DET/FTR and DET/RET matrices, so the simple/average/complex judgement
  is reproducible.
- **Weights match the course table.** The weights are those of the course
  weight table (Fenton Table 8.2; average weights 4/5/4/10/7).
- **TCF uses the slide formula exactly.** The 14 ratings are listed, each with
  a justification.

**Evidence:** `test_function_points_match_spelling_checker_example`
re-computes the spelling-checker example from slides 51–53 and gets the lecture's results:

- UFC = 4A + 5B + 4C + 10D + 7E = **58**
- TCF = 0.65 + 0.01 × 28 = **0.93**
- FP = **53.94**

**Classification:** FP is a *classified* value. The counts are judgements made
by the authors, so a different counter could produce a slightly different
total.

## 3. COCOMO (basic)

**Course definition (Ch. 4, slides 63–70):**

- Effort is E = a · S^b person-months, with S in KLOC.
- Duration is D = c · E^d months.
- The constant table on slide 67 is:

  | Mode | a | b | c | d |
  |---|---|---|---|---|
  | Organic | 3.2 | 1.05 | 2.5 | 0.38 |
  | Semi-detached | 3.0 | 1.12 | 2.5 | 0.35 |
  | Embedded | 2.8 | 1.20 | 2.5 | 0.32 |

- Cost = effort × cost of one person-month (slide 70).

**Implementation:**

- `quality/cocomo.py` uses exactly the constants from slide 67. These are the
  values taught in the course, which differ from the 2.4/1.05 organic constants
  found in some textbooks.
- **Size input:** S is the measured NCLOC of the application (Python, CSS and
  JavaScript, with tests and measurement scripts excluded), divided by 1000.
- **Mode choice:** the organic mode is selected and justified (a small team and
  a well-understood problem). All three modes are reported for comparison.
- **Cost assumption:** the cost per person-month (SAR 15,000) is an explicit
  assumption, not a measurement.

**Evidence:** `test_cocomo_matches_lecture_example` reproduces slide 68:
3.2 × 50^1.05 = **194.56** person-months.

**Classification:** COCOMO outputs are *estimates*. A model calibrated on 1970s
projects is not expected to predict the effort of a two-person student project
accurately. The figure is reported as a model output, not as the effort
actually spent.

## 4. Lines of Code

**Course definition (Ch. 4, slides 17–28):**

- NCLOC is non-commented source lines, excluding comments and blank lines
  (Hewlett-Packard definition).
- CLOC is recorded separately, total size is **LOC = NCLOC + CLOC**, and
  comment density is **CLOC / LOC** (slide 22).
- Executable statements (ES) and storage size in bytes are alternative
  measures (slides 24 and 28).
- The counting rules must be stated explicitly (slide 16).

**Implementation:** `quality/loc.py` classifies every physical line with
Python's `tokenize` module.

- **Code lines:** a line with any code token is NCLOC.
- **Comment lines:** a line with only a comment or a docstring is CLOC.
  Docstrings are counted as comments because they are documentation, not
  executable code.
- **Blank lines:** a line with no tokens is blank.
- **Inline comments:** a line holding both code and a comment counts once as
  NCLOC. Inline comments are reported separately.
- **Other languages:** CSS and JavaScript use an equivalent rule for `/* */` and
  `//` comments.
- **Executable statements:** ES are counted from the AST, as one per simple
  statement and one per compound-statement header.
- **Bytes and characters** are reported as the storage-based alternative.
- **Scopes:** application code, test code and measurement code are measured
  and reported separately.

**Evidence:**

- `test_python_line_classification` checks every rule above on a small
  program whose lines were classified by hand: docstrings, comment lines,
  inline comments and blank lines.
- `test_css_and_js_comments` does the same for the front-end rules.
- During development, `padel_desk/pricing.py` was also counted manually
  (7 CLOC, 7 blank and 16 NCLOC), and the tool agreed.

## 5. Halstead's metrics

**Course definition (Ch. 4, slides 31–37):**

- The formulas are:
  - n = n₁ + n₂ and N = N₁ + N₂
  - V = N log₂ n
  - D = (n₁ / 2)(N₂ / n₂)
  - E = D × V
  - T = E / 18 seconds (Stroud number S = 18, slide 33)
- The counting rules on slides 35–37 are written for C:
  - Comments and declarations are ignored.
  - Variables and constants are operands.
  - Function calls, control keywords, brackets, commas and terminators are
    operators.
  - Unary and binary `+` and `-` are distinct operators.
  - In `a[i]`, `a` and `i` are operands and `[]` is an operator.
  - The member-access dot is an operator.

**Implementation:** `quality/halstead.py` applies the C rules to Python's
tokens and AST, keeping each rule's intent.

- The `def` line (function declaration and parameter names) and docstrings are
  ignored, like C declarations and comments.
- Python keywords (`if`, `for`, `while`, `return`, `and`, `not`, `in`, …) are
  operators.
- Brackets, commas, colons and the dot are operators. Bracket pairs `()`,
  `[]` and `{}` count once per pair.
- A function call counts the called name as the operator, e.g. `len()`. It
  does not count it as an operand.
- Unary minus is counted separately from binary minus.
- Identifiers, attribute names and literals are operands.

These adaptations are documented in the module docstring and on the quality
page. The program is Python, not C, so an adapted rule set is unavoidable;
counts made with different conventions are not directly comparable.

**Evidence:**

- `test_halstead_formulas_match_lecture_example` reproduces the lecture example
  on slide 38:
  - n₁ = 14, n₂ = 10, N₁ = 53, N₂ = 38
  - V = **417.23**, D = **26.6**, T ≈ **616 s**
- `test_hand_counted_function` asserts the exact operator and operand tables
  of a small function counted by hand. `test_unary_minus_and_fstring` checks
  the unary-minus rule.
- `find_conflicts` was also counted manually during development
  (n₁ = 17, N₁ = 31, n₂ = 14, N₂ = 21), and the tool agreed.
- `halstead.json` contains the complete operator and operand tables for each
  key function. These are the "detailed tables" on the quality page.

## 6. Flowgraphs and cyclomatic complexity

**Course definition (Ch. 5, slides 22–42):**

- A flowgraph has a start node and a stop node, and every node lies on a path
  from start to stop (slide 27).
- **M = e − n + 2**, or equivalently **M = P + 1**, where P is the number of
  predicate nodes (slide 39). The worked example on slide 40 has 8 edges and
  7 nodes, giving M = 3.
- An independent path adds at least one new edge (slide 38).
- A module with V(G) > 10 may be problematic (slide 42).

**Implementation:** `quality/cyclomatic.py` builds a real control-flow graph
for every function from the AST.

- **Node construction:** basic blocks are merged into nodes, with a single
  start node and a single stop node.
- **Predicates:** short-circuit `and`/`or` conditions in `if` and `while` tests
  are split into separate predicate nodes, as a compiler does. Every
  `try/except` handler is treated as a predicate.
- **Two independent counts:** V(G) is computed both as **E − N + 2P** (P = 1
  connected component per function) and from the predicate nodes, as
  P + 1, generalised to Σ(out-degree − 1) + 1 for multi-way nodes. A separate count
  of decision points made directly from the source cross-checks both; any
  disagreement is reported as a "hidden decision".
- **Basis paths:** a basis set of V(G) linearly independent paths is generated
  for each key function. Independence is checked with exact rational
  arithmetic over the edge-incidence vectors, which is the definition on slide
  38.
- **Outputs:** flowgraph images for the six key functions are drawn with
  matplotlib (`docs/analysis/flowgraphs/*.png`) and shown on the quality page,
  together with node and edge lists.

**Evidence:**

- The unit tests build flowgraphs for sequence, if, while (with break and continue), for,
  `and`/`or` and try/except cases, and assert that
  E − N + 2 equals the expected V(G) and the source-level decision count.
- For every application function, the graph count E − N + 2 agrees with
  the source-level decision count once hidden decisions are accounted for. In
  `cyclomatic.json`, `consistent` is true for every function and
  `graph_vs_count_mismatches` is empty.
- **P + 1 and multi-way predicates.** The slide's M = P + 1 assumes every
  predicate node has two outgoing edges.
  - In this code, a `try` block with two or more `except` handlers produces a
    node with three or more outgoing edges. Three web handlers do this:
    `cancel_booking`, `pay_booking` and `_dispatch` in `server.py`.
  - For these functions P + 1 under-counts V(G), and the generalised form
    Σ(out-degree − 1) + 1 is used instead. The two forms are identical when
    every predicate is two-way.
  - [`csv/cyclomatic_functions.csv`](csv/cyclomatic_functions.csv) lists E, N,
    P + 1 and Σ(out-degree − 1) + 1 for every function, so the difference is
    visible. A unit test (`MeasurementCsvTests`) asserts that
    E − N + 2 = Σ(out-degree − 1) + 1 for every function.
- **Threshold:** slide 42's threshold (V(G) ≤ 10) is enforced in CI by
  `quality/check_thresholds.py`. Five functions that exceeded it during
  development were refactored; see `quality/improvement_history.json`.

## Supporting measure: Maintainability Index

**Course definition (Ch. 6, slide 28):**

- MI = 171 − 5.2 ln(V) − 0.23 V(G) − 16.2 ln(LOC)
- The bands are 85–100 highly maintainable, 65–85 moderately maintainable and
  0–65 low maintainability.

**Implementation:** `quality/maintainability.py` uses the same formula on each
module, with Halstead V, V(G) and NCLOC as the inputs.

The un-normalised formula is not capped at 100, so small modules can score
above 100. Such values are read as "highly maintainable" and shown unchanged.
They are not rescaled.

## SourceMonitor

SourceMonitor is installed on the development machine. However, it supports
only C, C++, C#, VB.NET, Delphi, Java, Visual Basic 6 and HTML, according to
the vendor's documentation, and cannot parse Python. For this reason the
metrics above were computed with the reproducible scripts in `quality/`
instead.

## How to re-run

```sh
python -m pip install -r requirements-dev.txt
python -m quality.run_all          # full run, about 3 minutes, includes workload and mutation check
python -m quality.run_all --quick  # reuses the previous workload and mutation results
python -m unittest tests.test_quality_tools -v   # lecture-example checks only
```
