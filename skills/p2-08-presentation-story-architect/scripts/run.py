#!/usr/bin/env python3
"""Shared p2 engine: source-bound editable figure / PPT skill runner.

Self-contained: Python 3 standard library only. No third-party imports.
Environment overrides (for selftest / local use):
  P2_INPUT, P2_WORK, P2_OUTPUT
"""
import os, re, json, sys, html, math, zipfile, struct, zlib, shutil, traceback
from pathlib import Path

MODE = "presentation_structure"          # replaced per task
TASK_SLUG = "presentation-story-architect"       # replaced per task
VERSION = "1.0.0"

INPUT = Path(os.environ.get("P2_INPUT", "/input"))
WORK = Path(os.environ.get("P2_WORK", "/app/work"))
OUTPUT = Path(os.environ.get("P2_OUTPUT", "/app/output"))
CASE = INPUT / "case.json"
TASK_MD = INPUT / "task.md"
SPEC = WORK / "spec.json"

DRAW_MODES = {"schematic", "source_value_chart", "biological_pathway",
              "apparatus_route", "graphical_abstract"}
SLIDE_MODES = {"paper_to_slides", "ppt_build_edit", "presentation_structure", "ppt_template"}

PALETTE = ["#3B6EA8", "#D97746", "#4C9A72", "#8B6BB1", "#C0504D", "#5B8C8C", "#B58B2A", "#6B7280"]
REL_WORDS = {
    "激活": "activates", "促进": "promotes", "抑制": "inhibits", "阻遏": "inhibits",
    "结合": "binds", "相互作用": "interacts", "磷酸化": "phosphorylates",
    "导致": "leads_to", "引起": "causes", "转化": "converts_to", "上游": "upstream_of",
    "下游": "downstream_of", "调控": "regulates", "表达": "expresses",
    "→": "leads_to", "->": "leads_to", "→ ": "leads_to",
}
UNIT_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(%|mM|μM|uM|nM|ng/mL|μg/mL|mg/mL|kg|g|mg|µg|nm|µm|um|mm|cm|m|h|min|s|°C|℃|kPa|MPa|V|W|nmol|pmol|fold)\b", re.I)


# ---------------------------------------------------------------- utilities
def log(*a):
    print("[p2-engine]", *a, flush=True)


def safe_name(s, limit=80):
    s = re.sub(r"[\\/:*?\"<>|\r\n\t]+", " ", str(s or ""))
    s = re.sub(r"\s+", " ", s).strip()
    return (s[:limit] or "item")


def read_text(p, limit=400000):
    try:
        return Path(p).read_text(encoding="utf-8", errors="ignore")[:limit]
    except Exception:
        return ""


def esc(s):
    return html.escape(str(s), quote=True)


