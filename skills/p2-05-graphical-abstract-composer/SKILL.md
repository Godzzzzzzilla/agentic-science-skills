---
name: graphical-abstract-composer
description: Build a source-bound, editable scientific figure for Graphical Abstract（图形摘要）. Extract entities, relations and numeric mappings from the actual case, generate a layered SVG with legend/provenance, export an inspectable preview, and write result.json with per-element evidence anchors. Never fabricate data.
metadata:
  version: "1.0.0"
---

## Skill root — resolve first, from any cwd

The evaluator installs this skill at `/skills/weekly-skill` (fallback `/app/submission`).
Resolve the root ONCE, then call every script by ABSOLUTE path:

```bash
SKILL_ROOT=$(ls -d /skills/weekly-skill /app/submission 2>/dev/null | head -1)
echo "skill root: $SKILL_ROOT"
```

All commands below use `python3 "$SKILL_ROOT/scripts/<name>.py"`. Work only under
`/app/work`; final deliverables belong under `/app/output`.

# Graphical Abstract（图形摘要） — source-bound editable deliverable

## 0. Non-negotiable rules

1. **Read the real case.** `/input/case.json`, `/input/task.md` and every supplied
   material/PDF/figure. If PDF text is not pre-extracted, extract it with the
   platform PDF text tool into `/app/work/source_text.txt`. Never guess from labels.
2. **No invented science.** Every entity, relation, number, unit, slide claim and
   figure label must be traceable to the case or source text. If absent, write
   `not_reported` and put it in `uncertainty`; do not fabricate.
3. **Work order for this task:** 用模块卡片概括研究问题—方法—结果—结论；每个卡片挂来源锚点，不添加材料外意象。
4. **Write an evidence-backed spec**, then let the engine build and verify:
   - `/app/work/spec.json` — optional but recommended; if omitted the engine uses
     a deterministic extractive fallback (status becomes `partial`).
5. **Never crash.** The engine writes a contract-shaped `result.json` even on error.
6. Budget: 64 model requests / 900 s. Save partial artifacts early.

## 1. Pipeline (four commands)

```bash
mkdir -p /app/work /app/output

# 1) Read /input/case.json + /input/task.md + materials.
#    Write /app/work/spec.json with the structure below (real evidence only).
#    Example (ILLUSTRATIVE — replace with values from the actual input):
cat > /app/work/spec.json <<'JSON'
{
  "title": "从来源材料读到的题目",
  "entities": [
    {"name": "实体A", "type": "molecule", "source": "source.txt:第2句"}
  ],
  "relations": [
    {"from": "实体A", "to": "实体B", "type": "抑制", "source": "source.txt:第2句"}
  ],
  "data": [
    {"label": "迁移率", "value": 42.5, "unit": "%", "source": "来源表1"}
  ],
  "slides": [
    {"title": "页级主张", "bullets": ["证据1", "证据2"],
      "evidence": "论文 Fig.2 / 第3节", "note": "只讲这一页的主张"}
  ],
  "slide_count": 7
}
JSON

# 2) Build editable source + exports + evidence map + result.json
python3 "$SKILL_ROOT/scripts/run.py" all

# 3) One-command independent recheck
python3 "$SKILL_ROOT/scripts/run.py" audit

# 4) Inspect result.json; if audit reports issues, fix spec.json and rerun steps 2-3.
cat /app/output/result.json
```

`spec.json` may omit any key; unknown values stay `not_reported`. For drawing tasks,
`slides` is ignored; for PPT tasks, `entities/relations/data` are still used to build
backup slides and the evidence map.

## 2. What the engine writes to /app/output

- `figure.svg` — editable, layered source (vector text/shapes or real PPTX XML parts).
- `figure_preview.pdf` / `presentation_preview.pdf` — inspectable export. If a native
  renderer (`rsvg-convert`, `inkscape`, `libreoffice`) is present, a real PDF/PNG render
  is produced instead and listed in `result.json.artifacts`.
- `figure_spec.json` (drawing) or `evidence_map.json` (PPT) — element → source anchor.
- `result.json` — `case_id`, every `output_contract` key (null if unknown), `status`,
  `status_reasons`, `entities`, `relations`, `data`, `slides`, `evidence_map`,
  `source_files`, `uncertainty`, `changes_log`, `verification`.

## 3. How to be correct

- Drawing mode: check arrow direction against relation type (`抑制`/`inhibit` uses a bar
  head); check legend categories equal entity types; check each bar label/unit equals
  the source tuple. Fix `spec.json` and rebuild rather than hand-editing the SVG only.
- PPT mode: one claim per page; `bullets` are short evidence statements, not full
  paragraphs; `evidence` names the figure/table/section/page; `note` is a speaker cue,
  not a repetition of slide text. Keep page count within the case limit.
- Keep `status=success` only when every key claim has a source and all artifacts exist;
  otherwise the engine sets `partial` and lists reasons.

## 4. Boundaries and failure handling

- Missing material → `status=cannot_determine` / `partial` with explicit uncertainty.
- Missing renderer → vector preview + minimal PDF fallback; never claim a PNG render
  that was not actually produced.
- Conflicting source statements → keep both in `uncertainty`, do not silently choose one.
- This skill does not perform statistical re-analysis or replace domain judgement.

## 5. One-command self-check (developer)

```bash
python3 "$SKILL_ROOT/scripts/selftest.py"
```
