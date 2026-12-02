#!/usr/bin/env python3
"""Publication-oriented editable SVG figures for the p2 drawing tasks."""
import html
import math
import re

INK = "#1F2937"
MUTED = "#4B5563"
RULE = "#CBD5E1"
PALE = "#F1F5F9"
BLUE = "#2F5D8A"
BLUE_L = "#DCE7F2"
ORANGE = "#B45309"
ORANGE_L = "#FDE8D7"
GREEN = "#3F6B52"
GREEN_L = "#E3EEE7"
WHITE = "#FFFFFF"
FONT = "Arial, Helvetica, 'Noto Sans CJK SC', 'Microsoft YaHei', sans-serif"


def esc(s):
    return html.escape(str(s or ""), quote=True)


def clean(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def wrap(s, width_chars):
    """Approximate wrapping: CJK counts 1, ASCII 0.55."""
    s = clean(s)
    if not s:
        return [""]
    lines, cur, w = [], "", 0.0
    for ch in s:
        cw = 1.0 if ord(ch) > 127 else 0.55
        if w + cw > width_chars and cur:
            lines.append(cur)
            cur, w = ch, cw
        else:
            cur += ch
            w += cw
    if cur:
        lines.append(cur)
    return lines[:4]


def text(x, y, s, size=12, weight="normal", fill=INK, anchor="start", opacity=1.0, id_=None):
    attrs = ' id="%s"' % esc(id_) if id_ else ""
    return ('<text%s x="%.1f" y="%.1f" font-family="%s" font-size="%d" font-weight="%s" '
            'fill="%s" text-anchor="%s" opacity="%.2f">%s</text>' %
            (attrs, x, y, FONT, size, weight, fill, anchor, opacity, esc(s)))


def rect(x, y, w, h, fill=WHITE, stroke=RULE, rx=6, sw=1.0, dash=None, opacity=1.0, id_=None):
    d = ' stroke-dasharray="%s"' % dash if dash else ""
    i = ' id="%s"' % esc(id_) if id_ else ""
    return ('<rect%s x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%d" fill="%s" '
            'fill-opacity="%.2f" stroke="%s" stroke-width="%.1f"%s/>' %
            (i, x, y, w, h, rx, fill, opacity, stroke, sw, d))


def line(x1, y1, x2, y2, stroke=INK, sw=1.6, dash=None, marker=None):
    d = ' stroke-dasharray="%s"' % dash if dash else ""
    m = ' marker-end="url(#%s)"' % marker if marker else ""
    return ('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="%.1f"%s%s/>' %
            (x1, y1, x2, y2, stroke, sw, d, m))


def path(d, stroke=INK, sw=1.6, dash=None, marker=None, fill="none"):
    da = ' stroke-dasharray="%s"' % dash if dash else ""
    m = ' marker-end="url(#%s)"' % marker if marker else ""
    return ('<path d="%s" fill="%s" stroke="%s" stroke-width="%.1f"%s%s/>' %
            (d, fill, stroke, sw, da, m))


def svg_open(w, h, title, desc):
    return ['<?xml version="1.0" encoding="UTF-8"?>',
            '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" role="img">' % (w, h, w, h),
            '<title>%s</title>' % esc(title),
            '<desc>%s</desc>' % esc(desc),
            '<defs>'
            '<marker id="arrow" markerWidth="9" markerHeight="8" refX="8" refY="4" orient="auto">'
            '<path d="M0,0 L9,4 L0,8 z" fill="%s"/></marker>'
            '<marker id="arrowAccent" markerWidth="9" markerHeight="8" refX="8" refY="4" orient="auto">'
            '<path d="M0,0 L9,4 L0,8 z" fill="%s"/></marker>'
            '<marker id="arrowMuted" markerWidth="9" markerHeight="8" refX="8" refY="4" orient="auto">'
            '<path d="M0,0 L9,4 L0,8 z" fill="%s"/></marker>'
            '</defs>' % (INK, ORANGE, MUTED),
            '<rect x="0" y="0" width="%d" height="%d" fill="%s"/>' % (w, h, WHITE)]


def panel_label(x, y, letter):
    return text(x, y, letter, size=15, weight="bold", fill=INK)


def header(facts, subtitle):
    out = [text(42, 42, facts.get("title") or "Source-bound figure", size=20, weight="bold"),
           text(42, 62, subtitle, size=10.5, fill=MUTED)]
    out.append(line(42, 74, 958, 74, stroke=RULE, sw=1))
    return out


def footer(facts, note=""):
    src = []
    for e in facts.get("entities", [])[:3]:
        if e.get("source"):
            src.append("%s: %s" % (e["id"], str(e["source"])[:26]))
    left = "Editable vector figure · text remains live · source anchors: " + ("; ".join(src) if src else "see figure_spec.json")
    return [line(42, 668, 958, 668, stroke=RULE, sw=1),
            text(42, 686, left[:150], size=8.5, fill=MUTED),
            text(958, 686, note[:80], size=8.5, fill=MUTED, anchor="end")]


# ---------------------------------------------------------------- graph layout
def _levels(entities, relations):
    names = {e["name"]: e for e in entities}
    adj = {n: [] for n in names}
    indeg = {n: 0 for n in names}
    for r in relations:
        a, b = r.get("from"), r.get("to")
        if a in names and b in names and a != b:
            adj[a].append(b)
            indeg[b] += 1
    level = {n: 0 for n in names}
    # relax longest-path on DAG; if cycle, cap iterations
    for _ in range(len(names) + 2):
        changed = False
        for a, bs in adj.items():
            for b in bs:
                if level[b] < level[a] + 1 and level[a] + 1 < len(names):
                    level[b] = level[a] + 1
                    changed = True
        if not changed:
            break
    if max(level.values() or [0]) > 5:
        level = {n: i % 4 for i, n in enumerate(names)}
    return level


def _node_positions(entities, relations, x0, y0, area_w, area_h):
    level = _levels(entities, relations)
    groups = {}
    for e in entities:
        groups.setdefault(level.get(e["name"], 0), []).append(e)
    maxlvl = max(groups) if groups else 0
    ncol = maxlvl + 1
    box_w, box_h = min(132, max(92, (area_w - max(0, ncol - 1) * 24) / max(1, ncol))), 46
    gap_x = max(16, (area_w - ncol * box_w) / max(1, ncol - 1)) if ncol > 1 else 0
    pos = {}
    for lvl, items in groups.items():
        n = len(items)
        gap_y = max(14, (area_h - n * box_h) / max(1, n + 1))
        for i, e in enumerate(items):
            cx = x0 + lvl * (box_w + gap_x)
            cy = y0 + gap_y + i * (box_h + gap_y)
            pos[e["name"]] = (cx, cy)
    return pos, box_w, box_h, level


def _edge(pos, box_w, box_h, r, level):
    a, b = pos.get(r.get("from")), pos.get(r.get("to"))
    if not a or not b:
        return None, None
    inhibit = str(r.get("type", "")).lower() in {"inhibits", "represses", "blocks", "attenuates", "degrades", "抑制"}
    color = ORANGE if inhibit else INK
    marker = None if inhibit else ("arrowAccent" if inhibit else "arrow")
    if abs(a[1] - b[1]) < 4 and b[0] > a[0]:
        x1, y1 = a[0] + box_w, a[1] + box_h / 2
        x2, y2 = b[0] - 2, b[1] + box_h / 2
        d = "M%.1f %.1f L%.1f %.1f" % (x1, y1, x2, y2)
        lx, ly = (x1 + x2) / 2, y1 - 7
    elif b[0] > a[0] and abs(a[1] - b[1]) >= 4:
        x1, y1 = a[0] + box_w / 2, a[1] + box_h
        x2, y2 = b[0] + box_w / 2, b[1] - 2
        midy = (y1 + y2) / 2
        d = "M%.1f %.1f L%.1f %.1f L%.1f %.1f L%.1f %.1f" % (x1, y1, x1, midy, x2, midy, x2, y2)
        lx, ly = (x1 + x2) / 2, midy - 6
    else:
        # feedback / same-column: route below the boxes
        x1, y1 = a[0] + box_w / 2, a[1] + box_h
        x2, y2 = b[0] + box_w / 2, b[1] + box_h
        yb = max(y1, y2) + 20
        d = "M%.1f %.1f L%.1f %.1f L%.1f %.1f L%.1f %.1f" % (x1, y1, x1, yb, x2, yb, x2, y2)
        lx, ly = (x1 + x2) / 2, yb + 12
    return (d, color, marker, inhibit, lx, ly), (x2, y2)


def _draw_edge(r, pos, box_w, box_h, level):
    got, end = _edge(pos, box_w, box_h, r, level)
    if not got:
        return []
    d, color, marker, inhibit, lx, ly = got
    out = [path(d, stroke=color, sw=1.5, dash="5 4" if r.get("type") == "next_step" else None, marker=marker)]
    if inhibit:
        # T-bar perpendicular to the final segment
        x, y = end
        out.append(line(x - 7, y - 6, x + 7, y + 6, stroke=ORANGE, sw=2.2))
        out.append(line(x - 7, y + 6, x + 7, y - 6, stroke=ORANGE, sw=2.2))
    label = str(r.get("type") or "related")
    out.append(rect(lx - max(18, len(label) * 3.2), ly - 10, max(36, len(label) * 6.4), 14,
                    fill=WHITE, stroke=WHITE, rx=2, sw=0))
    out.append(text(lx, ly, label, size=8.5, fill=color, anchor="middle"))
    return out


# ---------------------------------------------------------------- schematic
def draw_schematic(facts, mode):
    w, h = 1000, 700
    ents = facts["entities"][:9]
    rels = facts["relations"][:12]
    out = svg_open(w, h, facts["title"], "Editable relationship schematic with per-element provenance.")
    out += header(facts, "a  Entity–relation map   ·   b  Evidence trail   ·   c  Data mapping   ·   d  Legend")
    out.append(panel_label(42, 100, "a"))
    pos, bw, bh, level = _node_positions(ents, rels, 60, 118, 560, 290)
    # connectors first, so boxes sit above them
    for r in rels:
        out += _draw_edge(r, pos, bw, bh, level)
    for e in ents:
        x, y = pos.get(e["name"], (60, 118))
        fill, stroke = (BLUE_L, BLUE) if e.get("type") in {"molecule", "biological"} else (PALE, RULE)
        if e.get("type") == "apparatus":
            fill, stroke = (ORANGE_L, ORANGE)
        out.append('<g id="node-%s">' % esc(e["id"]))
        out.append("<title>%s</title>" % esc((e.get("quote") or e.get("source") or e["name"])[:300]))
        out.append(rect(x, y, bw, bh, fill=fill, stroke=stroke, rx=6, sw=1.2))
        out.append(text(x + 8, y + 19, e["name"][:18], size=11, weight="bold"))
        meta = "%s · %s" % (e.get("type", "concept"), e["id"])
        out.append(text(x + 8, y + 35, meta, size=8, fill=MUTED))
        out.append("</g>")
    # evidence panel
    ex, ey = 680, 112
    out.append(panel_label(ex, 100, "b"))
    out.append(text(ex, ey + 8, "Evidence trail (verbatim)", size=10, weight="bold"))
    rows = []
    for e in ents[:5]:
        q = clean(e.get("quote") or e.get("source") or "not_reported")
        rows.append((e["name"], q))
    for r in rels[:3]:
        rows.append(("%s → %s" % (r["from"], r["to"]), clean(r.get("quote") or r.get("direction_evidence") or "not_reported")))
    y = ey + 24
    for name, q in rows[:9]:
        if y > 520:
            break
        out.append(text(ex, y, name[:20], size=8.8, weight="bold"))
        for ln in wrap(q, 42)[:2]:
            y += 11
            out.append(text(ex + 8, y, ln, size=7.8, fill=MUTED))
        y += 16
    # data mapping (bottom left); legend moves to the right column
    out += _bottom_data(facts, 60, 430, 560, "c  Data mapping")
    lx, ly = ex, 548
    out.append(text(lx, ly, "d  Legend", size=10, weight="bold"))
    legend = [("molecule / biological", BLUE_L, BLUE), ("apparatus / process", ORANGE_L, ORANGE),
              ("concept / outcome", PALE, RULE)]
    for i, (lab, fill, stroke) in enumerate(legend):
        yy = ly + 18 + i * 18
        out.append(rect(lx, yy - 9, 12, 10, fill=fill, stroke=stroke, rx=2, sw=1))
        out.append(text(lx + 18, yy, lab, size=8.5, fill=MUTED))
    out.append(text(lx, ly + 80, "→ activation / flow    ⊣ inhibition", size=8.5, fill=MUTED))
    out += footer(facts, "schematic")
    out.append("</svg>")
    spec = _spec(facts, "schematic", {"nodes": len(ents), "edges": len(rels), "layout": "topological levels"})
    return "\n".join(out), spec


# ---------------------------------------------------------------- chart
def draw_chart(facts, mode):
    w, h = 1000, 700
    series = facts["data"]["series"][:3]
    out = svg_open(w, h, facts["title"], "Editable source-value chart with unit and row-level provenance.")
    out += header(facts, "a  Source values   ·   b  Data table and provenance   ·   c  Export / unit checks")
    out.append(panel_label(42, 100, "a"))
    x0, y0, cw, ch = 78, 120, 620, 360
    # axes and grid
    out.append(line(x0, y0, x0, y0 + ch, stroke=INK, sw=1.2))
    out.append(line(x0, y0 + ch, x0 + cw, y0 + ch, stroke=INK, sw=1.2))
    if not series:
        out.append(rect(x0 + 120, y0 + 120, 380, 90, fill=PALE, stroke=RULE, rx=6))
        out.append(text(x0 + 310, y0 + 158, "No numeric values reported in the source", size=12, fill=MUTED, anchor="middle"))
        out.append(text(x0 + 310, y0 + 178, "Chart intentionally left empty — not fabricated", size=9, fill=MUTED, anchor="middle"))
    else:
        all_pts = [p for s in series for p in s["points"]]
        maxv = max([abs(float(p["value"])) for p in all_pts] + [1.0])
        # choose a nice upper bound
        mag = 10 ** math.floor(math.log10(maxv)) if maxv > 0 else 1
        top = math.ceil(maxv / mag * 1.1) * mag
        ticks = 4
        for i in range(ticks + 1):
            val = top * i / ticks
            yy = y0 + ch - ch * i / ticks
            out.append(line(x0, yy, x0 + cw, yy, stroke="#E5E7EB", sw=1))
            out.append(text(x0 - 8, yy + 4, ("%g" % val), size=8.5, fill=MUTED, anchor="end"))
        unit = series[0].get("unit") or "unit not reported"
        out.append(text(x0 - 8, y0 - 12, unit[:28], size=9, fill=MUTED))
        groups = len(series[0]["points"])
        ng = max(1, groups)
        group_w = cw / ng
        bar_w = min(34, group_w * 0.62 / len(series))
        colors = [BLUE, ORANGE, GREEN]
        for si, s in enumerate(series):
            for pi, p in enumerate(s["points"][:ng]):
                bh = max(1.5, abs(float(p["value"])) / top * ch)
                bx = x0 + pi * group_w + (group_w - bar_w * len(series)) / 2 + si * bar_w
                by = y0 + ch - bh
                out.append('<g id="bar-%d-%d">' % (si + 1, pi + 1))
                out.append("<title>%s</title>" % esc((p.get("quote") or p.get("doc") or "")[:300]))
                out.append(rect(bx, by, bar_w - 2, bh, fill=colors[si % len(colors)], stroke=colors[si % len(colors)], rx=2, sw=0.6))
                label = ("%g" % p["value"]) + (p.get("unit") or s.get("unit") or "")
                out.append(text(bx + (bar_w - 2) / 2, by - 4, label[:12], size=8, fill=INK, anchor="middle"))
                out.append("</g>")
        # x labels (wrapped)
        for pi, p in enumerate(series[0]["points"][:ng]):
            lines = wrap(p["label"], 10)
            for k, ln in enumerate(lines[:2]):
                out.append(text(x0 + pi * group_w + group_w / 2, y0 + ch + 14 + k * 10,
                                ln, size=8, fill=MUTED, anchor="middle"))
        # legend
        if len(series) > 1:
            lx = x0 + cw - 130
            for si, s in enumerate(series):
                yy = y0 - 26 + si * 15
                out.append(rect(lx, yy - 7, 9, 9, fill=colors[si % len(colors)], stroke=colors[si % len(colors)], rx=1, sw=0))
                out.append(text(lx + 14, yy + 1, s["name"][:20], size=8.2, fill=MUTED))
    # data table
    tx, ty = 740, 112
    out.append(panel_label(tx, 100, "b"))
    out.append(text(tx, ty + 8, "Rows used (verbatim source)", size=10, weight="bold"))
    out.append(line(tx, ty + 16, 958, ty + 16, stroke=RULE, sw=1))
    y = ty + 32
    for p in facts["data"]["flat"][:10]:
        if y > 500:
            break
        out.append(text(tx, y, p["label"][:18], size=8.5, weight="bold"))
        out.append(text(958, y, ("%g%s" % (p["value"], p.get("unit", "")))[:14], size=8.5, anchor="end"))
        y += 11
        for ln in wrap(p.get("quote") or p.get("doc") or "not_reported", 38)[:2]:
            out.append(text(tx + 4, y, ln, size=7.2, fill=MUTED))
            y += 9
        y += 7
    # checks
    out.append(panel_label(tx, 540, "c"))
    checks = ["unit preserved: %s" % ("yes" if all(p.get("unit") for p in facts["data"]["flat"]) else "not fully reported"),
              "n rows: %d" % len(facts["data"]["flat"]),
              "values not transformed or normalised",
              "text remains editable in SVG"]
    for i, c in enumerate(checks):
        out.append(text(tx, 558 + i * 16, "• " + c, size=8.2, fill=MUTED))
    out += footer(facts, "source-value chart")
    out.append("</svg>")
    spec = _spec(facts, "source_value_chart", {"series": len(series), "rows": len(facts["data"]["flat"]),
                                               "units": sorted({p.get("unit", "") for p in facts["data"]["flat"]})})
    return "\n".join(out), spec


# ---------------------------------------------------------------- pathway
COMPARTMENTS = [
    ("Extracellular / 胞外", 108, 170, ["胞外", "分泌", "培养基", "extracellular", "secreted", "ligand", "配体"]),
    ("Plasma membrane / 膜", 186, 238, ["受体", "receptor", "膜", "membrane", "channel", "通道", "转运体"]),
    ("Cytoplasm / 胞质", 254, 470, ["胞质", "cytoplasm", "激酶", "kinase", "信号", "signal", "细胞质"]),
    ("Nucleus / 核", 486, 620, ["核", "nucleus", "转录", "transcription", "基因", "gene", "染色质"]),
]


def _compartment(e):
    s = (e["name"] + " " + e.get("type", "")).lower()
    for i, (_, _, _, keys) in enumerate(COMPARTMENTS):
        if any(k.lower() in s for k in keys):
            return i
    return 2


def draw_pathway(facts, mode):
    w, h = 1000, 720
    ents = facts["entities"][:9]
    rels = facts["relations"][:12]
    out = svg_open(w, h, facts["title"], "Editable mechanism pathway with activation/inhibition semantics and source anchors.")
    out += header(facts, "a  Mechanism pathway (direction from source)   ·   b  Step evidence   ·   c  Semantics")
    out.append(panel_label(42, 100, "a"))
    # compartment bands
    for i, (label, y1, y2, _) in enumerate(COMPARTMENTS):
        fill = "#FAFAFA" if i % 2 == 0 else WHITE
        out.append(rect(52, y1, 600, y2 - y1, fill=fill, stroke=RULE, rx=4, sw=0.8, dash="3 5"))
        out.append(text(60, y1 + 13, label, size=8.5, fill=MUTED))
    # assign nodes: vertical flow inside each compartment, top to bottom
    groups = {}
    for e in ents:
        groups.setdefault(_compartment(e), []).append(e)
    pos = {}
    for ci, items in groups.items():
        _, y1, y2, _ = COMPARTMENTS[ci]
        n = len(items)
        bh = 44 if n <= 3 else 34
        gap = 12 if n <= 3 else 7
        total = n * bh + max(0, n - 1) * gap
        bw = 230
        x = 80 + (560 - bw) / 2
        y_start = y1 + max(6, (y2 - y1 - total) / 2)
        for j, e in enumerate(items):
            y = y_start + j * (bh + gap)
            pos[e["name"]] = (x, y, bw, bh)
    # edges
    for r in rels:
        a, b = pos.get(r["from"]), pos.get(r["to"])
        if not a or not b:
            continue
        inhibit = str(r.get("type", "")).lower() in {"inhibits", "represses", "blocks", "attenuates", "degrades", "抑制"}
        color = ORANGE if inhibit else INK
        if abs(a[1] - b[1]) < 6:
            x1, y1 = a[0] + a[2], a[1] + 23
            x2, y2 = b[0] - 2, b[1] + 23
            d = "M%.1f %.1f L%.1f %.1f" % (x1, y1, x2, y2)
        else:
            x1, y1 = a[0] + a[2] / 2, a[1] + (a[3] if b[1] > a[1] else 0)
            x2, y2 = b[0] + b[2] / 2, b[1] + (0 if b[1] > a[1] else b[3])
            d = "M%.1f %.1f L%.1f %.1f" % (x1, y1, x2, y2)
        out.append(path(d, stroke=color, sw=1.5, marker=None if inhibit else "arrow"))
        if inhibit:
            out.append(line(x2 - 7, y2 - 6, x2 + 7, y2 + 6, stroke=ORANGE, sw=2.2))
            out.append(line(x2 - 7, y2 + 6, x2 + 7, y2 - 6, stroke=ORANGE, sw=2.2))
        if abs(x1 - x2) < 4:
            lx, ly = min(632, x1 + 8), (y1 + y2) / 2 + 4
            out.append(rect(lx - 3, ly - 10, 62, 13, fill=WHITE, stroke=WHITE, rx=2, sw=0))
            out.append(text(lx, ly, str(r.get("type", ""))[:16], size=8, fill=color, anchor="start"))
        else:
            lx, ly = (x1 + x2) / 2, y1 - 6
            out.append(rect(lx - 26, ly - 10, 52, 13, fill=WHITE, stroke=WHITE, rx=2, sw=0))
            out.append(text(lx, ly, str(r.get("type", ""))[:16], size=8, fill=color, anchor="middle"))
    # nodes
    for e in ents:
        x, y, bw, bh = pos.get(e["name"], (80, 300, 140, 46))
        fill, stroke = (BLUE_L, BLUE) if e.get("type") == "molecule" else (PALE, RULE)
        if _compartment(e) == 1:
            fill, stroke = (ORANGE_L, ORANGE)
        out.append('<g id="node-%s">' % esc(e["id"]))
        out.append("<title>%s</title>" % esc((e.get("quote") or e.get("source") or e["name"])[:300]))
        out.append(rect(x, y, bw, bh, fill=fill, stroke=stroke, rx=5, sw=1.2))
        out.append(text(x + bw / 2, y + (18 if bh < 40 else 19), e["name"][:22], size=10,
                        weight="bold", anchor="middle"))
        if bh >= 40:
            out.append(text(x + bw / 2, y + 34, e.get("type", ""), size=7.5, fill=MUTED, anchor="middle"))
        out.append("</g>")
    # step evidence table
    tx, ty = 690, 112
    out.append(panel_label(tx, 100, "b"))
    out.append(text(tx, ty + 8, "Pathway steps in source order", size=10, weight="bold"))
    y = ty + 30
    for i, r in enumerate(rels[:8], 1):
        out.append(text(tx, y, "%d. %s → %s" % (i, r["from"][:12], r["to"][:12]), size=8.5, weight="bold"))
        y += 12
        out.append(text(tx + 10, y, "type: %s" % r.get("type", "not_reported"), size=7.8, fill=MUTED))
        y += 11
        for ln in wrap(r.get("quote") or r.get("direction_evidence") or "not_reported", 38)[:2]:
            out.append(text(tx + 10, y, ln, size=7.2, fill=MUTED))
            y += 9
        y += 8
        if y > 540:
            break
    # legend
    out.append(panel_label(tx, 570, "c"))
    out.append(line(tx, 590, tx + 34, 590, stroke=INK, sw=1.5, marker="arrow"))
    out.append(text(tx + 44, 594, "activation / flow (source verb)", size=8.2, fill=MUTED))
    out.append(line(tx, 612, tx + 34, 612, stroke=ORANGE, sw=1.5))
    out.append(line(tx + 30, 606, tx + 38, 618, stroke=ORANGE, sw=2))
    out.append(text(tx + 44, 616, "inhibition / block (source verb)", size=8.2, fill=MUTED))
    out.append(text(tx, 642, "Direction is never inferred from layout alone.", size=8.2, fill=MUTED))
    out += footer(facts, "mechanism pathway")
    out.append("</svg>")
    spec = _spec(facts, "biological_pathway", {"nodes": len(ents), "steps": len(rels),
                                               "compartments": [COMPARTMENTS[_compartment(e)][0] for e in ents[:6]]})
    return "\n".join(out), spec


# ---------------------------------------------------------------- apparatus
def draw_apparatus(facts, mode):
    w, h = 1000, 700
    ents = facts["entities"][:10]
    rels = facts["relations"][:12]
    out = svg_open(w, h, facts["title"], "Editable apparatus and technical-route diagram with grouped stages.")
    out += header(facts, "a  Apparatus modules and sample route   ·   b  Step table   ·   c  Value checks   ·   d  Legend")
    out.append(panel_label(42, 100, "a"))
    # stages: group entities in source/relation order, max 4 stages
    order = []
    for r in rels:
        for n in (r["from"], r["to"]):
            if n not in order and any(e["name"] == n for e in ents):
                order.append(n)
    for e in ents:
        if e["name"] not in order:
            order.append(e["name"])
    order = order[:8]
    per_stage = 2 if len(order) > 4 else max(1, math.ceil(len(order) / 3))
    stages = [order[i:i + per_stage] for i in range(0, len(order), per_stage)][:4]
    x0, y0 = 62, 150
    stage_w, gap = 208, 34
    box_w, box_h = 168, 62
    stage_h = max(120, min(300, max([len(s) for s in stages] + [1]) * (box_h + 24) + 42))
    pos = {}
    for si, names in enumerate(stages):
        sx = x0 + si * (stage_w + gap)
        out.append(rect(sx, y0 - 12, stage_w, stage_h, fill="#FAFAFA", stroke=RULE, rx=6, sw=0.9, dash="6 5"))
        out.append(text(sx + 8, y0 + 2, "Stage %d" % (si + 1), size=8.5, fill=MUTED))
        for j, name in enumerate(names):
            e = next((x for x in ents if x["name"] == name), None)
            if not e:
                continue
            bx = sx + (stage_w - box_w) / 2
            by = y0 + 22 + j * (box_h + 24)
            pos[name] = (bx, by, box_w, box_h)
            fill, stroke = (ORANGE_L, ORANGE) if e.get("type") == "apparatus" else (BLUE_L, BLUE)
            out.append('<g id="node-%s">' % esc(e["id"]))
            out.append("<title>%s</title>" % esc((e.get("quote") or e.get("source") or e["name"])[:300]))
            out.append(rect(bx, by, box_w, box_h, fill=fill, stroke=stroke, rx=5, sw=1.2))
            for k, ln in enumerate(wrap(e["name"], 16)[:2]):
                out.append(text(bx + 8, by + 20 + k * 13, ln, size=9.5, weight="bold"))
            out.append(text(bx + 8, by + 52, (e.get("type") or "")[:18], size=7.5, fill=MUTED))
            out.append("</g>")
    # edges between stages and within
    for r in rels:
        a, b = pos.get(r["from"]), pos.get(r["to"])
        if not a or not b:
            continue
        if a[0] == b[0]:
            x1, y1 = a[0] + a[2] / 2, a[1] + a[3]
            x2, y2 = b[0] + b[2] / 2, b[1]
        else:
            x1, y1 = a[0] + a[2], a[1] + a[3] / 2
            x2, y2 = b[0], b[1] + b[3] / 2
        out.append(path("M%.1f %.1f L%.1f %.1f" % (x1, y1, x2, y2), stroke=INK, sw=1.5, marker="arrow"))
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        out.append(rect(mx - 18, my - 9, 36, 13, fill=WHITE, stroke=WHITE, rx=2, sw=0))
        out.append(text(mx, my, str(r.get("type", ""))[:12], size=7.5, fill=MUTED, anchor="middle"))
    out += _bottom_data(facts, 62, 430, 560, "c  Sample / value checks")
    # table
    tx, ty = 690, 112
    out.append(panel_label(tx, 100, "b"))
    out.append(text(tx, ty + 8, "Route / apparatus evidence", size=10, weight="bold"))
    y = ty + 30
    for i, e in enumerate(ents[:8], 1):
        out.append(text(tx, y, "%d. %s" % (i, e["name"][:22]), size=8.5, weight="bold"))
        y += 11
        for ln in wrap(e.get("quote") or e.get("source") or "not_reported", 40)[:2]:
            out.append(text(tx + 8, y, ln, size=7.2, fill=MUTED))
            y += 9
        y += 7
        if y > 540:
            break
    out.append(panel_label(tx, 570, "d"))
    out.append(rect(tx, 582, 34, 16, fill="#FAFAFA", stroke=RULE, rx=4, sw=0.9, dash="6 5"))
    out.append(text(tx + 44, 594, "dashed = stage / functional group boundary", size=8.2, fill=MUTED))
    out.append(text(tx, 618, "solid arrow = material or signal flow in source", size=8.2, fill=MUTED))
    out += footer(facts, "apparatus & route")
    out.append("</svg>")
    spec = _spec(facts, "apparatus_route", {"modules": len(ents), "stages": len(stages),
                                            "stage_order": stages})
    return "\n".join(out), spec


# ---------------------------------------------------------------- graphical abstract
def draw_graphical_abstract(facts, mode):
    w, h = 1000, 640
    out = svg_open(w, h, facts["title"], "Editable graphical abstract: problem, approach, key result, impact.")
    out += header(facts, "Graphical abstract · one message per column · every claim source-bound")
    cols = [
        ("Problem", "研究问题", BLUE, BLUE_L, facts.get("ga_problem") or ""),
        ("Approach", "方法", GREEN, GREEN_L, facts.get("ga_approach") or ""),
        ("Key result", "关键结果", ORANGE, ORANGE_L, facts.get("ga_result") or ""),
        ("Impact", "意义", BLUE, BLUE_L, facts.get("ga_impact") or ""),
    ]
    x0, y0, cw, ch, gap = 50, 112, 208, 270, 28
    for i, (en, zh, color, light, body) in enumerate(cols):
        x = x0 + i * (cw + gap)
        out.append(rect(x, y0, cw, ch, fill=light if i != 2 else "#FFF8F1", stroke=color, rx=8, sw=1.3))
        out.append(text(x + 14, y0 + 28, en, size=13, weight="bold", fill=color))
        out.append(text(x + 14, y0 + 44, zh, size=9, fill=MUTED))
        lines = wrap(body or _ga_fallback(facts, i), 17)[:8]
        for k, ln in enumerate(lines):
            out.append(text(x + 14, y0 + 72 + k * 16, ln, size=9.2))
        if i < 3:
            ax1 = x + cw + 4
            ax2 = x + cw + gap - 4
            out.append(path("M%.1f %.1f L%.1f %.1f" % (ax1, y0 + ch / 2, ax2, y0 + ch / 2),
                            stroke=INK, sw=1.8, marker="arrow"))
    # result sparkline
    flat = facts["data"]["flat"][:6]
    if flat:
        bx, by, bw, bh = 50 + 2 * (cw + gap) + 14, y0 + 190, cw - 28, 54
        maxv = max([abs(p["value"]) for p in flat] + [1])
        for j, p in enumerate(flat):
            hh = max(2, abs(p["value"]) / maxv * bh)
            out.append(rect(bx + j * (bw / len(flat)), by + bh - hh, bw / len(flat) * 0.62, hh,
                            fill=ORANGE, stroke=ORANGE, rx=1, sw=0))
        out.append(text(bx, by + bh + 12, "source values (not normalised)", size=7.5, fill=MUTED))
    # bottom strip: one-sentence takeaway + provenance
    ty = 414
    out.append(rect(50, ty, 900, 86, fill=PALE, stroke=RULE, rx=6, sw=0.9))
    out.append(text(64, ty + 24, "One-sentence takeaway", size=10, weight="bold"))
    take = facts.get("ga_takeaway") or _ga_fallback(facts, 2)
    for k, ln in enumerate(wrap(take, 62)[:3]):
        out.append(text(64, ty + 44 + k * 14, ln, size=10))
    out.append(text(64, ty + 78, "Source: see figure_spec.json · graphical abstract is a summary, not a data panel",
                    size=7.6, fill=MUTED))
    # evidence strip fills the lower band and keeps every claim traceable
    ey = 522
    out.append(text(50, ey, "Evidence anchors", size=10, weight="bold"))
    rows = []
    for e in facts.get("entities", [])[:3]:
        rows.append((e.get("name"), e.get("quote") or e.get("source") or "not_reported"))
    for p in facts.get("data", {}).get("flat", [])[:2]:
        rows.append(("%s = %g%s" % (p["label"], p["value"], p.get("unit", "")), p.get("quote") or p.get("doc") or "not_reported"))
    for i, (name, q) in enumerate(rows[:5]):
        yy = ey + 18 + i * 18
        out.append(text(50, yy, str(name)[:26], size=8.6, weight="bold"))
        out.append(text(230, yy, str(q)[:86], size=8.2, fill=MUTED))
    out += footer(facts, "graphical abstract")
    out.append("</svg>")
    spec = _spec(facts, "graphical_abstract", {"columns": 4, "has_data": bool(flat),
                                               "takeaway": take[:200]})
    return "\n".join(out), spec


def _ga_fallback(facts, i):
    ents = facts.get("entities", [])
    flat = facts.get("data", {}).get("flat", [])
    if i == 0:
        return "来源未给出明确问题；请从摘要/引言读取。"
    if i == 1:
        names = "、".join(e["name"] for e in ents[:3]) if ents else "来源未报告方法"
        return "材料与步骤：" + names
    if i == 2:
        if flat:
            p = flat[0]
            return "关键数值：%s = %g%s（来源表）" % (p["label"], p["value"], p.get("unit", ""))
        return "来源未报告可量化结果。"
    return "结论仅覆盖来源已报告的证据；未报告项列入不确定性。"


def _bottom_data(facts, x, y, w, label="Data mapping"):
    out = [text(x, y, label, size=10, weight="bold")]
    flat = facts.get("data", {}).get("flat", [])[:4]
    if not flat:
        out.append(text(x, y + 18, "not_reported: no numeric values in source", size=8.5, fill=MUTED))
        return out
    maxv = max([abs(p["value"]) for p in flat] + [1])
    for i, p in enumerate(flat):
        yy = y + 20 + i * 22
        out.append(text(x, yy, p["label"][:22], size=8.8))
        out.append(text(x + 150, yy, ("%g%s" % (p["value"], p.get("unit", "")))[:16], size=8.8, anchor="end"))
        bw = max(2, abs(p["value"]) / maxv * 150)
        out.append(rect(x + 165, yy - 8, bw, 9, fill=BLUE_L, stroke=BLUE, rx=2, sw=0.7))
        out.append(text(x + 330, yy, ("src: " + str(p.get("doc") or "not_reported"))[:28], size=7.2, fill=MUTED))
    return out


def _spec(facts, workorder, extra):
    return {"workorder": workorder, "title": facts.get("title"),
            "entities": [{"id": e.get("id"), "name": e.get("name"), "type": e.get("type"),
                          "quote": e.get("quote"), "source": e.get("source"),
                          "span": e.get("span"), "line": e.get("line")} for e in facts.get("entities", [])],
            "relations": facts.get("relations", []),
            "data": facts.get("data", {}).get("flat", []),
            "layout": extra}


def build_figure(facts, mode):
    # enrich graphical abstract text from paper sections
    for key, idx in (("ga_problem", 0), ("ga_approach", 1), ("ga_result", 2), ("ga_impact", 3)):
        if not facts.get(key):
            facts[key] = _ga_fallback(facts, idx)
    if mode == "source_value_chart":
        return draw_chart(facts, mode)
    if mode == "biological_pathway":
        return draw_pathway(facts, mode)
    if mode == "apparatus_route":
        return draw_apparatus(facts, mode)
    if mode == "graphical_abstract":
        return draw_graphical_abstract(facts, mode)
    return draw_schematic(facts, mode)
