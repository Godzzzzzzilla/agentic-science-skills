# 科研数据图表生成与编辑

只使用来源中的数值与单位；表格/CSV 逐行追溯；图例、坐标、分类与数据严格对应；可由同一 spec 重绘。

**Workorder:** `source_value_chart` · **Challenge:** `challenge-1bd90d8a`

Run:

```bash
python3 scripts/run.py all
python3 scripts/run.py audit
```

Self-test: `python3 scripts/selftest.py`. Pure Python standard library; the PPTX is written as standard OOXML.

## Outputs

- `figure.svg`
- `result.json`
- evidence map + caption/notes + preview PDF/PNG
