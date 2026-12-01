// Shapes of the JSON files in public/data, produced by `pme-finance-mcp export-site`.
// The contract is docs/site-data.md. Percentages arrive as decimal strings ("30.37"), months as
// "YYYY-MM", and money as integer cents plus a pre-formatted BRL string. The site never recomputes
// business numbers from these values.

export interface Money {
  cents: number;
  brl: string;
}

/** Decimal percentage as a string, e.g. "30.37". */
export type Pct = string;

/** Month as "YYYY-MM". */
export type Month = string;

export type Annex = 'III' | 'V';

export type Severity = 'high' | 'medium' | 'low';

export interface Meta {
  company: {
    name: string;
    cnpj: string;
    cnpj_note: string;
    activity: string;
    municipality: string;
    regime: string;
  };
  data_version: string;
  disclaimer: string;
  first_month: Month;
  last_month: Month;
}

export interface IncomeRow {
  /** A month ("2025-01") or "total". */
  period: string;
  annex: Annex | null;
  gross_revenue: Money;
  simples_tax: Money;
  net_revenue: Money;
  cost_of_services: Money;
  operating_expenses: Money;
  operating_expenses_by_category: Record<string, Money>;
  operating_result: Money;
  operating_margin_pct: Pct | null;
}

export interface IncomeStatement {
  start: Month;
  end: Month;
  group_by: 'month' | 'total';
  rows: IncomeRow[];
}

/** income_monthly.json: one row per month of the whole period. */
export type IncomeMonthly = IncomeStatement;

/** income_yearly.json: one statement per calendar year, keyed by "2025", "2026". */
export type IncomeYearly = Record<string, IncomeStatement>;

export interface CashFlowMonth {
  month: Month;
  opening_balance: Money;
  inflows: Money;
  operating_outflow: Money;
  payroll_outflow: Money;
  tax_outflow: Money;
  distribution_outflow: Money;
  total_outflows: Money;
  net_flow: Money;
  closing_balance: Money;
  fixed_cost_avg_3m: Money;
  runway_months: string | null;
}

export interface CashFlow {
  start: Month;
  end: Month;
  months: CashFlowMonth[];
  total_inflows: Money;
  total_outflows: Money;
  lowest_runway_month: Month | null;
  months_below_one_month_runway: Month[];
}

export interface ClientMargin {
  client_id: string;
  name: string;
  revenue: Money;
  labor_cost: Money;
  direct_expenses: Money;
  allocated_cost: Money;
  margin: Money;
  margin_pct: Pct | null;
  revenue_share_pct: Pct | null;
  hours: number;
}

export interface Clients {
  start: Month;
  end: Month;
  clients: ClientMargin[];
  negative_margin_clients: ClientMargin[];
  concentration_risk: boolean;
  largest_client_id: string | null;
  largest_revenue_share_pct: Pct | null;
  total_revenue: Money;
  total_allocated_cost: Money;
  unallocated_cost: Money;
  truncated: boolean;
}

export interface AgingBuckets {
  not_due: Money;
  d1_30: Money;
  d31_60: Money;
  d61_90: Money;
  d90_plus: Money;
  total_open: Money;
  total_overdue: Money;
}

export interface AgingClient extends AgingBuckets {
  client_id: string;
  name: string;
  oldest_days_overdue: number;
  overdue_invoices: number;
  overdue_invoice_ids: string[];
}

export interface Aging extends AgingBuckets {
  as_of: string;
  clients: AgingClient[];
}

export interface FatorR {
  reference_month: Month;
  window_start: Month;
  window_end: Month;
  rbt12: Money;
  payroll_12m: Money;
  fator_r_pct: Pct;
  threshold_pct: Pct;
  annex: Annex;
  other_annex: Annex;
  effective_rate_pct: Pct;
  other_effective_rate_pct: Pct;
  revenue_month: Money;
  tax_month: Money;
  other_tax_month: Money;
  difference_vs_other: Money;
  payroll_gap_to_threshold: Money;
  annex_timeline: Array<{ month: Month; fator_r_pct: Pct; annex: Annex }>;
  annex_changes: Array<{ month: Month; from_annex: Annex; to_annex: Annex }>;
}

export interface Anomaly {
  type: string;
  severity: Severity;
  month: Month | null;
  category: string | null;
  client_id: string | null;
  description: string;
  impact: Money;
  evidence: Record<string, unknown>;
}

export interface Anomalies {
  start: Month;
  end: Month;
  sensitivity: string;
  anomalies: Anomaly[];
  counts_by_type: Record<string, number>;
}

/** A JSON Schema object as emitted by Pydantic; kept loose on purpose. */
export type JsonSchema = Record<string, unknown>;

export interface CatalogTool {
  name: string;
  title: string | null;
  description: string;
  input_schema: JsonSchema;
  output_schema: JsonSchema;
  read_only: boolean;
}

export interface Catalog {
  tools: CatalogTool[];
  resources: Array<{ uri: string; name: string; mime_type: string; description: string }>;
  prompts: Array<{
    name: string;
    description: string;
    arguments: Array<{ name: string; description: string; required: boolean }>;
  }>;
}

export interface Provenance {
  tool: string;
  params: Record<string, unknown>;
  computed_at: string;
  data_version: string;
}

export interface ToolExample {
  tool: string;
  arguments: Record<string, unknown>;
  output: Record<string, unknown> & { provenance?: Provenance };
}

export type ToolExamples = ToolExample[];

export interface EvalTrace {
  question_id: string;
  question: string;
  category: string;
  model: string;
  mode: string;
  final_text: string;
  tool_calls: Array<{ name: string; arguments: Record<string, unknown> }>;
  numeric_correct: number;
  numeric_total: number;
  invented: string[];
}

/**
 * evals.json. The report body is owned by evals/report.py and may grow, so it stays loose here;
 * the Evals screen narrows it with its own tolerant types.
 */
export type Evals =
  | { status: 'empty' }
  | { status: 'ready'; report: Record<string, unknown>; traces: EvalTrace[] };
