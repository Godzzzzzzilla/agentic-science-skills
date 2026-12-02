# 生物机制图与通路图

胞外/膜/胞质/核分区、激活与抑制的箭头语义、上下游方向必须来自原文动词或显式边。

**Workorder:** `biological_pathway` · **Challenge:** `challenge-83d4f050`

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
