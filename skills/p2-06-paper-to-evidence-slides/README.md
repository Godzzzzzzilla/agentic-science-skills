# 论文转学术 PPT

IMRaD 主线、页级主张、图表编号对齐、讲解备注、页数/时长约束。

**Workorder:** `paper_to_slides` · **Challenge:** `ppt-c7b80f0d`

Run:

```bash
python3 scripts/run.py all
python3 scripts/run.py audit
```

Self-test: `python3 scripts/selftest.py`. Pure Python standard library; the PPTX is written as standard OOXML.

## Outputs

- `presentation.pptx`
- `result.json`
- evidence map + caption/notes + preview PDF/PNG
