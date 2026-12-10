"""Draw control-flow graphs as PNG images with matplotlib.

Node shapes follow the lecture: start and stop nodes are double circles,
predicate (decision) nodes are shaded, procedure nodes are plain circles.
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be chosen first)
from matplotlib.patches import Circle, FancyArrowPatch  # noqa: E402

from . import common  # noqa: E402

GREEN = "#1f7a4d"
INK = "#18211c"
MUTED = "#6b746f"


def layers(nodes, edges):
    """Longest-path layering after removing DFS back edges."""
    outgoing = {n: [t for s, t, _ in edges if s == n] for n in nodes}
    back, state = set(), {}

    def dfs(node):
        state[node] = "open"
        for target in outgoing[node]:
            if state.get(target) == "open":
                back.add((node, target))
            elif target not in state:
                dfs(target)
        state[node] = "done"

    dfs(1)
    depth = {1: 0}
    order = sorted(nodes)
    for _ in range(len(nodes)):
        for source, target, _label in edges:
            if (source, target) in back or source not in depth:
                continue
            depth[target] = max(depth.get(target, 0), depth[source] + 1)
    for node in order:
        depth.setdefault(node, 0)
    stop = max(nodes)
    depth[stop] = max(depth.values()) if depth[stop] < max(depth.values()) else depth[stop]
    return depth, back


def draw(item):
    nodes = {int(k): v for k, v in item["graph"]["nodes"].items()}
    edges = [tuple(e) for e in item["graph"]["edges"]]
    depth, back = layers(nodes, edges)
    rows = {}
    for node in sorted(nodes):
        rows.setdefault(depth[node], []).append(node)
    width = max(len(r) for r in rows.values())
    pos = {}
    for level, members in rows.items():
        for i, node in enumerate(members):
            pos[node] = ((i - (len(members) - 1) / 2) * 1.6, -level * 1.25)

    height = max(4.5, 1.25 * (len(rows) + 1))
    fig = plt.figure(figsize=(11, height), dpi=150)
    ax = fig.add_axes([0.02, 0.06, 0.50, 0.86])
    ax.set_aspect("equal")
    ax.axis("off")
    radius = 0.32
    for source, target, label in edges:
        (x1, y1), (x2, y2) = pos[source], pos[target]
        is_back = (source, target) in back
        style = "arc3,rad=-0.55" if is_back else ("arc3,rad=0.25" if x1 == x2 and abs(y1 - y2) > 1.3 else "arc3,rad=0")
        arrow = FancyArrowPatch((x1, y1), (x2, y2), connectionstyle=style, arrowstyle="-|>",
                                mutation_scale=11, lw=1.1, color=MUTED if is_back else INK,
                                shrinkA=radius * 72 * 0.62, shrinkB=radius * 72 * 0.62,
                                linestyle="--" if is_back else "-")
        ax.add_patch(arrow)
        if label:
            tag = {"exception": "exc"}.get(label, label)
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            ax.text(mx + 0.12, my + 0.05, tag, fontsize=7, color=GREEN, fontweight="bold")
    for node, info in nodes.items():
        x, y = pos[node]
        fill = "#e6f2eb" if info["kind"] == "decision" else "white"
        ax.add_patch(Circle((x, y), radius, facecolor=fill, edgecolor=INK, lw=1.2))
        if info["kind"] in ("start", "stop"):
            ax.add_patch(Circle((x, y), radius + 0.07, facecolor="none", edgecolor=INK, lw=1.0))
        ax.text(x, y, str(node), ha="center", va="center", fontsize=9, fontweight="bold", color=INK)
    xs = [p[0] for p in pos.values()]
    ys = [p[1] for p in pos.values()]
    ax.set_xlim(min(xs) - 1.4, max(xs) + 1.4)
    ax.set_ylim(min(ys) - 0.8, max(ys) + 0.8)

    fig.text(0.02, 0.965, f"{item['title']}: {item['function']}()  [{item['file']}]",
             fontsize=11, fontweight="bold", color=INK)
    fig.text(0.02, 0.025,
             f"N = {item['nodes']}   E = {item['edges']}   P = 1   "
             f"V(G) = E - N + 2P = {item['edges']} - {item['nodes']} + 2 = {item['vg']}   "
             f"(predicate nodes: {item['predicate_nodes']})",
             fontsize=9, color=INK)
    legend = ["Node  Source lines   Content"]
    for node, info in sorted(nodes.items()):
        lines = info["lines"]
        span = f"{lines[0]}" if len(lines) == 1 else f"{lines[0]}-{lines[-1]}"
        kind = {"decision": "?", "start": "S", "stop": "E"}.get(info["kind"], " ")
        legend.append(f"{node:>3} {kind}  L{span:<10} {info['label'][:44]}")
    fig.text(0.54, 0.92, "\n".join(legend), fontsize=7.2, family="monospace", va="top", color=INK)
    fig.text(0.54, 0.07, "Double circle = start/stop node; shaded = predicate node (?).\n"
             "Dashed edges are loop back edges; 'exc' = exception path.",
             fontsize=7.5, color=MUTED)
    common.FLOWGRAPHS.mkdir(parents=True, exist_ok=True)
    target = common.FLOWGRAPHS / f"{item['function']}.png"
    fig.savefig(target, facecolor="white")
    plt.close(fig)
    return common.rel(target)
