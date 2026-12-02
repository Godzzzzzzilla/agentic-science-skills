# Output contract

`result.json` contains `case_id`, every key from `case.json.output_contract` (null when unknown), plus:

- `status` / `status_reasons`
- `editable_source` (`presentation.pptx`)
- `artifacts` (all files actually written)
- `entities`, `relations`, `data`, `slides`
- `evidence_map` (element → source anchor)
- `source_files`, `uncertainty`, `changes_log`, `verification`

Audit: `python3 scripts/run.py audit` re-checks artifact existence, OOXML/SVG validity, evidence-map coverage and case_id.
