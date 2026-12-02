---
name: graphical-abstract-composer
description: Create a source-bound, publication-oriented editable scientific figure for Graphical Abstract（图形摘要）. Extract entities, relations and numeric mappings from the actual case, build a layered SVG with direction-correct arrows, legend and provenance, render an inspectable preview, and write result.json with per-element evidence anchors. Never fabricate data or causal direction.
metadata:
  version: "2.0.0"
---

## Skill root — resolve first, from any cwd

The evaluator installs this skill at `/skills/weekly-skill` (fallback `/app/submission`).
Resolve it ONCE and call every script by ABSOLUTE path:

```bash
SKILL_ROOT=$(ls -d /skills/weekly-skill /app/submission 2>/dev/null | head -1)
echo "skill root: $SKILL_ROOT"
```

Work only under `/app/work`; final deliverables belong under `/app/output`.
All commands below use `python3 "$SKILL_ROOT/scripts/run.py"`.

# Graphical Abstract（图形摘要） — source-bound editable deliverable

## 0. What this skill guarantees

Create a source-bound, publication-oriented editable scientific figure for Graphical Abstract（图形摘要）. Extract entities, relations and numeric mappings from the actual case, build a layered SVG with direction-correct arrows, legend and provenance, render an inspectable preview, and write result.json with per-element evidence anchors. Never fabricate data or causal direction.

**Workorder:** `graphical_abstract`. **Focus:** 问题—方法—关键结果—意义四栏；每栏只放来源已有信息；关键数值直接标注；不添加材料外意象。
**Task-specific rule:** 图形摘要不是数据面板；没有定量结果时不画柱状图，改用文字证据卡。

The engine is deliberately honest: every entity, relation, number and slide claim
either carries a verbatim quote + character span, or is marked `not_reported` /
`uncertain`. It never fills a missing value with a plausible-looking number.

## 1. Read the real case first

1. Read `/input/case.json`, `/input/task.md`, and every supplied material
   (`.pdf`, `.docx`, `.pptx`, `.csv`, `.md`, images).
2. If a PDF has no text layer, use the platform PDF text/OCR tool and write the
   extracted text to `/app/work/source_text.txt` (one `### FILE name` block per
   document). The engine reads this file first.
3. Identify the actual workorder fields: `entities`, `relations`, `data`/`series`,
   `slides`/`slide_count`, `template`/`starting_deck`, `output_contract`.
   Do not assume the fields exist; the engine falls back to source extraction.
4. **Do not use prepared answers.** The three formal cases are supplied by the
   platform and differ from any example in this skill.

## 2. Write an evidence-backed spec (recommended)

Create `/app/work/spec.json`. Every item should quote the source sentence it came
from; the engine verifies the quote and records a span. Example (ILLUSTRATIVE —
replace every value with the actual case's content):

```json
{
  "title": "从来源材料读到的标题",
  "entities": [
    {"name": "实体A", "type": "molecule", "quote": "来源原文中的一句话", "source": "paper.pdf:12"}
  ],
  "relations": [
    {"from": "实体A", "to": "实体B", "type": "inhibits",
      "quote": "A 抑制 B。", "direction_evidence": "verb: 抑制"}
  ],
  "data": [
    {"label": "迁移率", "value": 42.5, "unit": "%", "quote": "迁移率 42.5 %", "source": "表1"}
  ],
  "slides": [
    {"title": "页级主张", "claim": "一句话主张",
      "bullets": ["证据 1", "证据 2"],
      "evidence": {"section": "Results", "quote": "原文句子", "figure_refs": ["Fig. 2"]},
      "note": "讲解提示，不重复页面文字"}
  ],
  "slide_count": 8,
  "time_limit": 10
}
```

Omit any key you cannot source. The engine will fill from the actual files or
leave it `not_reported`.

## 3. Run the engine

```bash
mkdir -p /app/work /app/output
python3 "$SKILL_ROOT/scripts/run.py" all
python3 "$SKILL_ROOT/scripts/run.py" audit
cat /app/output/result.json
```

`run.py all` performs: ingest → extract → merge spec → build editable source →
render preview → write `result.json` with every `output_contract` key + `case_id`.

Outputs:

- `figure.svg` (drawing) or `presentation.pptx` (slides) — editable source.
- `figure_spec.json` / `evidence_map.json` — element → source anchor.
- `figure_caption.md` / `slides.json` + `speaker_notes.md`.
- `figure.pdf` / `presentation.pdf` and PNG previews when a renderer exists;
  otherwise a documented minimal-PDF/vector fallback (never a fake PNG claim).
- `result.json` — status, reasons, entities, relations, data, slides, claims,
  evidence_map, source_documents, export_checks, verification, uncertainty,
  changes_log.

## 4. Quality gates (fix before submitting)

- **Direction:** every arrow's type must match a source verb/explicit edge.
  `抑制/inhibit/block` uses a T-bar; `激活/促进/activate/promote` uses an arrow.
  If the source does not state direction, do not draw a causal arrow.
- **Numbers:** value + unit + row/quote must match the source. No normalisation,
  no "approximately", no invented n. Missing data stays empty with a note.
- **Editability:** SVG text must remain `<text>` (not paths); PPTX must contain
  real `ppt/slides/slideN.xml` and editable text runs. Keep template master,
  layout, theme, logo and footer when a template is supplied.
- **Slides:** one claim per page; evidence names section/figure/table/page;
  speaker notes explain, not repeat; page count within the case limit.
- **Provenance:** `evidence_map` must have a non-empty anchor for every item;
  `verification.unsourced_entities/relations` must be empty for `status=success`.

If audit reports an issue, fix `spec.json` or the source extraction and rerun;
do not hand-edit only the SVG/PPTX and leave the spec inconsistent.

## 5. Failure handling

| Situation | Action |
|---|---|
| Missing material / unreadable PDF | `status=partial` or `cannot_determine`; list what is missing |
| Conflicting source statements | keep both, mark `uncertainty`; do not choose silently |
| No numeric data for a chart | leave chart empty; `not_reported`; never draw 0 |
| No explicit relation | show entities only; do not invent edges |
| No renderer | ship SVG/PPTX + minimal PDF; state the renderer gap |
| Template has more slides than requested | adapt only the first N; report the cap |
| Template has fewer slides | append content slides using the template's theme/layout |

## 6. Self-check

```bash
python3 "$SKILL_ROOT/scripts/selftest.py"
python3 "$SKILL_ROOT/scripts/audit.py"
```
