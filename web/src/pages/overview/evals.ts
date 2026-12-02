export interface EvalGroup {
  model: string;
  mode: 'baseline' | 'tools' | string;
  numeric_accuracy?: number | string;
  invented_figure_rate?: number | string;
  invented_figures_rate?: number | string;
  invented_rate?: number | string;
}

export interface EvalReport {
  groups?: EvalGroup[];
  [key: string]: unknown;
}

export interface EvalSummary {
  model: string;
  baselineAccuracy: number;
  toolsAccuracy: number;
  baselineInvented: number;
  toolsInvented: number;
}

function toNumber(value: unknown): number | null {
  if (typeof value === 'number' && Number.isFinite(value)) return value;
  if (typeof value === 'string') {
    const n = Number(value.replace(',', '.').replace('%', ''));
    return Number.isFinite(n) ? n : null;
  }
  return null;
}

function toRate(value: unknown): number | null {
  const n = toNumber(value);
  if (n === null) return null;
  return n <= 1 ? n * 100 : n;
}

function invented(group: EvalGroup): number | null {
  return toRate(group.invented_figure_rate ?? group.invented_figures_rate ?? group.invented_rate);
}

export function summarizeReport(report: EvalReport | undefined): EvalSummary[] {
  const groups = Array.isArray(report?.groups) ? report.groups : [];
  const byModel = new Map<string, EvalSummary>();

  for (const group of groups) {
    const model = typeof group.model === 'string' ? group.model : 'unknown';
    const current = byModel.get(model) ?? {
      model,
      baselineAccuracy: 0,
      toolsAccuracy: 0,
      baselineInvented: 0,
      toolsInvented: 0,
    };
    const accuracy = toRate(group.numeric_accuracy);
    const inv = invented(group);
    if (group.mode === 'baseline') {
      if (accuracy !== null) current.baselineAccuracy = accuracy;
      if (inv !== null) current.baselineInvented = inv;
    }
    if (group.mode === 'tools') {
      if (accuracy !== null) current.toolsAccuracy = accuracy;
      if (inv !== null) current.toolsInvented = inv;
    }
    byModel.set(model, current);
  }

  return [...byModel.values()];
}
