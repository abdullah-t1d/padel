"""Control-flow graphs and McCabe's cyclomatic complexity (course Chapter 5).

Two independent methods are used and cross-checked:

1. Flowgraph method. A control-flow graph is generated from the abstract
   syntax tree of the final source code. Sequential statements are merged
   into basic blocks; a start node and a stop node are added. Then
       V(G) = E - N + 2P        (P = 1 connected component per function)
   and, equivalently, V(G) = (number of binary decisions) + 1.

2. Decision counting. Every decision point in the source is counted:
   if / elif, for, while, each ``except`` clause, each extra condition in an
   ``and`` / ``or`` expression, conditional expressions and comprehension
   ``for`` / ``if`` clauses.  CC = decisions + 1.

Modelling rules for the flowgraph
---------------------------------
* ``a and b`` / ``a or b`` in an ``if`` or ``while`` condition is split into
  one predicate node per condition, because Python evaluates them with
  short-circuiting (a separate branch in the machine code).
* ``try`` is a predicate node: one edge enters the protected block and one
  edge per ``except`` clause models the exception path.
* ``return`` and ``raise`` connect directly to the stop node.
* ``for`` and ``while`` headers are predicate nodes with a back edge.
* Branches hidden inside expressions (conditional expressions,
  comprehensions, ``x or y`` used as a value) are not drawn; they are
  reported as "hidden decisions" so that both methods can be reconciled.
"""

import ast
from fractions import Fraction

from . import common

MAX_PATHS = 20000


class Graph:
    def __init__(self):
        self.nodes = {}
        self.edges = []

    def add(self, kind, lines, label):
        node_id = len(self.nodes) + 1000
        self.nodes[node_id] = {"kind": kind, "lines": list(lines), "label": label}
        return node_id

    def edge(self, source, target, label=""):
        self.edges.append((source, target, label))

    def succ(self, node):
        return [e for e in self.edges if e[0] == node]

    def pred(self, node):
        return [e for e in self.edges if e[1] == node]


def _first_line(node):
    text = ast.unparse(node).splitlines()[0]
    return text if len(text) <= 48 else text[:45] + "..."


class Builder:
    def __init__(self, func):
        self.g = Graph()
        self.start = self.g.add("start", [func.lineno], f"def {func.name}(...)")
        self.stop = self.g.add("stop", [func.end_lineno], "exit")
        self.loops = []
        body = func.body
        if (body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)):
            body = body[1:]
        for source, label in self.block(body, [(self.start, "")]):
            self.g.edge(source, self.stop, label)

    def link(self, preds, node):
        for source, label in preds:
            self.g.edge(source, node, label)

    def simple(self, stmt, preds, label=None):
        lines = range(stmt.lineno, (stmt.end_lineno or stmt.lineno) + 1)
        node = self.g.add("stmt", lines, label or _first_line(stmt))
        self.link(preds, node)
        return node

    def block(self, statements, preds):
        for stmt in statements:
            if not preds:
                break  # the remaining statements are unreachable
            preds = self.statement(stmt, preds)
        return preds

    def statement(self, s, preds):
        if isinstance(s, ast.If):
            true_preds, false_preds = self.condition(s.test, preds)
            body = self.block(s.body, true_preds)
            other = self.block(s.orelse, false_preds) if s.orelse else false_preds
            return body + other
        if isinstance(s, (ast.For, ast.AsyncFor)):
            return self.for_loop(s, preds)
        if isinstance(s, ast.While):
            return self.while_loop(s, preds)
        if isinstance(s, ast.Try):
            return self.try_block(s, preds)
        if isinstance(s, (ast.With, ast.AsyncWith)):
            header = self.g.add("stmt", [s.lineno], "with " + ", ".join(
                ast.unparse(item.context_expr) for item in s.items))
            self.link(preds, header)
            return self.block(s.body, [(header, "")])
        if isinstance(s, (ast.Return, ast.Raise)):
            self.g.edge(self.simple(s, preds), self.stop)
            return []
        if isinstance(s, ast.Break):
            self.loops[-1][1].append((self.simple(s, preds), ""))
            return []
        if isinstance(s, ast.Continue):
            self.g.edge(self.simple(s, preds), self.loops[-1][0])
            return []
        return [(self.simple(s, preds), "")]

    def condition(self, test, preds):
        """Return (true_exits, false_exits); splits short-circuit operators."""
        if isinstance(test, ast.BoolOp):
            true_exits, false_exits = self.condition(test.values[0], preds)
            for value in test.values[1:]:
                if isinstance(test.op, ast.And):
                    true_exits, more_false = self.condition(value, true_exits)
                    false_exits = false_exits + more_false
                else:
                    more_true, false_exits = self.condition(value, false_exits)
                    true_exits = true_exits + more_true
            return true_exits, false_exits
        if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not) \
                and isinstance(test.operand, ast.BoolOp):
            true_exits, false_exits = self.condition(test.operand, preds)
            return false_exits, true_exits
        node = self.g.add("decision", [test.lineno], _first_line(test))
        self.link(preds, node)
        return [(node, "T")], [(node, "F")]

    def for_loop(self, s, preds):
        header = self.g.add("decision", [s.lineno],
                            f"for {ast.unparse(s.target)} in {_first_line(s.iter)}")
        self.link(preds, header)
        self.loops.append((header, []))
        for source, label in self.block(s.body, [(header, "T")]):
            self.g.edge(source, header, label)
        _, breaks = self.loops.pop()
        exits = [(header, "F")]
        if s.orelse:
            exits = self.block(s.orelse, exits)
        return exits + breaks

    def while_loop(self, s, preds):
        first_id = len(self.g.nodes) + 1000
        true_exits, false_exits = self.condition(s.test, preds)
        self.loops.append((first_id, []))
        for source, label in self.block(s.body, true_exits):
            self.g.edge(source, first_id, label)
        _, breaks = self.loops.pop()
        return false_exits + breaks

    def try_block(self, s, preds):
        node = self.g.add("decision", [s.lineno], "try")
        self.link(preds, node)
        exits = self.block(s.body, [(node, "")])
        if s.orelse:
            exits = self.block(s.orelse, exits)
        for handler in s.handlers:
            name = ast.unparse(handler.type) if handler.type else ""
            catch = self.g.add("stmt", [handler.lineno], f"except {name}".strip())
            self.g.edge(node, catch, "exception")
            exits = exits + self.block(handler.body, [(catch, "")])
        if s.finalbody:
            exits = self.block(s.finalbody, exits)
        return exits


