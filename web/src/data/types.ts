export interface Money { cents: number; brl: string }
export interface Meta { company: Record<string, string>; first_month: string; last_month: string; data_version: string; disclaimer: string }
export interface IncomeStatement { start: string; end: string; gross_revenue: Money; simples_tax: Money; cost_of_services: Money; operating_expenses: Money; operating_result: Money; operating_margin_pct: string | null; [key: string]: unknown }
export type IncomeMonthly = IncomeStatement[] | Record<string, IncomeStatement>;
export type IncomeYearly = Record<string, IncomeStatement>;
export interface CashFlow { start: string; end: string; opening_balance: Money; closing_balance: Money; [key: string]: unknown }
export interface MarginByClient { clients: Array<{ client_id: string; name: string; revenue: Money; margin: Money; margin_pct: string | null }>; [key: string]: unknown }
export interface ReceivablesAging { as_of: string; total_open: Money; total_overdue: Money; clients: Array<{ client_id: string; name: string; total_open: Money; total_overdue: Money }>; [key: string]: unknown }
export interface FatorRReport { reference_month: string; fator_r_pct: string; annex: string; timeline: unknown[]; [key: string]: unknown }
export interface Anomalies { start: string; end: string; anomalies: Array<{ type: string; severity: 'high' | 'medium' | 'low'; impact: Money; description: string }>; [key: string]: unknown }
export interface Catalog { tools: Array<{ name: string; title: string; description: string; input_schema: object; output_schema: object; read_only: boolean }>; resources: Array<{ uri: string; name: string; mime_type: string; description: string }>; prompts: Array<{ name: string; description: string; arguments: Array<{ name: string; description: string; required: boolean }> }> }
export interface ToolExample { tool: string; arguments: Record<string, unknown>; output: Record<string, unknown> }
export type Evals = { status: 'empty' } | { status: 'ready'; report: Record<string, unknown>; traces: Array<{ question_id: string; question: string; category: string; model: string; mode: string; final_text: string; tool_calls: Array<{ name: string; arguments: Record<string, unknown> }>; numeric_correct: number; numeric_total: number; invented: string[] }> };
