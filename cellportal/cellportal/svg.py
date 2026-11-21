"""Server-side SVG charts, drawn from the release tables (no JavaScript needed to read them).

Every chart carries <title> tooltips on hit areas of at least 24 px and has a table twin on its page. Marks follow the
portal's chart rules (palette.py): hairline grid and axes, one-hue magnitude, dots with a 2 px surface ring, the
legend always present for two or more series, and text in ink colours, never in a series colour.
"""
import itertools
import math
from html import escape

from . import palette as P

FONT = 'font-family="system-ui, -apple-system, Segoe UI, sans-serif"'
CHAR_W = 6.6  # average width of a 12 px system-ui character, for laying out labels
_ids = itertools.count(1)


def _w(text, size=12):
    return len(str(text)) * CHAR_W * size / 12


def _svg(width, height, body, label):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" class="chart" width="{width:.0f}" height="{height:.0f}" '
            f'viewBox="0 0 {width:.0f} {height:.0f}" role="img" aria-label="{escape(label)}" {FONT} font-size="12">'
            f'<rect width="100%" height="100%" fill="{P.SURFACE}"/>{body}</svg>')


def _fmt(x, digits=2):
    return "–" if x is None else f"{x:.{digits}f}"


def nice_max(v):
    """A clean axis maximum at or above v."""
    if not v or v <= 0:
        return 1.0
    e = 10 ** math.floor(math.log10(v))
    for m in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if m * e >= v:
            return m * e
    return 10 * e


def colour_bar(x, y, width, vmax, title):
    """A horizontal sequential scale, 0 to vmax."""
    stops = "".join(f'<stop offset="{i / (len(P.RAMP) - 1):.3f}" stop-color="{c}"/>' for i, c in enumerate(P.RAMP))
    gid = f"ramp{next(_ids)}"
    return (f'<defs><linearGradient id="{gid}">{stops}</linearGradient></defs>'
            f'<text x="{x}" y="{y}" fill="{P.INK_2}">{escape(title)}</text>'
            f'<rect x="{x}" y="{y + 6}" width="{width}" height="8" rx="2" fill="url(#{gid})"/>'
            f'<text x="{x}" y="{y + 28}" fill="{P.MUTED}" font-size="11">0</text>'
            f'<text x="{x + width}" y="{y + 28}" fill="{P.MUTED}" font-size="11" text-anchor="end">{vmax:g}</text>')


DOT = 24  # a dot plot's row height and column width; its largest dot is 4 px smaller


def dot_legend(vmax, value_name="mean log-normalised expression", width=440):
    """A dot plot's legend on its own (for a page of small multiples that share one scale): the dots' sizes (share
    of cells expressing) and the colour scale (0 to vmax)."""
    return _svg(width, 46, _dot_legend(0, 12, width, vmax, value_name)[0], "Legend: dot size and colour")


def _dot_legend(x, y, width, vmax, value_name):
    """(svg, height): the size legend from x, the colour bar beside it, or under it when the width is short."""
    rmax = DOT / 2 - 2
    body = [f'<text x="{x}" y="{y}" fill="{P.INK_2}">share of cells expressing</text>']
    cx = x + 4
    for f in (0.1, 0.25, 0.5, 1.0):
        rad = max(1.5, math.sqrt(f) * rmax)
        body.append(f'<circle cx="{cx + rad:.1f}" cy="{y + 18}" r="{rad:.1f}" fill="{P.MUTED}"/>'
                    f'<text x="{cx + 2 * rad + 4:.1f}" y="{y + 22}" fill="{P.MUTED}" font-size="11">{f:.0%}</text>')
        cx += 2 * rad + 4 + _w(f"{f:.0%}", 11) + 12
    lx = max(x + 220, x + width - 210)
    if lx + 200 > x + width:  # no room beside: under the sizes
        y += 44
        lx = x
    body.append(colour_bar(lx, y, 200, vmax, value_name))
    return "".join(body), y + 34


