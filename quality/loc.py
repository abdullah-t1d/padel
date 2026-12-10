"""Lines of Code measurement (course Chapter 4; Fenton & Bieman Ch. 8).

Counting rules
--------------
* Physical line   : every line in the file (newline-terminated or final line).
* Blank line      : contains only whitespace.
* Comment line    : contains comment text and no code. In Python this is a
                    line holding only a ``#`` comment or part of a docstring
                    (docstrings are documentation, not executable code).
                    In CSS/JS: a line inside ``/* */`` or starting with ``//``.
* Code line       : contains at least one code token, even if it also holds a
                    trailing comment (such lines are reported separately as
                    "inline comments" and are NOT counted as CLOC).
* NCLOC           : number of code lines (Hewlett-Packard definition).
* CLOC            : number of comment lines.
* LOC             : NCLOC + CLOC (blank lines excluded, as in the lecture).
* Comment density : CLOC / LOC.
* ES              : executable statements = Python AST statement nodes,
                    counting several statements on one line separately and
                    excluding docstrings, imports and def/class headings.
"""

import ast
import io
import re
import tokenize

from . import common

SKIP_TOKENS = {tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT,
               tokenize.ENDMARKER, tokenize.COMMENT, tokenize.ENCODING}


def docstring_lines(tree):
    lines = set()
    nodes = [tree] + [n for n in ast.walk(tree)
                      if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    for node in nodes:
        body = getattr(node, "body", [])
        if (body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)):
            lines.update(range(body[0].lineno, body[0].end_lineno + 1))
    return lines


def executable_statements(tree):
    count = 0
    for node in ast.walk(tree):
        if not isinstance(node, ast.stmt):
            continue
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef,
                             ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) \
                and isinstance(node.value.value, str):
            continue  # docstring
        count += 1
    return count


def line_sets(text, tree=None):
    """Return (code_lines, comment_lines) as sets of line numbers."""
    tree = tree or ast.parse(text)
    docs = docstring_lines(tree)
    code, comments = set(), set()
    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
        if tok.type == tokenize.COMMENT:
            comments.add(tok.start[0])
        elif tok.type not in SKIP_TOKENS:
            span = set(range(tok.start[0], tok.end[0] + 1))
            if tok.type == tokenize.STRING and span <= docs:
                comments.update(span)
            else:
                code.update(span)
    return code, comments


def classify_python(text):
    tree = ast.parse(text)
    code, comments = line_sets(text, tree)
    lines = text.splitlines()
    result = {"physical": len(lines), "blank": 0, "cloc": 0, "ncloc": 0, "inline_comments": 0}
    for number, line in enumerate(lines, start=1):
        if number in code:
            result["ncloc"] += 1
            if number in comments:
                result["inline_comments"] += 1
        elif number in comments:
            result["cloc"] += 1
        elif not line.strip():
            result["blank"] += 1
        else:  # e.g. a continuation line of a multi-line string expression
            result["ncloc"] += 1
    functions = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    result["functions"] = len(functions)
    result["classes"] = sum(isinstance(n, ast.ClassDef) for n in ast.walk(tree))
    result["es"] = executable_statements(tree)
    return result


def classify_c_like(text, line_comments=True):
    """Classify CSS (``/* */``) and JavaScript (``/* */`` and ``//``) lines."""
    result = {"physical": 0, "blank": 0, "cloc": 0, "ncloc": 0, "inline_comments": 0,
              "functions": 0, "classes": 0, "es": None}
    in_block = False
    for line in text.splitlines():
        result["physical"] += 1
        code_part, had_comment = "", False
        rest = line
        while rest:
            if in_block:
                end = rest.find("*/")
                had_comment = True
                if end < 0:
                    rest = ""
                else:
                    in_block, rest = False, rest[end + 2:]
                continue
            start = rest.find("/*")
            single = rest.find("//") if line_comments else -1
            if single >= 0 and (start < 0 or single < start) and not _inside_string(rest, single):
                code_part += rest[:single]
                had_comment, rest = True, ""
            elif start >= 0:
                code_part += rest[:start]
                in_block, rest, had_comment = True, rest[start + 2:], True
            else:
                code_part, rest = code_part + rest, ""
        if code_part.strip():
            result["ncloc"] += 1
            result["inline_comments"] += int(had_comment)
        elif had_comment:
            result["cloc"] += 1
        else:
            result["blank"] += 1
    if line_comments:
        result["functions"] = len(re.findall(r"\bfunction\b", text))
    return result


def _inside_string(text, index):
    return text[:index].count('"') % 2 == 1 or text[:index].count("'") % 2 == 1


def measure_file(path):
    text = path.read_text(encoding="utf-8")
    suffix = path.suffix.lower()
    if suffix == ".py":
        result = classify_python(text)
        language = "Python"
    elif suffix == ".js":
        result, language = classify_c_like(text, True), "JavaScript"
    else:
        result, language = classify_c_like(text, False), "CSS"
    result["loc"] = result["ncloc"] + result["cloc"]
    result["comment_density"] = round(result["cloc"] / result["loc"], 4) if result["loc"] else 0
    result["bytes"] = path.stat().st_size
    result["characters"] = len(text)
    result.update({"file": common.rel(path), "language": language})
    return result


def total(rows):
    keys = ("physical", "blank", "cloc", "ncloc", "loc", "inline_comments", "functions",
            "bytes", "characters")
    summary = {key: sum(row[key] or 0 for row in rows) for key in keys}
    summary["es"] = sum(row["es"] or 0 for row in rows)
    summary["files"] = len(rows)
    summary["comment_density"] = round(summary["cloc"] / summary["loc"], 4) if summary["loc"] else 0
    return summary


def run():
    groups = {
        "application_python": common.files(common.APPLICATION_PYTHON),
        "application_frontend": common.files(common.APPLICATION_FRONTEND),
        "tests": common.files(common.TEST_CODE),
        "measurement_toolkit": common.files(common.MEASUREMENT_CODE),
    }
    result = {"rules": __doc__.split("Counting rules", 1)[1].strip(), "groups": {}}
    for name, paths in groups.items():
        rows = [measure_file(p) for p in paths]
        result["groups"][name] = {"files": rows, "total": total(rows)}
    app_rows = (result["groups"]["application_python"]["files"]
                + result["groups"]["application_frontend"]["files"])
    result["application_total"] = total(app_rows)
    common.write_json("loc.json", result)
    return result


if __name__ == "__main__":
    data = run()
    for group, values in data["groups"].items():
        print(group, values["total"])
    print("application", data["application_total"])
