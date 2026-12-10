"""Server-rendered SVG charts (no JavaScript libraries).

Each chart has per-bar hover tooltips (SVG <title>), a recessive grid, a
single y-axis and an accessible data table beneath it.
"""

from html import escape

PRIMARY = "#1f7a4d"
SECONDARY = "#c2410c"
GRID = "#e5e7eb"
INK_MUTED = "#6b7280"


def _nice_max(value):
    """Round the axis maximum up to 1, 2 or 5 times a power of ten."""
    if value <= 0:
        return 1
    magnitude = 10 ** (len(str(int(value))) - 1)
    for step in (1, 2, 5, 10):
        if value <= step * magnitude:
            return step * magnitude
    return 10 * magnitude


def _divisions(axis_max):
    """Pick a grid-line count that gives whole-number tick values."""
    for count in (5, 4, 2):
        if axis_max % count == 0:
            return count
    return 1


def _data_table(caption, headers, rows):
    head = "".join(f"<th scope='col'>{escape(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{escape(str(c))}</td>" for c in row) + "</tr>"
                   for row in rows)
    return (f"<details class='chart-table'><summary>View data table</summary>"
            f"<div class='table-wrap'><table><caption>{escape(caption)}</caption>"
            f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div></details>")


def _grid(axis_max, left, width, top, plot_h, value_format):
    parts = []
    divisions = _divisions(axis_max)
    for i in range(divisions + 1):
        value = axis_max * i / divisions
        y = top + plot_h - plot_h * i / divisions
        parts.append(f"<line x1='{left}' x2='{width - 8}' y1='{y:.1f}' y2='{y:.1f}' "
                     f"stroke='{GRID}' stroke-width='1'/>")
        parts.append(f"<text x='{left - 6}' y='{y + 4:.1f}' text-anchor='end' "
                     f"class='axis'>{escape(value_format(round(value)))}</text>")
    return parts


def _bar(x, top, plot_h, bar_w, value, axis_max, colour, tooltip):
    """One bar with a full-height transparent hit area for the hover tooltip."""
    bar_h = plot_h * value / axis_max
    y = top + plot_h - bar_h
    radius = min(4, bar_w / 2, bar_h)
    return (f"<g class='bar'><rect x='{x + 1:.1f}' y='{top:.1f}' width='{bar_w - 2:.1f}' "
            f"height='{plot_h:.1f}' fill='transparent'/>"
            f"<rect x='{x + 1:.1f}' y='{y:.1f}' width='{bar_w - 2:.1f}' "
            f"height='{bar_h:.1f}' rx='{radius:.1f}' fill='{colour}'/>"
            f"<title>{escape(tooltip)}</title></g>")


def _legend(series):
    if len(series) < 2:
        return ""
    return "<ul class='legend'>" + "".join(
        f"<li><span class='swatch' style='background:{c}'></span>{escape(n)}</li>"
        for n, _, c in series) + "</ul>"


def bar_chart(title, labels, series, value_format=str, height=220, tick_every=1):
    """Vertical bar chart; ``series`` is a list of (name, values, colour).

    One series is drawn as simple bars; two series are drawn side by side
    with a legend.
    """
    if not labels:
        return "<p class='empty'>No data for the selected period.</p>"
    width, left, bottom, top = 720, 52, 28, 12
    plot_w, plot_h = width - left - 8, height - top - bottom
    axis_max = _nice_max(max(max(values) for _, values, _ in series))
    group_w = plot_w / len(labels)
    bar_w = max(2.0, min(28.0, (group_w - 4) / len(series)))
    parts = [f"<svg class='chart' viewBox='0 0 {width} {height}' role='img' "
             f"aria-label='{escape(title)}'>"]
    parts += _grid(axis_max, left, width, top, plot_h, value_format)
    for index, label in enumerate(labels):
        x0 = left + index * group_w + (group_w - bar_w * len(series)) / 2
        for s_index, (name, values, colour) in enumerate(series):
            parts.append(_bar(x0 + s_index * bar_w, top, plot_h, bar_w, values[index], axis_max,
                              colour, f"{label} - {name}: {value_format(values[index])}"))
        if index % tick_every == 0:
            parts.append(f"<text x='{left + index * group_w + group_w / 2:.1f}' "
                         f"y='{height - 8}' text-anchor='middle' class='axis'>"
                         f"{escape(label)}</text>")
    parts.append("</svg>")
    rows = [[label] + [value_format(values[i]) for _, values, _ in series]
            for i, label in enumerate(labels)]
    table = _data_table(title, ["Label"] + [n for n, _, _ in series], rows)
    return _legend(series) + "".join(parts) + table


def hbar_list(items, value_key, label_key, max_value=None, suffix=""):
    """Horizontal bar list (used for court utilisation and popularity)."""
    if not items:
        return "<p class='empty'>No data for the selected period.</p>"
    top = max_value or max(item[value_key] for item in items) or 1
    rows = []
    for item in items:
        value = item[value_key]
        pct = 0 if top == 0 else min(100, 100 * value / top)
        rows.append(
            f"<li><span class='hbar-label'>{escape(str(item[label_key]))}</span>"
            f"<span class='hbar-track'><span class='hbar-fill' style='width:{pct:.1f}%'>"
            f"</span></span><span class='hbar-value'>{escape(str(value))}{suffix}</span></li>")
    return "<ul class='hbar'>" + "".join(rows) + "</ul>"