def dotplot(groups, columns, cell, title, value_name="mean log-normalised expression", vmax=None, legend=True):
    """Rows of labels (in groups: datasets or conditions) x columns (genes). cell(g, r, c) -> (mean, frac) or None.

    groups: [{"name": str, "rows": [{"label": str, "n": int}]}]; columns: [str]. Size = share of cells expressing
    (area), colour = mean expression on the one-hue ramp, shared across the whole plot. Small multiples that share a
    scale pass their common `vmax` and draw the legend once (`legend=False` here, dot_legend on the page)."""
    size = DOT
    rmax = size / 2 - 2
    if vmax is None:
        vmax = 0.0
        for gi, g in enumerate(groups):
            for ri in range(len(g["rows"])):
                for ci in range(len(columns)):
                    v = cell(gi, ri, ci)
                    if v and v[0]:
                        vmax = max(vmax, v[0])
        vmax = nice_max(vmax)
    label_w = min(320, max([_w(r["label"]) for g in groups for r in g["rows"]] + [64]) + 16)
    col_w = [max(size + 8, _w(c, 13.5) + 18) for c in columns]  # headers are bold
    n_w = 70
    top = 28
    width = max(label_w + sum(col_w) + n_w + 8, max([_w(g["name"]) + 8 for g in groups] + [0]))
    y = top
    body = [f'<text x="{label_w + sum(col_w) + 8}" y="{top - 10}" fill="{P.MUTED}" font-size="11">cells</text>']
    x0 = label_w
    for ci, c in enumerate(columns):
        cx = x0 + sum(col_w[:ci]) + col_w[ci] / 2
        body.append(f'<text x="{cx:.1f}" y="{top - 10}" fill="{P.INK}" text-anchor="middle" font-weight="600">{escape(c)}</text>')
    for gi, g in enumerate(groups):
        if len(groups) > 1 or g["name"]:
            body.append(f'<text x="0" y="{y + 15}" fill="{P.INK}" font-weight="600">{escape(g["name"])}</text>')
            body.append(f'<line x1="0" x2="{width}" y1="{y + 20.5}" y2="{y + 20.5}" stroke="{P.GRID}"/>')
            y += 24
        if g.get("note"):
            body.append(f'<text x="8" y="{y + 12}" fill="{P.MUTED}" font-size="11">{escape(g["note"])}</text>')
            y += 18
        for ri, r in enumerate(g["rows"]):
            cy = y + size / 2
            body.append(f'<text x="8" y="{cy + 4:.1f}" fill="{P.INK_2}">{escape(r["label"])}</text>')
            body.append(f'<text x="{label_w + sum(col_w) + 8}" y="{cy + 4:.1f}" fill="{P.MUTED}" font-size="11">{r["n"]:,}</text>')
            for ci, c in enumerate(columns):
                cx = x0 + sum(col_w[:ci]) + col_w[ci] / 2
                v = cell(gi, ri, ci)
                mean, frac = (v or (0.0, 0.0))
                tip = f"{r['label']} · {c}: {frac:.0%} of {r['n']:,} cells express it, mean {mean:.2f}"
                dot = ""
                if frac > 0:
                    rad = max(1.5, math.sqrt(frac) * rmax)
                    dot = (f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{rad:.1f}" fill="{P.ramp(mean / vmax)}" '
                           f'stroke="{P.SURFACE}" stroke-width="1"/>')
                body.append(f'<g class="hit"><title>{escape(tip)}</title>'
                            f'<rect x="{cx - col_w[ci] / 2:.1f}" y="{y:.1f}" width="{col_w[ci]:.1f}" height="{size}" fill="transparent"/>'
                            f'{dot}</g>')
            y += size
        y += 6
    if not legend:
        return _svg(width, y, "".join(body), title)
    # legend: size (share expressing) and colour (mean)
    leg, bottom = _dot_legend(0, y + 12, max(width, 430), vmax, value_name)
    body.append(leg)
    return _svg(max(width, 430), bottom + 6, "".join(body), title)


