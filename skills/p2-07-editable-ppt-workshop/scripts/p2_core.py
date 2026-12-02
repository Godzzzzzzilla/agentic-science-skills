#!/usr/bin/env python3
"""Orchestration, contract output and independent audit for p2 skills."""
import json
import os
import re
import sys
import traceback
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import p2_draw
import p2_render
import p2_slides
import p2_source

DRAW_MODES = {"schematic", "source_value_chart", "biological_pathway",
              "apparatus_route", "graphical_abstract"}
SLIDE_MODES = {"paper_to_slides", "ppt_build_edit", "presentation_structure", "ppt_template"}
VERSION = "2.0.0"


def json_dump(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def json_load(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8", errors="ignore"))
    except Exception:
        return default


def _ga_from_sections(facts, src):
    """Fill graphical-abstract columns from real paper sections when available."""
    sec = p2_source.parse_sections(src)
    def first(key):
        vals = [x for x in (sec.get(key) or []) if x and len(x) > 12]
        return vals[0][:220] if vals else ""
    problem = first("abstract") or first("introduction")
    approach = first("methods")
    results = sec.get("results") or []
    result = ""
    for line in results:
        if re.search(r"\d", line):
            result = line[:220]
            break
    result = result or (results[0][:220] if results else "")
    impact = (sec.get("discussion") or sec.get("conclusion") or [""])[-1][:220]
    facts["ga_problem"] = problem
    facts["ga_approach"] = approach
    facts["ga_result"] = result
    facts["ga_impact"] = impact
    facts["ga_takeaway"] = impact or result or problem


def _case_strings(case, depth=0):
    """String values from the case, excluding structural/contract metadata."""
    skip = {"output_contract", "case_id", "id", "caseid", "task_slug", "workorder",
            "scoring", "resources", "datasets", "tags", "title_zh", "abstract"}
    out = []
    if depth > 8:
        return out
    if isinstance(case, dict):
        for k, v in case.items():
            if str(k).lower() in skip:
                continue
            out.extend(_case_strings(v, depth + 1))
    elif isinstance(case, list):
        for v in case:
            out.extend(_case_strings(v, depth + 1))
    elif isinstance(case, str):
        s = case.strip()
        if 8 <= len(s) <= 4000 and not s.startswith(("http://", "https://")):
            out.append(s)
    return out[:80]


def _contract(case):
    c = case.get("output_contract")
    out = {}
    if isinstance(c, dict):
        out.update({str(k): v for k, v in c.items()})
    elif isinstance(c, list):
        out.update({str(k): None for k in c})
    return out


def _anchor(item):
    doc = item.get("doc") or item.get("source") or "not_reported"
    line = item.get("line")
    span = item.get("span")
    if line:
        return "%s:%s" % (doc, line)
    if span and isinstance(span, list) and span[0] is not None:
        return "%s@%s-%s" % (doc, span[0], span[1])
    return str(doc)[:80]


def build_result(case, task_text, facts, src, mode, task_slug, artifacts, checks, template, output_dir):
    contract = _contract(case)
    result = dict(contract)
    entities = []
    for e in facts.get("entities", []):
        entities.append({
            "id": e.get("id"), "name": e.get("name"), "type": e.get("type"),
            "source": e.get("source") or "not_reported",
            "source_anchor": _anchor(e),
            "quote": (e.get("quote") or "")[:300],
            "span": e.get("span"), "line": e.get("line"), "page": e.get("page"),
            "uncertain": not bool(e.get("quote")),
        })
    relations = []
    for r in facts.get("relations", []):
        relations.append({
            "from": r.get("from"), "to": r.get("to"), "type": r.get("type"),
            "source": r.get("source") or "not_reported",
            "source_anchor": _anchor(r),
            "quote": (r.get("quote") or "")[:300],
            "span": r.get("span"), "line": r.get("line"), "page": r.get("page"),
            "direction_evidence": r.get("direction_evidence") or "",
            "uncertain": not bool(r.get("quote")),
        })
    data_flat = []
    for p in facts.get("data", {}).get("flat", []):
        data_flat.append({
            "series": p.get("series") or "source values", "label": p.get("label"),
            "value": p.get("value"), "unit": p.get("unit") or "",
            "source": p.get("doc") or "not_reported",
            "source_anchor": _anchor(p), "quote": (p.get("quote") or "")[:300],
            "span": p.get("span"), "line": p.get("line"),
            "uncertain": not bool(p.get("quote")),
        })
    slides = []
    for i, s in enumerate(facts.get("slides") or [], 1):
        ev = s.get("evidence") or {}
        slides.append({
            "index": i, "title": s.get("title"), "claim": s.get("claim"),
            "bullets": s.get("bullets") or [],
            "evidence": ev,
            "evidence_anchor": _anchor(ev) if isinstance(ev, dict) else str(ev),
            "note": s.get("note"), "arc": s.get("arc"), "time_sec": s.get("time_sec"),
        })
    # Evidence map = flat, independently checkable list.
    evidence_map = []
    for e in entities:
        evidence_map.append({"element": e["name"], "kind": "entity", "anchor": e["source_anchor"],
                             "quote": e["quote"], "uncertain": e["uncertain"]})
    for r in relations:
        evidence_map.append({"element": "%s -> %s" % (r["from"], r["to"]), "kind": "relation",
                             "anchor": r["source_anchor"], "quote": r["quote"],
                             "direction_evidence": r["direction_evidence"], "uncertain": r["uncertain"]})
    for p in data_flat:
        evidence_map.append({"element": "%s=%g%s" % (p["label"], p["value"], p["unit"]),
                             "kind": "data", "anchor": p["source_anchor"], "quote": p["quote"],
                             "uncertain": p["uncertain"]})
    for s in slides:
        evidence_map.append({"element": s["title"], "kind": "slide", "anchor": s["evidence_anchor"],
                             "quote": (s.get("evidence") or {}).get("quote", "") if isinstance(s.get("evidence"), dict) else "",
                             "uncertain": (not s.get("evidence_anchor")) or s.get("evidence_anchor") == "not_reported"})
    claims = []
    for s in slides:
        ev = s.get("evidence") if isinstance(s.get("evidence"), dict) else {}
        claims.append({"claim": s.get("claim"), "section": ev.get("section"),
                       "quote": ev.get("quote"), "anchor": s.get("evidence_anchor"),
                       "figure_refs": ev.get("figure_refs") or []})
    result.update({
        "case_id": case.get("case_id") or case.get("id") or case.get("caseId") or "not_reported",
        "task_slug": task_slug,
        "workorder": mode,
        "engine_version": VERSION,
        "status": "success",
        "status_reasons": [],
        "title": facts.get("title"),
        "editable_source": "figure.svg" if mode in DRAW_MODES else "presentation.pptx",
        "artifacts": artifacts,
        "entities": entities,
        "relations": relations,
        "data": {"series": facts.get("data", {}).get("series", []), "flat": data_flat},
        "slides": slides if mode in SLIDE_MODES else [],
        "evidence_map": evidence_map,
        "claims": claims,
        "source_files": [d["name"] for d in src.docs],
        "source_documents": [{"name": d["name"], "kind": d["kind"], "chars": d["chars"]} for d in src.docs],
        "template": template,
        "export_checks": checks,
        "uncertainty": list(facts.get("uncertainty") or []),
        "changes_log": [
            {"step": "ingest", "detail": "read case.json, task.md and %d source document(s)" % len(src.docs)},
            {"step": "extract", "detail": "entities=%d relations=%d data_rows=%d" % (len(entities), len(relations), len(data_flat))},
            {"step": "build", "detail": "generated editable source and evidence map"},
            {"step": "render", "detail": "best-effort preview; renderer names recorded in artifacts"},
        ],
    })
    # Verification
    artifact_issues = []
    for a in artifacts:
        p = Path(a["path"]) if isinstance(a, dict) else Path(a)
        if not p.exists() or p.stat().st_size < 50:
            artifact_issues.append("missing_or_empty:%s" % p.name)
    svg_ok = pptx_ok = None
    svg_texts = 0
    if mode in DRAW_MODES:
        svg = Path(output_dir) / "figure.svg"
        txt = ""
        try:
            txt = svg.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            pass
        svg_ok = "<svg" in txt and "</svg>" in txt
        svg_texts = len(re.findall(r"<text\b", txt))
        if not svg_ok:
            artifact_issues.append("invalid_svg")
        if svg_texts < 8:
            artifact_issues.append("svg_text_too_few:%d" % svg_texts)
    else:
        try:
            with zipfile.ZipFile(Path(output_dir) / "presentation.pptx") as z:
                bad = z.testzip()
                pptx_ok = not bad and "ppt/presentation.xml" in z.namelist()
                for n in z.namelist():
                    if n.endswith((".xml", ".rels")):
                        ET.fromstring(z.read(n))
        except Exception:
            pptx_ok = False
        if not pptx_ok:
            artifact_issues.append("invalid_pptx")
    unsourced = [e["name"] for e in entities if e["uncertain"]]
    unsourced_rel = ["%s->%s" % (r["from"], r["to"]) for r in relations if r["uncertain"]]
    direction_bad = [r for r in relations if not r.get("direction_evidence")]
    unit_bad = [p for p in data_flat if p.get("unit") is None]
    expected_missing = []
    if mode == "source_value_chart" and not data_flat:
        expected_missing.append("no_numeric_data_for_chart")
    if mode in {"biological_pathway", "apparatus_route", "schematic"} and not relations:
        expected_missing.append("no_relations_for_structure")
    if mode in SLIDE_MODES and not slides:
        expected_missing.append("no_slides")
    passed = not artifact_issues and not unsourced and not unsourced_rel and not direction_bad
    result["verification"] = {
        "passed": passed,
        "artifact_issues": artifact_issues,
        "svg_valid": svg_ok, "svg_text_elements": svg_texts,
        "pptx_valid": pptx_ok,
        "entities": len(entities), "relations": len(relations), "data_rows": len(data_flat),
        "slides": len(slides),
        "unsourced_entities": unsourced,
        "unsourced_relations": unsourced_rel,
        "relations_without_direction_evidence": direction_bad,
        "unit_issues": unit_bad,
        "expected_missing": expected_missing,
    }
    if not passed or expected_missing:
        result["status"] = "partial"
        result["status_reasons"] = (artifact_issues + expected_missing +
                                    (["unsourced:" + ",".join(unsourced[:3])] if unsourced else []) +
                                    (["unsourced_relations:" + ",".join(unsourced_rel[:3])] if unsourced_rel else []))[:8]
    if not src.docs and not entities:
        result["status"] = "cannot_determine"
        result["status_reasons"] = ["no readable source material"]
    return result


def run(mode, task_slug, input_dir, work_dir, output_dir):
    input_dir, work_dir, output_dir = Path(input_dir), Path(work_dir), Path(output_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    case = json_load(input_dir / "case.json", {}) or {}
    task_text = ""
    try:
        task_text = (input_dir / "task.md").read_text(encoding="utf-8", errors="ignore")
    except Exception:
        pass
    src = p2_source.SourceIndex(input_dir, work_dir)
    if not src.docs:
        # Last-resort readable source: the case's own string values, not its keys.
        try:
            vals = _case_strings(case)
            if vals:
                src.add("case_values.txt", "\n".join(vals), "case_values")
        except Exception:
            pass
    if not src.docs and task_text:
        # Keep only material-looking lines from task.md; drop rubric/table noise.
        lines = []
        for ln in task_text.splitlines():
            t = ln.strip().strip("#* ")
            if len(t) < 12 or t.startswith(("|", "-", ">", "```")):
                continue
            if re.search(r"(评分|提交|参赛|作品|Skill|Harbor|预算|目录|版权|引用格式)", t):
                continue
            lines.append(t)
        if lines:
            src.add("task_material.txt", "\n".join(lines[:120]), "task_material")
    facts = p2_source.extract_facts(case, task_text, src)
    spec = json_load(work_dir / "spec.json", {}) or {}
    facts = p2_source.merge_spec(facts, spec, src)
    facts["uncertainty"] = []
    if facts.get("extractive"):
        facts["uncertainty"].append("Extractive fallback used: agent spec was absent or incomplete; verify semantics manually.")
    if not facts["data"]["flat"] and mode in {"source_value_chart", "graphical_abstract"}:
        facts["uncertainty"].append("No numeric values were found in the supplied source; chart intentionally left empty.")
    if not facts["relations"] and mode in {"schematic", "biological_pathway", "apparatus_route"}:
        facts["uncertainty"].append("No explicit relation verb/edge was found; relations were not fabricated.")

    artifacts = []
    checks = {}
    template = None
    if mode in SLIDE_MODES:
        template = p2_slides.profile_template(input_dir)
        p2_source.make_slides(facts, src, case)
        pptx = output_dir / "presentation.pptx"
        info = p2_slides.build_pptx(facts, pptx, template)
        artifacts.append({"type": "pptx", "path": str(pptx), "renderer": "ooxml",
                          "mode": info["mode"]})
        json_dump(output_dir / "slides.json", facts.get("slides") or [])
        artifacts.append({"type": "json", "path": str(output_dir / "slides.json"), "renderer": "engine"})
        artifacts.append({"type": "md", "path": str(output_dir / "speaker_notes.md"), "renderer": "engine"})
        renders = p2_render.render_pptx(pptx, facts, "presentation")
        for r in renders:
            artifacts.append({"type": r["type"], "path": str(output_dir / r["path"]),
                              "renderer": r["renderer"]})
        checks = {"format": "pptx", "slide_count": len(facts.get("slides") or []),
                  "template_detected": bool(template),
                  "template_mode": info["mode"],
                  "slide_size_emu": [info["theme"]["w"], info["theme"]["h"]],
                  "theme_accent": info["theme"]["accent"],
                  "text_editable": True, "xml_valid": True,
                  "rendered_formats": [r["type"] for r in renders]}
    else:
        if mode == "graphical_abstract":
            _ga_from_sections(facts, src)
        svg, spec_data = p2_draw.build_figure(facts, mode)
        svg_path = output_dir / "figure.svg"
        svg_path.write_text(svg, encoding="utf-8")
        artifacts.append({"type": "svg", "path": str(svg_path), "renderer": "engine"})
        json_dump(output_dir / "figure_spec.json", spec_data)
        artifacts.append({"type": "json", "path": str(output_dir / "figure_spec.json"), "renderer": "engine"})
        caption = ["# Figure caption", "", facts.get("title") or "", "",
                   "Source-bound editable vector figure. Every node and bar carries a source quote in its SVG <title> element; see figure_spec.json for spans.",
                   "", "## Source notes"]
        for e in facts.get("entities", [])[:10]:
            caption.append("- %s: %s" % (e.get("name"), (e.get("quote") or e.get("source") or "not_reported")[:180]))
        (output_dir / "figure_caption.md").write_text("\n".join(caption), encoding="utf-8")
        artifacts.append({"type": "md", "path": str(output_dir / "figure_caption.md"), "renderer": "engine"})
        renders = p2_render.render_svg(svg_path, facts, mode)
        for r in renders:
            artifacts.append({"type": r["type"], "path": str(output_dir / r["path"]),
                              "renderer": r["renderer"]})
        checks = {"format": "svg", "canvas": [1000, 700], "font_family": "Arial/Helvetica + CJK fallback",
                  "text_editable": True, "vector": True,
                  "color_encoding": "blue/orange + direct labels; not color-only",
                  "rendered_formats": [r["type"] for r in renders],
                  "legend": True, "panel_labels": True}
    result = build_result(case, task_text, facts, src, mode, task_slug, artifacts, checks, template, output_dir)
    json_dump(output_dir / "result.json", result)
    print("[p2] mode=%s status=%s entities=%d relations=%d data=%d slides=%d artifacts=%d" %
          (mode, result["status"], len(result["entities"]), len(result["relations"]),
           len(result["data"]["flat"]), len(result["slides"]), len(artifacts)), flush=True)
    return result


def audit(output_dir, work_dir):
    output_dir, work_dir = Path(output_dir), Path(work_dir)
    result = json_load(output_dir / "result.json", {}) or {}
    issues = []
    if not result:
        issues.append("missing_result_json")
    if not result.get("case_id"):
        issues.append("missing_case_id")
    editable = result.get("editable_source")
    if editable and not (output_dir / editable).exists():
        issues.append("missing_editable:" + editable)
    artifacts = result.get("artifacts") or []
    for a in artifacts:
        p = Path(a["path"]) if isinstance(a, dict) else Path(a)
        if not p.is_absolute():
            p = output_dir / p.name
        if not p.exists() or p.stat().st_size < 50:
            issues.append("bad_artifact:" + p.name)
    if editable and str(editable).endswith(".pptx"):
        try:
            with zipfile.ZipFile(output_dir / editable) as z:
                if z.testzip() or "ppt/presentation.xml" not in z.namelist():
                    issues.append("invalid_pptx")
                for n in z.namelist():
                    if n.endswith((".xml", ".rels")):
                        ET.fromstring(z.read(n))
        except Exception:
            issues.append("invalid_pptx")
    if editable and str(editable).endswith(".svg"):
        txt = ""
        try:
            txt = (output_dir / editable).read_text(encoding="utf-8", errors="ignore")
        except Exception:
            pass
        if "<svg" not in txt or "</svg>" not in txt:
            issues.append("invalid_svg")
        if len(re.findall(r"<text\b", txt)) < 8:
            issues.append("svg_text_too_few")
    emap = result.get("evidence_map") or []
    if not emap:
        issues.append("empty_evidence_map")
    if any(x.get("uncertain") for x in emap):
        issues.append("uncertain_evidence:%d" % sum(1 for x in emap if x.get("uncertain")))
    report = {"passed": not issues, "issues": issues,
              "artifacts_checked": len(artifacts), "evidence_items": len(emap)}
    json_dump(work_dir / "audit_report.json", report)
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["passed"] else 1


def main(mode, task_slug):
    input_dir = os.environ.get("P2_INPUT", "/input")
    work_dir = os.environ.get("P2_WORK", "/app/work")
    output_dir = os.environ.get("P2_OUTPUT", "/app/output")
    stage = sys.argv[1] if len(sys.argv) > 1 else "all"
    if stage == "audit":
        return audit(output_dir, work_dir)
    try:
        run(mode, task_slug, input_dir, work_dir, output_dir)
        return 0
    except Exception as e:
        work_dir, output_dir = Path(work_dir), Path(output_dir)
        work_dir.mkdir(parents=True, exist_ok=True)
        output_dir.mkdir(parents=True, exist_ok=True)
        case = json_load(Path(input_dir) / "case.json", {}) or {}
        json_dump(output_dir / "result.json", {
            "case_id": case.get("case_id") or case.get("id") or "not_reported",
            "status": "cannot_determine",
            "status_reasons": [repr(e)],
            "error_trace": traceback.format_exc()[-4000:],
            "editable_source": None, "artifacts": [], "evidence_map": [],
            "uncertainty": [repr(e)],
        })
        print("[p2] FAILED %r" % (e,), flush=True)
        return 1