def merge_basic_blocks(g):
    """Merge straight-line sequences (one successor -> one predecessor)."""
    changed = True
    while changed:
        changed = False
        for node, info in list(g.nodes.items()):
            if info["kind"] in ("start", "stop"):
                continue
            out = g.succ(node)
            if len(out) != 1:
                continue
            target = out[0][1]
            if target == node or g.nodes[target]["kind"] in ("start", "stop"):
                continue
            if len(g.pred(target)) != 1:
                continue
            merged = g.nodes.pop(target)
            info["lines"] += merged["lines"]
            info["kind"] = merged["kind"] if merged["kind"] == "decision" else info["kind"]
            info["label"] = merged["label"] if merged["kind"] == "decision" else info["label"]
            g.edges = [e for e in g.edges if e != out[0]]
            g.edges = [(node if s == target else s, t, l) for s, t, l in g.edges]
            changed = True
            break
    return g


def renumber(g, start, stop):
    order = sorted((n for n in g.nodes if n not in (start, stop)),
                   key=lambda n: (min(g.nodes[n]["lines"]), n))
    mapping = {start: 1}
    for index, node in enumerate(order, start=2):
        mapping[node] = index
    mapping[stop] = len(order) + 2
    nodes = {mapping[n]: {**info, "lines": sorted(set(info["lines"]))} for n, info in g.nodes.items()}
    edges = sorted((mapping[s], mapping[t], l) for s, t, l in g.edges)
    return nodes, edges


def basis_paths(nodes, edges, start, stop, needed):
    """Choose ``needed`` linearly independent start-to-stop paths.

    Paths using every edge at most once are enumerated (shortest first) and
    added while they increase the rank of the edge-incidence matrix. Each
    chosen path therefore contains at least one new edge combination,
    matching the lecture's definition of an independent path.
    """
    index = {edge: i for i, edge in enumerate(edges)}
    outgoing = {}
    for edge in edges:
        outgoing.setdefault(edge[0], []).append(edge)
    found = []

    def walk(node, used, trail):
        if len(found) >= MAX_PATHS:
            return
        if node == stop:
            found.append(list(trail))
            return
        for edge in outgoing.get(node, []):
            if edge not in used:
                used.add(edge)
                trail.append(edge)
                walk(edge[1], used, trail)
                trail.pop()
                used.discard(edge)

    walk(start, set(), [])
    found.sort(key=len)
    basis_rows, chosen = [], []
    for path in found:
        vector = [Fraction(0)] * len(edges)
        for edge in path:
            vector[index[edge]] += 1
        if _increases_rank(basis_rows, vector):
            chosen.append([start] + [edge[1] for edge in path])
        if len(chosen) == needed:
            break
    return chosen, len(found)


def _increases_rank(rows, vector):
    vector = list(vector)
    for pivot, row in rows:
        if vector[pivot] != 0:
            factor = vector[pivot] / row[pivot]
            vector = [a - factor * b for a, b in zip(vector, row)]
    for position, value in enumerate(vector):
        if value != 0:
            rows.append((position, vector))
            return True
    return False