def strip(rows, levels, colours, value, title, xlabel="log2(CPM + 1)"):
    """One row per label; one dot per sample at its pseudobulk value, coloured by the sample's condition level, with a
    tick at each level's mean. rows: [{"label", "points": [{"sample", "level", "value", "n_cells"}]}]."""
    rowh = max(22, 10 + 8 * len(levels))
    label_w = min(320, max([_w(r["label"]) for r in rows] + [60]) + 16)
    plot_w = 420
    vals = [p["value"] for r in rows for p in r["points"]] or [0.0]
    lo, hi = math.floor(min(vals)), max(math.ceil(max(vals)), math.floor(min(vals)) + 1)  # dots, not bars: no zero baseline
    top, left = 14, label_w
    height = top + rowh * len(rows) + 40
    sx = lambda v: left + (v - lo) / (hi - lo) * plot_w  # noqa: E731
    body = []
    step = max(1, math.ceil((hi - lo) / 6))
    ticks = list(range(lo, hi + 1, step))
    for t in ticks:
        body.append(f'<line x1="{sx(t):.1f}" x2="{sx(t):.1f}" y1="{top}" y2="{top + rowh * len(rows)}" stroke="{P.GRID}"/>'
                    f'<text x="{sx(t):.1f}" y="{top + rowh * len(rows) + 14}" fill="{P.MUTED}" font-size="11" '
                    f'text-anchor="middle">{t:g}</text>')
    body.append(f'<text x="{left + plot_w / 2}" y="{top + rowh * len(rows) + 30}" fill="{P.INK_2}" text-anchor="middle">{escape(xlabel)}</text>')
    for ri, r in enumerate(rows):
        y0 = top + ri * rowh
        body.append(f'<text x="8" y="{y0 + rowh / 2 + 4:.1f}" fill="{P.INK_2}">{escape(r["label"])}</text>')
        if ri:
            body.append(f'<line x1="0" x2="{left + plot_w}" y1="{y0 + 0.5}" y2="{y0 + 0.5}" stroke="{P.GRID}"/>')
        for li, lev in enumerate(levels):
            pts = [p for p in r["points"] if p["level"] == lev]
            if not pts:
                continue
            cy = y0 + 6 + (li + 0.5) * (rowh - 12) / len(levels)
            col = colours[li] if colours else P.CATEGORICAL[0]
            mean = sum(p["value"] for p in pts) / len(pts)
            body.append(f'<line x1="{sx(mean):.1f}" x2="{sx(mean):.1f}" y1="{cy - 6:.1f}" y2="{cy + 6:.1f}" stroke="{col}" '
                        f'stroke-width="2" stroke-linecap="round"/>')
            for p in pts:
                tip = f"{r['label']} · {p['sample']} ({lev}): {p['value']:.2f} {xlabel}, from {p['n_cells']:,} cells"
                body.append(f'<g class="hit"><title>{escape(tip)}</title>'
                            f'<circle cx="{sx(p["value"]):.1f}" cy="{cy:.1f}" r="12" fill="transparent"/>'
                            f'<circle cx="{sx(p["value"]):.1f}" cy="{cy:.1f}" r="4" fill="{col}" stroke="{P.SURFACE}" stroke-width="2"/></g>')
    # legend
    lx = 0
    ly = height + 6
    if len(levels) > 1 or (levels and levels[0]):
        for li, lev in enumerate(levels):
            col = colours[li] if colours else P.CATEGORICAL[0]
            body.append(f'<circle cx="{lx + 6}" cy="{ly}" r="4" fill="{col}"/><text x="{lx + 14}" y="{ly + 4}" fill="{P.INK_2}">{escape(str(lev))}</text>')
            lx += _w(lev) + 34
        height += 22
    return _svg(left + plot_w + 16, height + 6, "".join(body), title)


