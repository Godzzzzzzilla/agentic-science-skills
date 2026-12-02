# Minimal invocation example (ILLUSTRATIVE — not a formal case)

This example uses synthetic values only to show the interface. Do not submit it as a
formal case answer; the platform supplies the real three cases.

```bash
mkdir -p /app/work /app/output
cat > /app/work/spec.json <<'JSON'
{"title":"示例：A 抑制 B","entities":[{"name":"A","type":"molecule","quote":"A 抑制 B。"}],
 "relations":[{"from":"A","to":"B","type":"inhibits","quote":"A 抑制 B。"}],
 "data":[{"label":"示例指标","value":12.3,"unit":"%","quote":"示例指标 12.3 %"}]}
JSON
python3 "$SKILL_ROOT/scripts/run.py" all
python3 "$SKILL_ROOT/scripts/run.py" audit
```

Expected shape: `presentation.pptx` + `figure_spec.json` or `evidence_map.json` + preview +
`result.json` with `case_id`, `status`, `evidence_map` and `verification`.
