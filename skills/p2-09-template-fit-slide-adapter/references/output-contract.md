# Output contract

`result.json` contains `case_id` and every key from `case.json.output_contract` (null when unknown), plus:

- `status` / `status_reasons`
- `editable_source` (`presentation.pptx`)
- `artifacts` (only files actually written)
- `entities`, `relations`, `data`, `slides`, `claims`
- `evidence_map` (element → anchor + verbatim quote + span)
- `source_documents`, `template`, `export_checks`, `verification`, `uncertainty`, `changes_log`

Audit: `python3 scripts/run.py audit` re-checks artifact existence, SVG/PPTX validity, evidence coverage and case_id. It returns non-zero on failure.