def pair_scatter(points, xname, yname, title, n_labels=3):
    """One dot per label at (mean of copy A, mean of copy B), with the diagonal; the most divergent labels named."""
    size, pad_l, pad_b = 240, 44, 40
    vmax = nice_max(max([max(p["x"], p["y"]) for p in points] + [0.1]))
    s = lambda v: v / vmax * size  # noqa: E731
    ox, oy = pad_l, 12 + size
    body = []
    for t in (0, vmax / 2, vmax):
        body.append(f'<line x1="{ox + s(t):.1f}" x2="{ox + s(t):.1f}" y1="{oy - size}" y2="{oy}" stroke="{P.GRID}"/>'
                    f'<line x1="{ox}" x2="{ox + size}" y1="{oy - s(t):.1f}" y2="{oy - s(t):.1f}" stroke="{P.GRID}"/>'
                    f'<text x="{ox + s(t):.1f}" y="{oy + 14}" fill="{P.MUTED}" font-size="11" text-anchor="middle">{t:g}</text>'
                    f'<text x="{ox - 6}" y="{oy - s(t) + 4:.1f}" fill="{P.MUTED}" font-size="11" text-anchor="end">{t:g}</text>')
    body.append(f'<line x1="{ox}" y1="{oy}" x2="{ox + size}" y2="{oy - size}" stroke="{P.AXIS}"/>')
    body.append(f'<text x="{ox + size / 2}" y="{oy + 32}" fill="{P.INK_2}" text-anchor="middle">{escape(xname)}</text>')
    body.append(f'<text transform="translate(12 {oy - size / 2}) rotate(-90)" fill="{P.INK_2}" text-anchor="middle">{escape(yname)}</text>')
    named = sorted(points, key=lambda p: -abs(p["x"] - p["y"]))[:n_labels]
    for p in points:
        cx, cy = ox + s(p["x"]), oy - s(p["y"])
        tip = f"{p['label']}: {xname} {p['x']:.2f}, {yname} {p['y']:.2f} (mean log-normalised, {p['n']:,} cells)"
        body.append(f'<g class="hit"><title>{escape(tip)}</title><circle cx="{cx:.1f}" cy="{cy:.1f}" r="12" fill="transparent"/>'
                    f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4" fill="{P.CATEGORICAL[0]}" stroke="{P.SURFACE}" stroke-width="2"/></g>')
    for p in named:
        if abs(p["x"] - p["y"]) < 0.05:
            continue
        cx, cy = ox + s(p["x"]), oy - s(p["y"])
        anchor = "end" if cx > ox + size * 0.7 else "start"
        dx = -8 if anchor == "end" else 8
        body.append(f'<text x="{cx + dx:.1f}" y="{cy - 6:.1f}" fill="{P.INK_2}" font-size="11" text-anchor="{anchor}">{escape(p["label"])}</text>')
    return _svg(ox + size + 16, oy + pad_b + 4, "".join(body), title)


def thumbnail(points, width=320, height=180, picked=()):
    """A dataset's embedding as a small picture for its card, as the explorer first shows it: each cell a dot (a
    zero-length line with round caps, one path per colour), neutral but for the cells of the `picked` label codes,
    which take the first categorical colours. points: (x, y) or (x, y, label code); without codes every cell is blue.
    Scaled to fit with the aspect kept. Decorative: the card names it."""
    if not points:
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" aria-hidden="true"></svg>'
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    pad = 8
    k = min((width - 2 * pad) / ((x1 - x0) or 1), (height - 2 * pad) / ((y1 - y0) or 1))
    ox = (width - k * (x1 - x0)) / 2
    oy = (height - k * (y1 - y0)) / 2
    coloured = len(points[0]) > 2 and picked
    paths = {}  # colour -> its cells' path; the neutral cells first, so the picked ones lie on top
    for pt in points:
        col = P.CATEGORICAL[picked.index(pt[2])] if coloured and pt[2] in picked else P.NEUTRAL if coloured else P.BLUE[500]
        paths.setdefault(col, []).append(f"M{ox + k * (pt[0] - x0):.1f} {height - oy - k * (pt[1] - y0):.1f}h0")
    order = sorted(paths, key=lambda c: c != P.NEUTRAL)
    body = "".join(f'<path d="{"".join(paths[c])}" fill="none" stroke="{c}" stroke-opacity="{0.9 if coloured else 0.55}" '
                   f'stroke-width="2.4" stroke-linecap="round"/>' for c in order)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
            f'aria-hidden="true">{body}</svg>')
