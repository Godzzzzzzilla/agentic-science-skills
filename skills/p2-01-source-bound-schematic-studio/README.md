# 科研示意图生成与编辑

实体—关系抽取、拓扑分层布局、箭头方向语义、图例与来源锚点、可继续编辑的矢量源文件。

**Workorder:** `schematic` · **Challenge:** `challenge-98e5a474`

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