def json_dump(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def json_load(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8", errors="ignore"))
    except Exception:
        return default


def collect_strings(obj, out=None, depth=0):
    out = out if out is not None else []
    if depth > 12:
        return out
    if isinstance(obj, str):
        if obj.strip():
            out.append(obj.strip())
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(k, str) and k:
                out.append(k)
            collect_strings(v, out, depth + 1)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            collect_strings(v, out, depth + 1)
    return out


def find_key(obj, names, depth=0):
    """Find first value whose key matches one of names (case-insensitive substring)."""
    if depth > 12:
        return None
    if isinstance(obj, dict):
        for k, v in obj.items():
            kl = str(k).lower()
            if any(n in kl for n in names):
                return v
        for v in obj.values():
            got = find_key(v, names, depth + 1)
            if got is not None:
                return got
    elif isinstance(obj, list):
        for v in obj:
            got = find_key(v, names, depth + 1)
            if got is not None:
                return got
    return None


# ---------------------------------------------------------------- extraction
def extract_facts(case, task_text, source_texts):
    blob = "\n".join([task_text] + source_texts + collect_strings(case))
    explicit = {}

    entities = find_key(case, ["entities", "nodes", "concepts", "terms", "proteins", "genes"])
    if isinstance(entities, (list, tuple)):
        explicit["entities_raw"] = list(entities)
    relations = find_key(case, ["relations", "edges", "links", "pathway", "interactions"])
    if isinstance(relations, (list, tuple)):
        explicit["relations_raw"] = list(relations)
    data = find_key(case, ["data", "values", "series", "measurements", "numeric"])
    if isinstance(data, (list, tuple, dict)):
        explicit["data_raw"] = data

    # Entity candidates: explicit, then quoted / bulleted scientific terms.
    ent_names = []
    for e in explicit.get("entities_raw", []):
        if isinstance(e, str):
            ent_names.append(e.strip())
        elif isinstance(e, dict):
            nm = e.get("name") or e.get("label") or e.get("term") or e.get("entity")
            if nm:
                ent_names.append(str(nm).strip())
    if not ent_names:
        for line in blob.splitlines():
            line = line.strip(" \t#*-•0123456789.、)）")
            if 2 <= len(line) <= 40 and not line.lower().startswith(("http", "the ", "this ", "需要", "评价", "提交", "评分", "平台")):
                if re.search(r"[\u4e00-\u9fffA-Za-z]", line):
                    ent_names.append(line)
    seen, ents = set(), []
    for n in ent_names:
        n = safe_name(n, 48)
        if n and n.lower() not in seen:
            seen.add(n.lower())
            ents.append({"id": "E%d" % (len(ents) + 1), "name": n,
                         "type": infer_type(n), "source": "source text / case field"})
        if len(ents) >= 12:
            break
    if not ents:
        ents = [{"id": "E1", "name": "来源材料", "type": "process", "source": "fallback"}]

    rels = []
    for r in explicit.get("relations_raw", []):
        if isinstance(r, dict):
            a = r.get("from") or r.get("source") or r.get("subject")
            b = r.get("to") or r.get("target") or r.get("object")
            typ = r.get("type") or r.get("relation") or r.get("label") or "related_to"
            if a and b:
                rels.append({"from": str(a), "to": str(b), "type": str(typ), "source": "case field"})
        elif isinstance(r, (list, tuple)) and len(r) >= 2:
            rels.append({"from": str(r[0]), "to": str(r[1]), "type": "related_to", "source": "case field"})
    if not rels:
        for line in blob.splitlines():
            for w, typ in REL_WORDS.items():
                if w in line:
                    parts = re.split(re.escape(w), line, maxsplit=1)
                    if len(parts) == 2:
                        a = nearest_entity(parts[0], ents)
                        b = nearest_entity(parts[1], ents)
                        if a and b and a != b:
                            rels.append({"from": a, "to": b, "type": typ, "source": "relation phrase: " + w})
                    break
        if not rels and len(ents) >= 2:
            for a, b in zip(ents, ents[1:]):
                rels.append({"from": a["name"], "to": b["name"], "type": "next_step",
                             "source": "source order"})
    rels = rels[:20]

    # Data values: explicit first, then number+unit tokens in source text.
    data_items = []
    raw_data = explicit.get("data_raw")
    if isinstance(raw_data, dict):
        for k, v in raw_data.items():
            if isinstance(v, (int, float)):
                data_items.append({"label": str(k), "value": float(v), "unit": "", "source": "case field"})
    elif isinstance(raw_data, list):
        for item in raw_data:
            if isinstance(item, dict):
                lab = item.get("label") or item.get("name") or item.get("category") or "value"
                val = item.get("value") or item.get("y") or item.get("number")
                try:
                    val = float(val)
                except Exception:
                    continue
                data_items.append({"label": str(lab), "value": val,
                                   "unit": str(item.get("unit") or ""), "source": "case field"})
    if not data_items:
        for m in UNIT_RE.finditer("\n".join(source_texts) or blob):
            lab = blob[max(0, m.start() - 30):m.start()].strip().splitlines()[-1][-24:] or "value"
            data_items.append({"label": safe_name(lab, 24), "value": float(m.group(1)),
                               "unit": m.group(2), "source": "number+unit token"})
            if len(data_items) >= 8:
                break
    if not data_items:
        data_items = [{"label": "未报告数值", "value": 0, "unit": "", "source": "not_reported"}]

    title = str(find_key(case, ["title", "topic", "subject"]) or "")
    if not title and task_text:
        title = task_text.splitlines()[0].lstrip("# ").strip()
    title = safe_name(title, 90) or TASK_SLUG

    return {"title": title, "entities": ents, "relations": rels, "data": data_items,
            "workorder": MODE, "extractive": True, "source_chars": len("\n".join(source_texts))}


def infer_type(name):
    n = name.lower()
    if any(k in n for k in ["gene", "蛋白", "protein", "receptor", "受体", "kinase", "激酶"]):
        return "molecule"
    if any(k in n for k in ["细胞", "cell", "组织", "tissue", "菌", "strain"]):
        return "biological"
    if any(k in n for k in ["step", "步骤", "阶段", "phase", "stage", "流程", "route", "合成"]):
        return "process"
    if any(k in n for k in ["仪器", "装置", "device", "apparatus", "spectro", "microscope", "色谱", "质谱"]):
        return "apparatus"
    if any(k in n for k in ["结果", "result", "结论", "outcome", "效应", "phenotype"]):
        return "outcome"
    return "concept"


def nearest_entity(text, ents):
    best, blen = None, 0
    for e in ents:
        if e["name"] and e["name"] in text and len(e["name"]) > blen:
            best, blen = e["name"], len(e["name"])
    return best


def load_sources(case):
    texts = []
    extra = WORK / "source_text.txt"
    if extra.exists():
        texts.append(read_text(extra))
    for p in sorted(INPUT.rglob("*")):
        if p.is_file() and p.name not in {"case.json", "task.md", "config.json"}:
            if p.suffix.lower() in {".txt", ".md", ".csv", ".json", ".yaml", ".yml", ".xml", ".tex", ".tsv"}:
                texts.append("### FILE %s\n%s" % (p.name, read_text(p, 120000)))
    return texts


def merge_spec(facts, spec):
    if not isinstance(spec, dict):
        return facts
    out = dict(facts)
    if spec.get("title"):
        out["title"] = safe_name(spec["title"], 90)
    if isinstance(spec.get("entities"), list) and spec["entities"]:
        ents = []
        for e in spec["entities"]:
            if isinstance(e, str):
                ents.append({"id": "E%d" % (len(ents) + 1), "name": e,
                             "type": infer_type(e), "source": "agent spec"})
            elif isinstance(e, dict) and (e.get("name") or e.get("label")):
                ents.append({"id": "E%d" % (len(ents) + 1),
                             "name": str(e.get("name") or e.get("label")),
                             "type": str(e.get("type") or infer_type(str(e.get("name") or e.get("label")))),
                             "source": str(e.get("source") or "agent spec")})
        if ents:
            out["entities"] = ents[:20]
            out["extractive"] = False
    if isinstance(spec.get("relations"), list) and spec["relations"]:
        rels = []
        for r in spec["relations"]:
            if isinstance(r, dict) and r.get("from") and r.get("to"):
                rels.append({"from": str(r["from"]), "to": str(r["to"]),
                             "type": str(r.get("type") or "related_to"),
                             "source": str(r.get("source") or "agent spec")})
            elif isinstance(r, (list, tuple)) and len(r) >= 2:
                rels.append({"from": str(r[0]), "to": str(r[1]), "type": "related_to", "source": "agent spec"})
        if rels:
            out["relations"] = rels[:30]
    if isinstance(spec.get("data"), list) and spec["data"]:
        vals = []
        for d in spec["data"]:
            if isinstance(d, dict) and d.get("label") is not None and d.get("value") is not None:
                try:
                    vals.append({"label": str(d["label"]), "value": float(d["value"]),
                                 "unit": str(d.get("unit") or ""), "source": str(d.get("source") or "agent spec")})
                except Exception:
                    pass
        if vals:
            out["data"] = vals[:12]
    if isinstance(spec.get("slides"), list) and spec["slides"]:
        slides = []
        for s in spec["slides"]:
            if isinstance(s, dict):
                slides.append({"title": str(s.get("title") or "未命名页"),
                               "bullets": [str(x) for x in (s.get("bullets") or [])][:6],
                               "evidence": str(s.get("evidence") or s.get("source") or "source text"),
                               "note": str(s.get("note") or "")})
        if slides:
            out["slides"] = slides[:20]
    for k in ("slide_count", "audience", "time_limit", "template_notes", "layout"):
        if spec.get(k) is not None:
            out[k] = spec[k]
    return out


# ---------------------------------------------------------------- SVG figure
def svg_figure(facts):
    ents = facts["entities"]
    rels = facts["relations"]
    data = facts["data"][:8]
    title = facts["title"]
    W, H = 1200, 820
    out = []
    out.append('<?xml version="1.0" encoding="UTF-8"?>')
    out.append('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">' % (W, H, W, H))
    out.append('<title>%s</title>' % esc(title))
    out.append('<desc>Source-bound editable scientific figure generated by %s v%s. Every element carries a source note in its title element; see figure_spec.json.</desc>' % (esc(TASK_SLUG), VERSION))
    out.append('<defs><marker id="arrow" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto"><path d="M0,0 L10,4 L0,8 z" fill="#374151"/></marker>'
               '<marker id="arrow-inhibit" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto"><path d="M0,1 L10,1 L10,7 L0,7 z" fill="#B91C1C"/></marker></defs>')
    out.append('<rect x="0" y="0" width="%d" height="%d" fill="#ffffff"/>' % (W, H))
    out.append('<rect x="24" y="22" width="%d" height="56" rx="8" fill="#F3F4F6" stroke="#D1D5DB"/>' % (W - 48))
    out.append('<text x="44" y="60" font-family="DejaVu Sans, Arial, sans-serif" font-size="26" font-weight="bold" fill="#111827">%s</text>' % esc(title[:70]))
    out.append('<text x="%d" y="60" text-anchor="end" font-family="DejaVu Sans, Arial, sans-serif" font-size="14" fill="#6B7280">%s</text>' % (W - 44, esc(MODE)))

    # panel A: source-bound entity / relation diagram
    out.append('<g id="panel-A"><text x="44" y="108" font-size="17" font-weight="bold" fill="#374151">A. %s</text>' % esc(panel_title(facts)))
    n = len(ents)
    cols = 4 if n > 6 else 3
    box_w, box_h = 210, 70
    gap_x, gap_y = 48, 34
    x0, y0 = 70, 145
    pos = {}
    for i, e in enumerate(ents):
        cx = x0 + (i % cols) * (box_w + gap_x)
        cy = y0 + (i // cols) * (box_h + gap_y)
        pos[e["id"]] = (cx, cy)
        color = PALETTE[hash(e["type"]) % len(PALETTE)]
        out.append('<g id="node-%s"><title>%s</title><rect x="%d" y="%d" width="%d" height="%d" rx="10" fill="%s" fill-opacity="0.13" stroke="%s" stroke-width="2"/>'
                   '<text x="%d" y="%d" font-family="DejaVu Sans, Arial, sans-serif" font-size="15" fill="#111827">%s</text>'
                   '<text x="%d" y="%d" font-family="DejaVu Sans, Arial, sans-serif" font-size="11" fill="#6B7280">%s · %s</text></g>'
                   % (esc(e["id"]), esc(e.get("source", "")), cx, cy, box_w, box_h, color, color,
                      cx + 12, cy + 29, esc(e["name"][:26]), cx + 12, cy + 52,
                      esc(e["type"]), esc(e["id"])))
    name2id = {e["name"]: e["id"] for e in ents}
    for i, r in enumerate(rels):
        a = pos.get(name2id.get(r["from"])) or pos.get(name2id.get(r.get("from")))
        b = pos.get(name2id.get(r["to"]))
        if not a or not b:
            continue
        x1, y1 = a[0] + box_w, a[1] + box_h / 2
        x2, y2 = b[0] - 6, b[1] + box_h / 2
        if x2 < x1:
            x1, y1 = a[0] + box_w / 2, a[1] + box_h
            x2, y2 = b[0] + box_w / 2, b[1] - 4
        inhibit = any(k in r["type"].lower() for k in ("inhibit", "抑制", "block"))
        out.append('<g id="rel-%d"><title>%s</title><line x1="%d" y1="%d" x2="%d" y2="%d" stroke="%s" stroke-width="2" marker-end="url(#%s)"/>'
                   '<text x="%d" y="%d" font-size="11" fill="#4B5563">%s</text></g>'
                   % (i + 1, esc(r.get("source", "")), x1, y1, x2, y2,
                      "#B91C1C" if inhibit else "#374151", "arrow-inhibit" if inhibit else "arrow",
                      (x1 + x2) / 2 - 20, (y1 + y2) / 2 - 6, esc(r["type"][:18])))
    out.append('</g>')

    # panel B: data mapping chart
    out.append('<g id="panel-B"><text x="44" y="%d" font-size="17" font-weight="bold" fill="#374151">B. 数据映射 / Data mapping</text>' % (470))
    chart_x, chart_y, chart_w, chart_h = 70, 495, 640, 230
    out.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#9CA3AF"/>' % (chart_x, chart_y + chart_h, chart_x + chart_w, chart_y + chart_h))
    maxv = max([d["value"] for d in data] + [1e-9])
    bw = min(62, chart_w / max(1, len(data)) * 0.62)
    for i, d in enumerate(data):
        step = chart_w / max(1, len(data))
        bh = max(2, (d["value"] / maxv) * (chart_h - 42))
        bx = chart_x + i * step + (step - bw) / 2
        by = chart_y + chart_h - bh
        color = PALETTE[i % len(PALETTE)]
        out.append('<g id="bar-%d"><title>%s</title><rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s"/>'
                   '<text x="%.1f" y="%.1f" text-anchor="middle" font-size="12" fill="#374151">%s</text>'
                   '<text x="%.1f" y="%.1f" text-anchor="middle" font-size="11" fill="#6B7280">%s</text></g>'
                   % (i + 1, esc(d.get("source", "")), bx, by, bw, bh, color,
                      bx + bw / 2, by - 6, esc(("%g" % d["value"]) + d.get("unit", "")),
                      bx + bw / 2, chart_y + chart_h + 18, esc(d["label"][:12])))

    # panel C: legend + provenance
    out.append('<g id="panel-C"><text x="760" y="%d" font-size="17" font-weight="bold" fill="#374151">C. 图例与来源</text>' % 470)
    for i, typ in enumerate(sorted(set(e["type"] for e in ents))[:6]):
        out.append('<rect x="770" y="%d" width="16" height="16" rx="3" fill="%s" fill-opacity="0.35" stroke="%s"/>' % (495 + i * 30, PALETTE[hash(typ) % len(PALETTE)], PALETTE[hash(typ) % len(PALETTE)]))
        out.append('<text x="796" y="%d" font-size="13" fill="#374151">%s</text>' % (507 + i * 30, esc(typ)))
    y = 700
    out.append('<text x="770" y="%d" font-size="12" fill="#6B7280">来源 / provenance (可核验):</text>' % y)
    for e in ents[:4]:
        y += 18
        out.append('<text x="770" y="%d" font-size="11" fill="#4B5563">%s: %s</text>' % (y, esc(e["id"]), esc(str(e.get("source", ""))[:42])))
    out.append('<text x="44" y="%d" font-size="11" fill="#9CA3AF">Generated by %s v%s · editable text + vector shapes · all claims source-bound</text>' % (H - 18, esc(TASK_SLUG), VERSION))
    out.append('</svg>')
    return "\n".join(out)


def panel_title(facts):
    return {"schematic": "实体与关系 / Entities & relations",
            "source_value_chart": "来源数值图 / Source values",
            "biological_pathway": "机制通路 / Mechanism pathway",
            "apparatus_route": "装置与技术路线 / Apparatus & route",
            "graphical_abstract": "图形摘要模块 / Graphical modules"}.get(MODE, "实体与关系")


# ---------------------------------------------------------------- PPTX
def pptx_build(facts, path):
    slides = facts.get("slides") or derive_slides(facts)
    pres_rel = []
    files = {}

    ctypes = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
              '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
              '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
              '<Default Extension="xml" ContentType="application/xml"/>',
              '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>',
              '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>',
              '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>',
              '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>',
              '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>']
    for i in range(1, len(slides) + 1):
        ctypes.append('<Override PartName="/ppt/slides/slide%d.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>' % i)
    ctypes.append('</Types>')
    files["[Content_Types].xml"] = "".join(ctypes)

    files["_rels/.rels"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
        '</Relationships>')

    sld_ids = "".join('<p:sldId id="%d" r:id="rId%d"/>' % (255 + i, i + 1) for i in range(len(slides)))
    files["ppt/presentation.xml"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rIdM1"/></p:sldMasterIdLst>'
        '<p:sldIdLst>%s</p:sldIdLst><p:sldSz cx="12192000" cy="6858000" type="screen16x9"/>'
        '<p:notesSz cx="6858000" cy="9144000"/></p:presentation>' % sld_ids)

    rels = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
            '<Relationship Id="rIdM1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>']
    for i in range(1, len(slides) + 1):
        rels.append('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide%d.xml"/>' % (i, i))
    rels.append('</Relationships>')
    files["ppt/_rels/presentation.xml.rels"] = "".join(rels)

    files["ppt/slideMasters/slideMaster1.xml"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        '</p:spTree></p:cSld><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
        '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rIdL1"/></p:sldLayoutIdLst>'
        '<p:txStyles><p:titleStyle/><p:bodyStyle/><p:otherStyle/></p:txStyles></p:sldMaster>')
    files["ppt/slideMasters/_rels/slideMaster1.xml.rels"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rIdL1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
        '</Relationships>')
    files["ppt/slideLayouts/slideLayout1.xml"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank" preserve="1">'
        '<p:cSld name="Blank"><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        '</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>')
    files["ppt/slideLayouts/_rels/slideLayout1.xml.rels"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rIdM1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
        '</Relationships>')

    for i, s in enumerate(slides, 1):
        files["ppt/slides/slide%d.xml" % i] = slide_xml(s, i, len(slides))
        files["ppt/slides/_rels/slide%d.xml.rels" % i] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
            '</Relationships>')

    files["docProps/core.xml"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><dc:title>%s</dc:title>'
        '<dc:creator>agentic-science-skills</dc:creator><cp:revision>1</cp:revision></cp:coreProperties>' % esc(facts["title"]))
    files["docProps/app.xml"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        '<Application>agentic-science-skills p2 engine</Application><Slides>%d</Slides></Properties>' % len(slides))

    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return slides


def textbox(id_, name, x, y, cx, cy, lines, size=2400, color="111827", bold=False, fill=None):
    body = "".join('<a:p><a:r><a:rPr lang="zh-CN" sz="%d" b="%d" dirty="0"><a:solidFill><a:srgbClr val="%s"/></a:solidFill><a:latin typeface="Arial"/></a:rPr><a:t>%s</a:t></a:r></a:p>'
                   % (size, 1 if bold else 0, color, esc(l)) for l in lines)
    sppr = '<a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>' % (x, y, cx, cy)
    if fill:
        sppr += '<a:solidFill><a:srgbClr val="%s"/></a:solidFill>' % fill
    else:
        sppr += '<a:noFill/>'
    return ('<p:sp><p:nvSpPr><p:cNvPr id="%d" name="%s"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            '<p:spPr>%s</p:spPr><p:txBody><a:bodyPr wrap="square" lIns="91440" tIns="45720" rIns="91440" bIns="45720"/>'
            '<a:lstStyle/>%s</p:txBody></p:sp>' % (id_, esc(name), sppr, body))


def slide_xml(s, idx, total):
    shapes = [textbox(2, "title", 685800, 457200, 10800000, 900000,
                      [s["title"]], size=3200, bold=True, color="1F2937")]
    bullets = s["bullets"] or ["（来源未给出可复述要点；保留此页以供人工补全）"]
    shapes.append(textbox(3, "bullets", 900000, 1600000, 10200000, 3300000,
                          ["• " + b for b in bullets], size=2100, color="374151"))
    shapes.append(textbox(4, "evidence", 900000, 5250000, 10200000, 700000,
                          ["证据来源: " + s["evidence"]], size=1300, color="6B7280"))
    if s.get("note"):
        shapes.append(textbox(5, "speaker-note", 900000, 5950000, 10200000, 500000,
                              ["讲解备注: " + s["note"]], size=1200, color="9CA3AF"))
    shapes.append(textbox(6, "footer", 900000, 6500000, 10200000, 250000,
                          ["%d / %d · %s · v%s" % (idx, total, TASK_SLUG, VERSION)],
                          size=1100, color="9CA3AF"))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        '%s</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>' % "".join(shapes))


