# Site data contract

`uv run pme-finance-mcp export-site [--out web/public/data]` writes the JSON files the static site reads.
Every file is the `model_dump(mode="json")` of an analytics result on the demo dataset (seed 42), so
shapes follow the Pydantic models in `src/pme_finance_mcp/analytics/`. Conventions:

- Money is `{"cents": int, "brl": "R$ 12.345,67"}`. Display `brl`; plot `cents / 100`.
- Percentages are strings in percent units with 2 decimals (`"25.73"` = 25.73%). Display them in
  Brazilian style (`25,73%`); plot `Number(value)`.
- Months are `YYYY-MM`. Output is deterministic (sorted keys, no timestamps), UTF-8, LF, 2-space indent.
- `provenance` fields are omitted (they are filled only by the MCP layer), except in
  `tool_examples.json`, which holds real MCP responses.

| File | Content | Source |
|---|---|---|
| `meta.json` | `company` (dict), `first_month`, `last_month`, `data_version`, `disclaimer` | `load_metadata` |
| `income_monthly.json` | `IncomeStatement`, `group_by="month"`, full range | `income_statement` |
| `income_yearly.json` | `{"2025": IncomeStatement, "2026": IncomeStatement}`, `group_by="total"` | `income_statement` |
| `cash_flow.json` | `CashFlow`, full range | `cash_flow` |
| `clients.json` | `MarginByClient`, full range, `top_n=50` | `margin_by_client` |
| `aging.json` | `ReceivablesAging` at the last day of the data | `receivables_aging` |
| `fator_r.json` | `FatorRReport` for the last month (includes the annex timeline) | `fator_r_report` |
| `anomalies.json` | `Anomalies`, full range, `sensitivity="medium"` | `detect_anomalies` |
| `catalog.json` | `{"tools": [{name, title, description, input_schema, output_schema, read_only}], "resources": [{uri, name, mime_type, description}], "prompts": [{name, description, arguments: [{name, description, required}]}]}` | live server via `mcp.client.Client` |
| `tool_examples.json` | `[{"tool", "arguments", "output"}]`, one real call per tool (output = `structured_content`, with `provenance`; `computed_at` replaced by `"2026-01-01T00:00:00+00:00"` for determinism) | live server |
| `evals.json` | `{"status": "empty"}` when there is no report; otherwise `{"status": "ready", "report": <latest evals/reports/*.json>, "traces": [...]}` with one trace per (question, model, mode), repeat 0: `{question_id, question, category, model, mode, final_text, tool_calls: [{name, arguments}], numeric_correct, numeric_total, invented: [raw figures]}` | `evals/reports/`, `evals/traces/` |

Example calls in `tool_examples.json`:
`list_available_periods {}`, `get_income_statement {start: "2026-01", end: "2026-03"}`,
`get_cash_flow {start: "2026-01", end: "2026-03"}`, `get_margin_by_client {start: "2025-01", end: "2026-12", top_n: 3}`,
`get_receivables_aging {}`, `get_expense_breakdown {period: "2026-05"}`,
`detect_anomalies {start: "2026-01", end: "2026-06"}`, `compute_fator_r {reference_month: "2026-07"}`,
`simulate_scenario {start: "2026-01", end: "2026-06", price_change_pct: "5"}`.