def count_decisions(func):
    """Decision points by direct inspection of the AST (method 2)."""
    nested = {id(n) for child in ast.walk(func) if child is not func
              and isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
              for n in ast.walk(child)}
    tests = {id(n) for node in ast.walk(func) if isinstance(node, (ast.If, ast.While))
             for n in ast.walk(node.test)}
    counts = {"if": 0, "loop": 0, "except": 0, "boolean": 0, "hidden": 0}
    for node in ast.walk(func):
        if id(node) in nested:
            continue
        if isinstance(node, ast.If):
            counts["if"] += 1
        elif isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
            counts["loop"] += 1
        elif isinstance(node, ast.ExceptHandler):
            counts["except"] += 1
        elif isinstance(node, ast.BoolOp):
            extra = len(node.values) - 1
            counts["boolean" if id(node) in tests else "hidden"] += extra
        elif isinstance(node, ast.IfExp):
            counts["hidden"] += 1
        elif isinstance(node, ast.comprehension):
            counts["hidden"] += 1 + len(node.ifs)
    counts["total"] = sum(counts.values())
    return counts


def analyse_function(func, path):
    builder = Builder(func)
    graph = merge_basic_blocks(builder.g)
    nodes, edges = renumber(graph, builder.start, builder.stop)
    n_nodes, n_edges = len(nodes), len(edges)
    out_degree = {n: sum(1 for e in edges if e[0] == n) for n in nodes}
    predicates = [n for n, d in out_degree.items() if d >= 2]
    vg = n_edges - n_nodes + 2
    decisions = count_decisions(func)
    return {
        "file": common.rel(path), "function": func.name, "line": func.lineno,
        "end_line": func.end_lineno,
        "nodes": n_nodes, "edges": n_edges, "components": 1,
        "predicate_nodes": len(predicates),
        "binary_decisions": sum(out_degree[n] - 1 for n in predicates),
        "vg": vg, "decisions": decisions, "cc": decisions["total"] + 1,
        "consistent": vg == decisions["total"] - decisions["hidden"] + 1,
        "graph": {"nodes": nodes, "edges": edges},
    }


def risk(cc):
    if cc <= 5:
        return "low"
    if cc <= 10:
        return "moderate"
    if cc <= 20:
        return "high"
    return "very high"


def run(draw=True):
    results = []
    for path in common.files(common.APPLICATION_PYTHON):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for func in ast.walk(tree):
            if isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
                results.append(analyse_function(func, path))
    key = []
    for file, name, title in common.KEY_FUNCTIONS:
        item = next(r for r in results if r["file"] == file and r["function"] == name)
        nodes = item["graph"]["nodes"]
        paths, enumerated = basis_paths(nodes, item["graph"]["edges"], 1, len(nodes), item["vg"])
        entry = {**item, "title": title, "paths": paths, "paths_enumerated": enumerated,
                 "mermaid": mermaid(item)}
        if draw:
            from . import flowgraph_draw
            entry["image"] = flowgraph_draw.draw(entry)
        key.append(entry)
    ccs = [r["cc"] for r in results]
    summary = {
        "functions": len(results),
        "total_cc": sum(ccs),
        "mean_cc": round(sum(ccs) / len(ccs), 2),
        "max_cc": max(ccs),
        "max_cc_function": max(results, key=lambda r: r["cc"])["function"],
        "over_10": sum(1 for c in ccs if c > 10),
        "share_at_most_10": round(sum(1 for c in ccs if c <= 10) / len(ccs), 4),
        "risk_bands": {band: sum(1 for c in ccs if risk(c) == band)
                       for band in ("low", "moderate", "high", "very high")},
        "graph_vs_count_mismatches": [r["function"] for r in results if not r["consistent"]],
    }
    table = [{k: v for k, v in r.items() if k != "graph"} | {"risk": risk(r["cc"])}
             for r in results]
    output = {"method": __doc__, "summary": summary, "functions": table, "key_functions": key}
    common.write_json("cyclomatic.json", output)
    return output


def mermaid(item):
    lines = ["flowchart TD"]
    for number, info in item["graph"]["nodes"].items():
        shape = ("((", "))") if info["kind"] in ("start", "stop") else \
                ("{", "}") if info["kind"] == "decision" else ("[", "]")
        span = f"L{info['lines'][0]}" + (f"-{info['lines'][-1]}" if len(info["lines"]) > 1 else "")
        lines.append(f'    N{number}{shape[0]}"{number}: {span}"{shape[1]}')
    for source, target, label in item["graph"]["edges"]:
        arrow = f"-->|{label}|" if label else "-->"
        lines.append(f"    N{source} {arrow} N{target}")
    return "\n".join(lines)


if __name__ == "__main__":
    data = run()
    print(data["summary"])
    for item in data["key_functions"]:
        print(item["function"], "N", item["nodes"], "E", item["edges"], "V(G)", item["vg"],
              "CC", item["cc"], "paths", len(item["paths"]))