def derive_slides(facts):
    ents = facts["entities"]
    data = facts["data"]
    n = int(facts.get("slide_count") or 0)
    if not n:
        n = 7
    n = max(4, min(n, 20))
    base = [
        {"title": facts["title"], "bullets": ["汇报主题与范围", "依据来源材料逐页给出证据"],
         "evidence": "case.json / task.md", "note": "开场：说明主线与材料范围"},
        {"title": "研究问题与背景", "bullets": [e["name"] for e in ents[:3]] or ["来源未给出明确问题"],
         "evidence": "source text: " + ents[0]["source"] if ents else "not_reported", "note": "不要超出来源材料"},
        {"title": "方法 / 路线", "bullets": [("%s → %s (%s)" % (r["from"], r["to"], r["type"])) for r in facts["relations"][:4]] or ["来源未报告具体路线"],
         "evidence": "case relations", "note": "按来源顺序讲，不改写方向"},
    ]
    if data and any(d["value"] for d in data):
        base.append({"title": "结果与证据", "bullets": ["%s: %g%s" % (d["label"], d["value"], d.get("unit", "")) for d in data[:5]],
                     "evidence": "; ".join(d.get("source", "") for d in data[:3]), "note": "数值与单位照来源读，不换算"})
    while len(base) < n - 2:
        k = len(base)
        base.append({"title": "证据与讨论 %d" % (k - 2),
                     "bullets": [e["name"] for e in ents[k:k + 3]] or ["来源未给出更多要点"],
                     "evidence": "source text", "note": "仅复述来源，不确定处明示"})
    base.append({"title": "结论与边界", "bullets": ["结论仅覆盖来源材料已给出的证据", "未报告项在备注中列为不确定性"],
                 "evidence": "source text", "note": "收束主线，说明限制"})
    base.append({"title": "备份 / 来源索引", "bullets": [e["id"] + ": " + e["name"] for e in ents[:6]],
                 "evidence": "figure_spec.json / source_text.txt", "note": "答辩备用页"})
    return base[:n]


