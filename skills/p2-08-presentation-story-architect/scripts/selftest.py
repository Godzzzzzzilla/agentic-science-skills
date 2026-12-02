#!/usr/bin/env python3
"""Offline smoke tests for all nine workorders (no network, no extra packages)."""
import json
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent

CASE = {
    "case_id": "selftest-p2",
    "title": "EGFR 激活 ERK 并促进 细胞迁移",
    "output_contract": {"editable_source": None, "evidence_map": None},
    "entities": [
        {"name": "EGFR", "type": "molecule", "source": "source.txt:1"},
        {"name": "ERK", "type": "molecule", "source": "source.txt:2"},
        {"name": "细胞迁移", "type": "outcome", "source": "source.txt:3"},
    ],
    "relations": [
        {"from": "EGFR", "to": "ERK", "type": "activates", "source": "source.txt:2",
         "quote": "EGFR 激活 ERK 信号通路。", "direction_evidence": "verb: 激活"},
        {"from": "ERK", "to": "细胞迁移", "type": "promotes", "source": "source.txt:3",
         "quote": "ERK 促进 细胞迁移。", "direction_evidence": "verb: 促进"},
    ],
    "data": [{"label": "迁移率", "value": 42.5, "unit": "%", "source": "表1", "quote": "迁移率 42.5 %"}],
}
MAT = (
    "# 结果\n"
    "EGFR 激活 ERK 信号通路。\n"
    "ERK 促进 细胞迁移。\n"
    "抑制 EGFR 后迁移率降至 12.0 %。\n"
    "表1：迁移率 42.5 %；对照组 18.2 %。\n"
    "然而，该通路的上下游细节仍有待研究。\n"
)


def run_mode(mode, with_spec=False):
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        inp, work, out = root / "input", root / "work", root / "output"
        for p in (inp, work, out):
            p.mkdir()
        (inp / "case.json").write_text(json.dumps(CASE, ensure_ascii=False), encoding="utf-8")
        (inp / "task.md").write_text("# smoke\n" + MAT, encoding="utf-8")
        (inp / "source.txt").write_text(MAT, encoding="utf-8")
        if with_spec:
            (work / "spec.json").write_text(json.dumps({
                "title": "Spec 驱动的测试图",
                "entities": [{"name": "EGFR", "type": "molecule", "quote": "EGFR 激活 ERK 信号通路。"},
                             {"name": "ERK", "type": "molecule", "quote": "EGFR 激活 ERK 信号通路。"}],
                "relations": [{"from": "EGFR", "to": "ERK", "type": "activates",
                               "quote": "EGFR 激活 ERK 信号通路。"}],
            }, ensure_ascii=False), encoding="utf-8")
        env = dict(os.environ, P2_INPUT=str(inp), P2_WORK=str(work), P2_OUTPUT=str(out), P2_MODE=mode)
        r = subprocess.run([sys.executable, str(HERE / "run.py"), "all"], env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
        log = r.stdout.decode("utf-8", "ignore")
        if r.returncode != 0 or not (out / "result.json").exists():
            return False, "engine rc=%s %s" % (r.returncode, log[-500:])
        result = json.loads((out / "result.json").read_text(encoding="utf-8"))
        if result.get("status") not in {"success", "partial"}:
            return False, "status=%s" % result.get("status")
        if not result.get("evidence_map"):
            return False, "empty evidence map"
        if mode in {"schematic", "source_value_chart", "biological_pathway",
                    "apparatus_route", "graphical_abstract"}:
            svg = (out / "figure.svg").read_text(encoding="utf-8")
            ET.fromstring(svg)
            if "<text" not in svg:
                return False, "no editable text"
        else:
            with zipfile.ZipFile(out / "presentation.pptx") as z:
                if z.testzip() or "ppt/presentation.xml" not in z.namelist():
                    return False, "bad pptx"
                for n in z.namelist():
                    if n.endswith((".xml", ".rels")):
                        ET.fromstring(z.read(n))
            if not (out / "speaker_notes.md").exists():
                return False, "missing speaker notes"
        a = subprocess.run([sys.executable, str(HERE / "audit.py")], env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        if a.returncode != 0:
            return False, "audit: " + a.stdout.decode("utf-8", "ignore")[-300:]
        return True, "ok"


def main():
    modes = ["schematic", "source_value_chart", "biological_pathway", "apparatus_route",
             "graphical_abstract", "paper_to_slides", "ppt_build_edit",
             "presentation_structure", "ppt_template"]
    ok = True
    for mode in modes:
        good, msg = run_mode(mode)
        print("%-26s %s %s" % (mode, "PASS" if good else "FAIL", msg))
        ok = ok and good
    # spec-driven path
    good, msg = run_mode("schematic", with_spec=True)
    print("%-26s %s %s" % ("schematic+spec", "PASS" if good else "FAIL", msg))
    ok = ok and good
    print("SELFTEST", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
