#!/usr/bin/env python3
"""Offline smoke test: synthetic source-bound case -> artifacts -> audit."""
import os, sys, json, tempfile, subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
CASE = {
    "case_id": "selftest-p2",
    "title": "蛋白A 抑制 蛋白B 并促进 细胞迁移",
    "task": "依据来源生成可编辑图稿，并保留来源定位",
    "output_contract": {"editable_source": None, "evidence_map": None},
    "entities": ["蛋白A", "蛋白B", "细胞迁移", "培养皿"],
    "relations": [{"from": "蛋白A", "to": "蛋白B", "type": "抑制", "source": "来源文本第1句"}],
    "data": [{"label": "迁移率", "value": 42.5, "unit": "%", "source": "来源表1"}],
}
MAT = ("蛋白A 抑制 蛋白B。\n蛋白B 促进 细胞迁移。\n"
       "来源表1: 迁移率 42.5 %；培养皿 直径 35 mm。\n")


def main():
    ok = True
    for mode in ("schematic", "paper_to_slides"):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp, work, out = root / "input", root / "work", root / "output"
            inp.mkdir(); work.mkdir(); out.mkdir()
            (inp / "case.json").write_text(json.dumps(CASE, ensure_ascii=False), encoding="utf-8")
            (inp / "task.md").write_text("# smoke test\n" + MAT, encoding="utf-8")
            (inp / "source.txt").write_text(MAT, encoding="utf-8")
            env = dict(os.environ, P2_INPUT=str(inp), P2_WORK=str(work), P2_OUTPUT=str(out))
            r = subprocess.run([sys.executable, str(HERE / "run.py"), "all"], env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
            print("[%s] engine rc=%s %s" % (mode, r.returncode, r.stdout.decode("utf-8", "ignore")[-400:]))
            if r.returncode != 0:
                ok = False
                continue
            a = subprocess.run([sys.executable, str(HERE / "run.py"), "audit"], env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
            print("[%s] audit %s" % (mode, a.stdout.decode("utf-8", "ignore")[-300:]))
            if a.returncode != 0 or not (out / "result.json").exists():
                ok = False
    print("SELFTEST", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