# ---------------------------------------------------------------- render
def try_render(src, stem):
    renders = []
    cmds = []
    if src.suffix.lower() == ".svg":
        cmds = [
            ("png", ["rsvg-convert", "-o", str(src.with_suffix(".png")), str(src)]),
            ("png", ["inkscape", str(src), "--export-type=png", "--export-filename=" + str(src.with_suffix(".png"))]),
            ("pdf", ["inkscape", str(src), "--export-type=pdf", "--export-filename=" + str(src.with_suffix(".pdf"))]),
        ]
    else:
        cmds = [
            ("pdf", ["libreoffice", "--headless", "--convert-to", "pdf", "--outdir", str(src.parent), str(src)]),
            ("pdf", ["soffice", "--headless", "--convert-to", "pdf", "--outdir", str(src.parent), str(src)]),
        ]
    for typ, cmd in cmds:
        try:
            import subprocess
            r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)
            target = src.with_suffix(".png" if typ == "png" else ".pdf")
            if r.returncode == 0 and target.exists() and target.stat().st_size > 200:
                renders.append({"type": typ, "path": target.name, "renderer": cmd[0]})
                break
        except Exception:
            pass
    # Always emit an inspectable vector/HTML preview.
    if src.suffix.lower() == ".svg":
        (src.parent / (stem + ".preview.svg")).write_bytes(src.read_bytes())
    return renders


