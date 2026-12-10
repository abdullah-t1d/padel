"""Halstead's software science metrics (course Chapter 4).

Formulas (as taught in the course)
---------------------------------
n  = n1 + n2              vocabulary
N  = N1 + N2              program length
V  = N x log2(n)          volume (bits)
D  = (n1 / 2) x (N2 / n2) difficulty
E  = D x V                effort
T  = E / 18               programming time in seconds (Stroud number S = 18)

Counting rules (the lecture's C-language rules mapped to Python)
-----------------------------------------------------------------
1. Comments and docstrings are not counted.
2. Function and class declarations (the ``def ...:`` / ``class ...:`` header
   lines and decorators) are not counted.
3. Import statements are ignored, as the lecture ignores ``#`` directives.
4. Operands: variables, attribute names, constants (numbers, strings,
   True, False, None). An f-string is one string constant.
5. Operators: Python keywords used as statements or operators (if, elif,
   else, for, in, while, return, raise, try, except, with, as, not, and, or,
   is, lambda, pass, break, continue, ...), all symbols (= + - * / // % **
   == != < <= > >= += . , : etc.).
6. A function or method call is an operator, recorded as ``name()``.
7. Each pair of brackets is one operator: ``()``, ``[]`` or ``{}``.
   Only the opening bracket is counted.
8. Unary minus/plus is distinguished from binary minus/plus (``-u``, ``+u``).
9. Subscripts ``a[i]``: ``a`` and ``i`` are operands, ``[]`` is the operator.
   Attribute access ``a.b``: ``a`` and ``b`` are operands, ``.`` is the operator.
10. Names are local to the unit measured: the same name in two functions
    is counted as a distinct operand in each (lecture rule for locals).
"""

import ast
import io
import keyword
import math
import tokenize
from collections import Counter

from . import common

CONSTANT_KEYWORDS = {"True", "False", "None"}
OPENING = {"(": "()", "[": "[]", "{": "{}"}
CLOSING = {")", "]", "}"}
IGNORED = {tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT,
           tokenize.ENDMARKER, tokenize.COMMENT, tokenize.ENCODING}
FSTRING_START = getattr(tokenize, "FSTRING_START", None)
FSTRING_END = getattr(tokenize, "FSTRING_END", None)


def significant_tokens(text):
    """Yield (type, string, row) with each f-string collapsed into one STRING."""
    lines = text.splitlines(keepends=True)
    depth, start = 0, None
    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
        if FSTRING_START is not None and tok.type == FSTRING_START:
            if depth == 0:
                start = tok.start
            depth += 1
            continue
        if depth:
            if tok.type == FSTRING_END:
                depth -= 1
                if depth == 0:
                    yield tokenize.STRING, _slice(lines, start, tok.end), start[0]
            continue
        if tok.type not in IGNORED:
            yield tok.type, tok.string, tok.start[0]


def _slice(lines, start, end):
    if start[0] == end[0]:
        return lines[start[0] - 1][start[1]:end[1]]
    parts = [lines[start[0] - 1][start[1]:]] + lines[start[0]:end[0] - 1] + \
            [lines[end[0] - 1][:end[1]]]
    return "".join(parts)


def excluded_lines(tree):
    """Lines removed by rules 1-3: docstrings, imports, def/class headers."""
    lines = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            lines.update(range(node.lineno, node.end_lineno + 1))
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)):
            body = node.body
            if isinstance(node, ast.Module) is False:
                first = min([node.lineno] + [d.lineno for d in node.decorator_list])
                lines.update(range(first, body[0].lineno))
            if (body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
                    and isinstance(body[0].value.value, str)):
                lines.update(range(body[0].lineno, body[0].end_lineno + 1))
    return lines


def count_tokens(tokens):
    """Apply rules 4-9 to a token list and return (operators, operands)."""
    operators, operands = Counter(), Counter()
    previous = None
    for index, (kind, text, _row) in enumerate(tokens):
        following = tokens[index + 1][1] if index + 1 < len(tokens) else None
        if kind == tokenize.NAME:
            if text in CONSTANT_KEYWORDS:
                operands[text] += 1
            elif keyword.iskeyword(text):
                operators[text] += 1
            elif following == "(":
                operators[f"{text}()"] += 1
            else:
                operands[text] += 1
        elif kind in (tokenize.NUMBER, tokenize.STRING):
            operands[text] += 1
        elif kind == tokenize.OP:
            if text in OPENING:
                operators[OPENING[text]] += 1
            elif text in CLOSING:
                pass
            elif text in ("-", "+") and _is_unary(previous):
                operators[f"{text}u"] += 1
            else:
                operators[text] += 1
        previous = (kind, text)
    return operators, operands


def _is_unary(previous):
    if previous is None:
        return True
    kind, text = previous
    if kind == tokenize.OP:
        return text not in CLOSING
    return kind == tokenize.NAME and keyword.iskeyword(text) and text not in CONSTANT_KEYWORDS


def metrics(operators, operands):
    n1, n2 = len(operators), len(operands)
    big_n1, big_n2 = sum(operators.values()), sum(operands.values())
    n, length = n1 + n2, big_n1 + big_n2
    volume = length * math.log2(n) if n > 1 else 0.0
    difficulty = (n1 / 2) * (big_n2 / n2) if n2 else 0.0
    effort = difficulty * volume
    return {"n1": n1, "n2": n2, "N1": big_n1, "N2": big_n2, "n": n, "N": length,
            "V": round(volume, 2), "D": round(difficulty, 2), "E": round(effort, 2),
            "T_seconds": round(effort / 18, 1)}


def analyse_file(path):
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    skip = excluded_lines(tree)
    tokens = [t for t in significant_tokens(text) if t[2] not in skip]
    functions = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        rows = set(range(node.lineno, node.end_lineno + 1))
        nested = {r for child in ast.walk(node) if child is not node
                  and isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
                  for r in range(child.lineno, child.end_lineno + 1)}
        unit = [t for t in tokens if t[2] in rows and t[2] not in nested]
        operators, operands = count_tokens(unit)
        functions.append({"file": common.rel(path), "function": node.name, "line": node.lineno,
                          **metrics(operators, operands),
                          "operators": dict(operators.most_common()),
                          "operands": dict(operands.most_common())})
    operators, operands = count_tokens(tokens)
    module = {"file": common.rel(path), **metrics(operators, operands)}
    return module, functions


def run():
    modules, functions = [], []
    for path in common.files(common.APPLICATION_PYTHON):
        module, funcs = analyse_file(path)
        modules.append(module)
        functions.extend(funcs)
    totals = {key: sum(m[key] for m in modules) for key in ("N1", "N2", "V", "E")}
    totals["V"] = round(totals["V"], 2)
    totals["E"] = round(totals["E"], 2)
    totals["T_hours"] = round(totals["E"] / 18 / 3600, 2)
    key = []
    for file, name, title in common.KEY_FUNCTIONS:
        match = next(f for f in functions if f["file"] == file and f["function"] == name)
        key.append({**match, "title": title})
    result = {"rules": __doc__, "modules": modules,
              "functions": [{k: v for k, v in f.items() if k not in ("operators", "operands")}
                            for f in functions],
              "key_functions": key, "module_sum": totals}
    common.write_json("halstead.json", result)
    return result


if __name__ == "__main__":
    data = run()
    for f in data["key_functions"]:
        print(f["function"], {k: f[k] for k in ("n1", "n2", "N1", "N2", "V", "D", "E", "T_seconds")})
    print(data["module_sum"])
