// Tolerant shapes for the eval report. evals/report.py may grow, so every metric is optional and
// rendered as "—" when missing. The trace shape itself comes from data/types.ts.

export type NumericValue = number | string | null;

export interface GroupSummary {
  model?: string;
  mode?: string;
  questions?: number | null;
  traces?: number | null;
  numeric_accuracy_pct?: NumericValue;
  all_keys_correct_pct?: NumericValue;
  accuracy_by_category?: Record<string, unknown> | null;
  accuracy_by_repeat_mean?: NumericValue;
  accuracy_by_repeat_std?: NumericValue;
  figures_total?: number | null;
  invented_figures?: number | null;
  invented_rate_pct?: NumericValue;
  refusals_ok_pct?: NumericValue;
  tool_selection_pct?: NumericValue;
  avg_tool_calls?: NumericValue;
  judge_mean?: NumericValue;
  judge_std?: NumericValue;
  avg_input_tokens?: number | null;
  avg_output_tokens?: number | null;
  cost_per_question_usd?: NumericValue;
  estimated_cost_per_question_usd?: NumericValue;
  latency_p50_s?: NumericValue;
  latency_p95_s?: NumericValue;
  errors?: number | null;
}

/** The report body is owned by evals/report.py; only `groups` is relied on, with fallbacks. */
export interface EvalReport {
  groups?: GroupSummary[] | null;
  summaries?: GroupSummary[] | null;
  results?: GroupSummary[] | null;
  judge_agreement_pct?: NumericValue;
  human_labels?: number | null;
  generated_at?: string | null;
  [key: string]: unknown;
}