def minimal_pdf(lines, path, width=842, height=595):
    """Pure-python PDF preview with ASCII-safe text (CJK replaced by [..])."""
    def safe(s):
        return "".join(ch if 32 <= ord(ch) < 127 else "?" for ch in str(s))
    content = ["BT", "/F1 16 Tf", "50 %d Td" % (height - 60)]
    for i, line in enumerate(lines[:40]):
        content.append("(%s) Tj" % safe(line)[:110])
        content.append("0 -22 Td")
    content.append("ET")
    stream = "\n".join(content).encode("latin-1", "replace")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        ("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>" % (width, height)).encode(),
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += ("%d 0 obj\n" % i).encode() + o + b"\nendobj\n"
    xref = len(out)
    out += ("xref\n0 %d\n" % (len(objs) + 1)).encode() + b"0000000000 65535 f \n"
    for off in offs:
        out += ("%010d 00000 n \n" % off).encode()
    out += ("trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)).encode()
    path.write_bytes(bytes(out))


# ---------------------------------------------------------------- verification
def verify(facts, artifacts, result):
    issues = []
    if not facts.get("entities"):
        issues.append("no_entities")
    if not facts.get("relations"):
        issues.append("no_relations")
    unsourced = [e["name"] for e in facts["entities"] if not e.get("source")]
    if unsourced:
        issues.append("unsourced_entities:" + ",".join(unsourced[:3]))
    for name in artifacts:
        p = OUTPUT / name
        if not p.exists() or p.stat().st_size < 100:
            issues.append("missing_or_empty:" + name)
    if not result.get("case_id"):
        issues.append("missing_case_id")
    return {"passed": not issues, "issues": issues,
            "entity_count": len(facts["entities"]), "relation_count": len(facts["relations"]),
            "data_count": len(facts["data"])}


# ---------------------------------------------------------------- main
def run_stage_all():
    WORK.mkdir(parents=True, exist_ok=True)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    case = json_load(CASE, {}) or {}
    task_text = read_text(TASK_MD)
    sources = load_sources(case)
    facts = extract_facts(case, task_text, sources)
    spec = json_load(SPEC, {})
    facts = merge_spec(facts, spec)
    json_dump(WORK / "facts.json", facts)

    artifacts = []
    if MODE in DRAW_MODES:
        src = OUTPUT / "figure.svg"
        src.write_text(svg_figure(facts), encoding="utf-8")
        artifacts.append("figure.svg")
        renders = try_render(src, "figure")
        artifacts += [r["path"] for r in renders]
        if not any(r["type"] == "pdf" for r in renders):
            minimal_pdf([facts["title"], "Panel A: entities and relations",
                         "Panel B: data mapping", "Panel C: provenance",
                         "Full editable vector figure: figure.svg"], OUTPUT / "figure_preview.pdf")
            artifacts.append("figure_preview.pdf")
        editable = "figure.svg"
    else:
        src = OUTPUT / "presentation.pptx"
        slides = pptx_build(facts, src)
        artifacts.append("presentation.pptx")
        renders = try_render(src, "presentation")
        artifacts += [r["path"] for r in renders]
        if not any(r["type"] == "pdf" for r in renders):
            lines = [facts["title"]] + ["%d. %s" % (i, s["title"]) for i, s in enumerate(slides, 1)]
            minimal_pdf(lines, OUTPUT / "presentation_preview.pdf")
            artifacts.append("presentation_preview.pdf")
        editable = "presentation.pptx"
        json_dump(OUTPUT / "slides.json", slides)
        artifacts.append("slides.json")

    evidence = []
    for e in facts["entities"][:12]:
        evidence.append({"element": e["name"], "kind": "entity", "source": e.get("source") or "not_reported",
                         "anchor": e["id"], "uncertain": bool(facts.get("extractive"))})
    for r in facts["relations"][:12]:
        evidence.append({"element": "%s -> %s" % (r["from"], r["to"]), "kind": "relation",
                         "source": r.get("source") or "not_reported", "anchor": r["type"],
                         "uncertain": bool(facts.get("extractive"))})
    for d in facts["data"][:8]:
        evidence.append({"element": "%s=%g%s" % (d["label"], d["value"], d.get("unit", "")),
                         "kind": "data", "source": d.get("source") or "not_reported",
                         "anchor": "data", "uncertain": bool(facts.get("extractive"))})
    json_dump(OUTPUT / "figure_spec.json" if MODE in DRAW_MODES else OUTPUT / "evidence_map.json", evidence)
    artifacts.append("figure_spec.json" if MODE in DRAW_MODES else "evidence_map.json")

    contract = case.get("output_contract")
    result = {}
    if isinstance(contract, dict):
        for k, v in contract.items():
            result[str(k)] = v
    elif isinstance(contract, list):
        for k in contract:
            result[str(k)] = None
    result.update({
        "case_id": case.get("case_id") or case.get("id") or case.get("caseId") or "not_reported",
        "task_slug": TASK_SLUG,
        "workorder": MODE,
        "engine_version": VERSION,
        "status": "success",
        "status_reasons": [],
        "title": facts["title"],
        "editable_source": editable,
        "artifacts": artifacts,
        "entities": facts["entities"],
        "relations": facts["relations"],
        "data": facts["data"],
        "slides": facts.get("slides") if MODE not in DRAW_MODES else None,
        "evidence_map": evidence,
        "source_files": [str(p.relative_to(INPUT)) for p in INPUT.rglob("*")
                         if p.is_file() and p.name not in {"case.json", "task.md", "config.json"}][:50],
        "uncertainty": (["Extractive fallback used: agent spec not supplied or incomplete; "
                         "verify entity/relation semantics manually."] if facts.get("extractive") else []),
        "changes_log": [{"step": "extract", "detail": "read case.json + task.md + supplied materials"},
                        {"step": "build", "detail": "generated editable " + editable},
                        {"step": "render", "detail": "best-effort preview with available renderers"}],
        "verification": {},
    })
    result["verification"] = verify(facts, artifacts, result)
    if not result["verification"]["passed"]:
        result["status"] = "partial"
        result["status_reasons"] = result["verification"]["issues"][:5]
    json_dump(OUTPUT / "result.json", result)
    log("mode=%s entities=%d relations=%d data=%d artifacts=%s status=%s" %
        (MODE, len(facts["entities"]), len(facts["relations"]), len(facts["data"]),
         ",".join(artifacts), result["status"]))
    return result


def run_audit():
    result = json_load(OUTPUT / "result.json", {}) or {}
    issues = []
    required = ["result.json"]
    for f in required:
        if not (OUTPUT / f).exists():
            issues.append("missing:" + f)
    editable = result.get("editable_source")
    if editable and not (OUTPUT / editable).exists():
        issues.append("missing_editable:" + editable)
    for name in result.get("artifacts", []):
        p = OUTPUT / name
        if not p.exists() or p.stat().st_size < 50:
            issues.append("bad_artifact:" + name)
    if editable and editable.endswith(".pptx"):
        try:
            with zipfile.ZipFile(OUTPUT / editable) as z:
                bad = z.testzip()
                if bad or "ppt/presentation.xml" not in z.namelist():
                    issues.append("invalid_pptx")
        except Exception:
            issues.append("invalid_pptx")
    if editable and editable.endswith(".svg"):
        text = read_text(OUTPUT / editable)
        if "<svg" not in text or "</svg>" not in text:
            issues.append("invalid_svg")
    emap = result.get("evidence_map") or []
    if not emap:
        issues.append("empty_evidence_map")
    if not result.get("case_id"):
        issues.append("missing_case_id")
    report = {"passed": not issues, "issues": issues,
              "checked": len(result.get("artifacts", []))}
    json_dump(WORK / "audit_report.json", report)
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["passed"] else 1


def main():
    stage = sys.argv[1] if len(sys.argv) > 1 else "all"
    if stage == "all":
        try:
            run_stage_all()
        except Exception as e:
            WORK.mkdir(parents=True, exist_ok=True)
            OUTPUT.mkdir(parents=True, exist_ok=True)
            case = json_load(CASE, {}) or {}
            json_dump(OUTPUT / "result.json", {
                "case_id": case.get("case_id") or case.get("id") or "not_reported",
                "status": "cannot_determine", "status_reasons": [repr(e)],
                "error_trace": traceback.format_exc()[-4000:], "artifacts": [],
                "editable_source": None, "evidence_map": [], "uncertainty": [repr(e)]})
            log("FAILED", repr(e))
            return 1
        return 0
    if stage == "audit":
        return run_audit()
    log("unknown stage", stage)
    return 2


if __name__ == "__main__":
    sys.exit(main())
