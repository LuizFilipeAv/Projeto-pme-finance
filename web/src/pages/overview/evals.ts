// Reads the per-group summaries of evals/report.py. Field names follow its GroupSummary
// (numeric_accuracy_pct, invented_rate_pct as decimal strings). A missing value stays null so the
// page shows "—" instead of a made-up 0%.

export interface EvalGroup {
  model?: unknown;
  mode?: unknown;
  numeric_accuracy_pct?: unknown;
  invented_rate_pct?: unknown;
}

export interface EvalReport {
  groups?: EvalGroup[];
  [key: string]: unknown;
}

export interface EvalSummary {
  model: string;
  baselineAccuracy: number | null;
  toolsAccuracy: number | null;
  baselineInvented: number | null;
  toolsInvented: number | null;
}

export function toPct(value: unknown): number | null {
  if (typeof value === 'number' && Number.isFinite(value)) return value;
  if (typeof value === 'string' && value.trim() !== '') {
    const n = Number(value);
    return Number.isFinite(n) ? n : null;
  }
  return null;
}

export function summarizeReport(report: EvalReport | undefined): EvalSummary[] {
  const groups = Array.isArray(report?.groups) ? report.groups : [];
  const byModel = new Map<string, EvalSummary>();

  for (const group of groups) {
    if (typeof group.model !== 'string') continue;
    if (group.mode !== 'baseline' && group.mode !== 'tools') continue;
    const current = byModel.get(group.model) ?? {
      model: group.model,
      baselineAccuracy: null,
      toolsAccuracy: null,
      baselineInvented: null,
      toolsInvented: null,
    };
    const accuracy = toPct(group.numeric_accuracy_pct);
    const invented = toPct(group.invented_rate_pct);
    if (group.mode === 'baseline') {
      current.baselineAccuracy = accuracy;
      current.baselineInvented = invented;
    } else {
      current.toolsAccuracy = accuracy;
      current.toolsInvented = invented;
    }
    byModel.set(group.model, current);
  }

  return [...byModel.values()];
}
