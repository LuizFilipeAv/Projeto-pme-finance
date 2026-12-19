# Eval report (2026-12-19T19:21:36Z)

- Data version: `3431744b4389`; tools version: `e9cbed4019ed`
- Traces: `evals/traces/2026-12-19-gemini-gemini-3.5-flash-lite-ollama-qwen3-4b-instruct.scored.jsonl`
- Models: gemini/gemini-3.5-flash-lite, ollama/qwen3:4b-instruct
- Judge (—): scored 0 of 500 traces
- Judge agreement with human labels (within 1 point): — (0 human labels)
- **Warning:** Judge not run: GEMINI_API_KEY is not set; judge scores are null.

## Results per model and mode

| Model | Mode | Questions | Traces | Numeric accuracy % | All keys correct % | Invented % (figures) | Refusals ok % | Tool selection % | Avg tool calls | Judge mean (std) | Errors |
|---|---|---|---|---|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite | baseline | 42 | 126 | 31.11 | 16.67 | 59.93 (323/539) | 100.00 | — | — | — | 0 |
| gemini-3.5-flash-lite | tools | 42 | 126 | 95.00 | 92.50 | 5.62 (23/409) | 100.00 | 100.00 | 1.83 | — | 0 |
| qwen3:4b-instruct | baseline | 42 | 126 | 14.44 | 2.50 | 69.44 (75/108) | 100.00 | — | — | — | 4 |
| qwen3:4b-instruct | tools | 42 | 126 | 78.33 | 74.17 | 4.92 (6/122) | 100.00 | 85.00 | 1.68 | — | 0 |

## Repeats, tokens, latency and cost

| Model | Mode | Accuracy by repeat (mean ± std) | Avg tokens in/out | Latency p50 / p95 (s) | Cost per question (USD) | Cost per question if paid (USD, estimated) |
|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite | baseline | 31.11 ± 2.55 | 86439 / 197 | 9.302 / 88.812 | 0.000000 | 0.008742 (estimated) |
| gemini-3.5-flash-lite | tools | 95.00 ± 0.00 | 9904 / 160 | 2.712 / 51.928 | 0.000000 | 0.001070 (estimated) |
| qwen3:4b-instruct | baseline | 14.44 ± 0.96 | 7494 / 30 | 16.046 / 364.726 | 0.000000 | 0.000764 (estimated) |
| qwen3:4b-instruct | tools | 78.33 ± 2.89 | 10771 / 83 | 91.440 / 364.101 | 0.000000 | 0.001119 (estimated) |

## Numeric accuracy % by category

| Model | Mode | anomalies | cashflow | clients | dre | expenses | fator_r | multi_step | receivables | scenario |
|---|---|---|---|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite | baseline | 70.37 | 44.44 | 25.00 | 8.33 | 14.29 | 11.11 | 42.86 | 26.67 | 25.00 |
| gemini-3.5-flash-lite | tools | 100.00 | 83.33 | 100.00 | 100.00 | 85.71 | 100.00 | 85.71 | 100.00 | 100.00 |
| qwen3:4b-instruct | baseline | 22.22 | 11.11 | 12.50 | 12.50 | 14.29 | 0.00 | 14.29 | 20.00 | 25.00 |
| qwen3:4b-instruct | tools | 74.07 | 83.33 | 66.67 | 62.50 | 100.00 | 83.33 | 85.71 | 100.00 | 50.00 |

## Comparisons

| Comparison | Provider | A | B | Δ accuracy (pp) | Δ invented rate (pp) |
|---|---|---|---|---|---|
| tools_vs_baseline | gemini | gemini-3.5-flash-lite tools (95.00%) | gemini-3.5-flash-lite baseline (31.11%) | 63.89 | -54.31 |
| tools_vs_baseline | ollama | qwen3:4b-instruct tools (78.33%) | qwen3:4b-instruct baseline (14.44%) | 63.89 | -64.52 |
| gemini_vs_local | gemini vs ollama | gemini-3.5-flash-lite tools (95.00%) | qwen3:4b-instruct tools (78.33%) | 16.67 | 0.70 |
| gemini_vs_local | gemini vs ollama | gemini-3.5-flash-lite baseline (31.11%) | qwen3:4b-instruct baseline (14.44%) | 16.67 | -9.51 |

> cost_per_question_usd is the real cost (always zero: only free providers). estimated_cost_per_question_usd is an estimate of what the same tokens would cost on an equivalent paid model (evals/pricing.py); it was not charged.
