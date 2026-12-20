// The eval report contract, as written by `export-site` (see docs/site-data.md, "Eval report").
// One type for every screen. The site never recalculates: non-integers arrive as decimal strings
// (percentages and averages with 2 decimals, money with 6, latency with 3) and are only formatted.
// `null` means "not measurable" and renders as "—".

/** Decimal string such as "92.86", or null when the value could not be measured. */
export type Decimal = string | null;

export type EvalMode = 'baseline' | 'tools';

export interface ReportProvider {
  provider: string;
  model: string;
}

/** One (model, mode) group. */
export interface GroupSummary {
  model: string;
  mode: EvalMode;
  questions: number;
  traces: number;
  numeric_accuracy_pct: Decimal;
  all_keys_correct_pct: Decimal;
  accuracy_by_category: Record<string, Decimal>;
  accuracy_by_repeat_mean: Decimal;
  accuracy_by_repeat_std: Decimal;
  figures_total: number;
  invented_figures: number;
  invented_rate_pct: Decimal;
  refusals_ok_pct: Decimal;
  tool_selection_pct: Decimal;
  avg_tool_calls: Decimal;
  judge_mean: Decimal;
  judge_std: Decimal;
  avg_input_tokens: number | null;
  avg_output_tokens: number | null;
  /** Real cost. Always "0.000000" in this project. */
  cost_per_question_usd: Decimal;
  /** What a paid API would charge. An estimate, never charged. */
  estimated_cost_per_question_usd: Decimal;
  latency_p50_s: Decimal;
  latency_p95_s: Decimal;
  errors: number;
}

export interface ComparisonSide {
  model: string;
  mode: EvalMode;
  numeric_accuracy_pct: Decimal;
  invented_rate_pct: Decimal;
  avg_input_tokens: number | null;
  latency_p50_s: Decimal;
}

/** Ready-made comparison. Deltas are `a - b` (tools − baseline, gemini − local), in points. */
export interface Comparison {
  kind: 'tools_vs_baseline' | 'gemini_vs_local';
  provider: string;
  a: ComparisonSide;
  b: ComparisonSide;
  delta_numeric_accuracy_pp: Decimal;
  delta_invented_rate_pp: Decimal;
}

export interface JudgeAgreement {
  n: number;
  exact_pct: Decimal;
  within_one_pct: Decimal;
  mean_abs_diff: Decimal;
  quadratic_weighted_kappa: Decimal;
}

export interface EvalReport {
  generated_at: string;
  traces_file: string;
  providers: ReportProvider[];
  data_version: string;
  tools_version: string;
  cost_note: string;
  /** null until the LLM judge has been checked against human labels. */
  judge_agreement_pct: Decimal;
  human_labels: number;
  /** Judge coverage: traces scored out of the traces that could be scored. */
  judge?: {
    judged: number;
    eligible: number;
    model?: string | null;
    partial?: boolean;
    /** Human labels against judge scores; null without calibration pairs. */
    agreement?: JudgeAgreement | null;
  };
  /** Strings the report wants shown next to the numbers (judge not run, partial judge). */
  warnings?: string[];
  groups: GroupSummary[];
  comparisons: Comparison[];
}
