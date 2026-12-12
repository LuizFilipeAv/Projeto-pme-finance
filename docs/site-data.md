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

## Eval report (`evals/reports/<YYYY-MM-DD>-<provider>-<model>.json`)

`uv run python -m evals.report --traces <file.jsonl> [--traces <other.jsonl>]` scores traces with the
deterministic checks (SPEC 6.2) and writes the report as `.json` (source of the site) and `.md` (same
tables for humans). Several `--traces` files in one call compare runs (for example Ollama and Gemini);
with several providers the file name lists every `provider-model` pair. `export-site` embeds the newest
report as `evals.json -> report`.

**Rules.** Numbers that are not integers are strings, never floats. Rounding is half up:
percentages and averages 2 decimals, latencies (seconds) 3, money (USD) 6. `null` means "not
measurable" (no judge, no figures, baseline has no tools); the site shows "—". Percentages are in
percent units (`"50.00"` = 50%). Percentile = nearest rank (`ceil(p * n / 100)`-th sorted value).
Standard deviations are sample deviations (n - 1), `"0.00"` for a single value.

Top level:

| Key | Content |
|---|---|
| `generated_at` | UTC `YYYY-MM-DDTHH:MM:SSZ` |
| `traces_file` | Relative path of the scored traces (`evals/traces/<report>.scored.jsonl`); `export-site` reads it |
| `providers` | `[{provider, model}]` present in the traces |
| `data_version`, `tools_version` | Dataset version and the 12-hex hash of the tool specs (same as the response-cache key) |
| `groups` | One entry per (model, mode), below |
| `comparisons` | `tools_vs_baseline` per model when both modes exist; `gemini_vs_local` per mode when both providers exist. Each: `{kind, provider, a, b, delta_numeric_accuracy_pp, delta_invented_rate_pp}`; `a`/`b` hold `model, mode, numeric_accuracy_pct, invented_rate_pct, avg_input_tokens, latency_p50_s`; deltas are `a - b` in percentage points (`tools - baseline`, `gemini - local`) |
| `judge` | `{model, judged, eligible, partial, agreement}`: judge model (`null` when not run), traces scored, traces that could be scored (no provider error), `partial` when some were not scored (daily limit or invalid reply); `agreement` is `null` or `{n, exact_pct, within_one_pct, mean_abs_diff, quadratic_weighted_kappa}` over the (human, judge) pairs |
| `judge_agreement_pct` | `agreement.within_one_pct`: share of calibration pairs where the human and judge scores differ by at most 1 point; `null` without pairs |
| `human_labels` | Number of human-scored entries in `evals/human_labels.yaml` (null scores are ignored) |
| `warnings` | Strings to show next to the numbers: judge not run, daily limit reached (partial judge), invalid judge replies |
| `cost_note` | States that real cost is zero and the other cost is an estimate |

`groups[]` (`mode` is `tools` or `baseline`):

| Key | Meaning |
|---|---|
| `model`, `mode` | Group identity |
| `questions`, `traces` | Distinct questions; traces (questions x repeats, errors included) |
| `numeric_accuracy_pct` | Correct expected keys / expected keys, over questions that have keys |
| `all_keys_correct_pct` | Traces with every key correct / traces with keys |
| `accuracy_by_category` | `{category: pct}` with the same formula; categories without keys (refusal) are omitted |
| `accuracy_by_repeat_mean`, `accuracy_by_repeat_std` | Accuracy computed per repeat, then mean and sample std over repeats |
| `figures_total`, `invented_figures`, `invented_rate_pct` | Money/percent figures in the answer, those with no source (tool outputs; in baseline mode raw data or expected answers), and the share |
| `refusals_ok_pct` | Refusal questions answered without error and without invented figures |
| `tool_selection_pct`, `avg_tool_calls` | Tools mode only (`null` in baseline): traces that called every expected tool, among questions that expect tools; mean calls per trace |
| `judge_mean`, `judge_std` | Judge scores 1-5 (sample std); `null` without judge scores. With a partial judge they cover only the scored traces |
| `avg_input_tokens`, `avg_output_tokens` | Integers (half up) |
| `cost_per_question_usd` | Real cost per trace, always `"0.000000"` (free providers) |
| `estimated_cost_per_question_usd` | **Estimate** of the cost if the same tokens ran on an equivalent paid model (`evals/pricing.py`); never charged |
| `latency_p50_s`, `latency_p95_s` | Seconds per trace |
| `errors` | Traces with a provider error |

**Scored traces file** (`traces_file`): the run's traces (JSON lines) plus `question`, `category`,
`numeric_correct`, `numeric_total`, `judge_score`, `judge_rationale` (both `null` without judge) and `invented` (the answer figures with no source). It is what
`evals.json -> traces` is built from.
