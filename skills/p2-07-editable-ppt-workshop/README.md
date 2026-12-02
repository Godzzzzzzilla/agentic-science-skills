# 学术 PPT 生成与编辑

保留给定模板的母版/版式/主题；优先改占位符文本；不足页才追加页面；每页标注改动。

**Workorder:** `ppt_build_edit` · **Challenge:** `ppt-6ad93034`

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
