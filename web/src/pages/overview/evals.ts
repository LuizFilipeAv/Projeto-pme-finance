// Headline numbers for the Overview. They come from the report's ready-made `tools_vs_baseline`
// comparisons (a = tools, b = baseline). Nothing is calculated here: values stay the decimal
// strings of the contract and a missing one stays null, so the page shows "—" and not a made-up 0%.

import type { Decimal, EvalReport } from '../evals/types';

export interface EvalSummary {
  key: string;
  model: string;
  provider: string;
  baselineAccuracy: Decimal;
  toolsAccuracy: Decimal;
  baselineInvented: Decimal;
  toolsInvented: Decimal;
  accuracyDelta: Decimal;
  inventedDelta: Decimal;
}

/** Bar length only: a decimal string to a 0-100 width. Not a business number. */
export function barWidth(value: Decimal): number {
  if (value === null) return 0;
  const number = Number(value);
  return Number.isFinite(number) ? Math.max(0, Math.min(100, number)) : 0;
}

/**
 * Display rounding for the big headline number: "92.86" -> "93%", "92.50" -> "93%" (half up).
 * Works on the decimal string, so no float decides the rounding. Null stays "—".
 */
export function wholePct(value: Decimal): string {
  if (value === null) return '—';
  const match = /^(-?)(\d+)(?:\.(\d*))?$/.exec(value.trim());
  if (!match) return '—';
  const [, sign, whole, fraction = ''] = match;
  const roundUp = fraction.charAt(0) >= '5';
  const rounded = (BigInt(whole) + (roundUp ? 1n : 0n)).toString();
  return `${rounded === '0' ? '' : sign}${rounded}%`;
}

export function summarizeReport(report: EvalReport): EvalSummary[] {
  return (report.comparisons ?? [])
    .filter((comparison) => comparison.kind === 'tools_vs_baseline')
    .map((comparison) => ({
      key: `${comparison.provider}|${comparison.a.model}`,
      model: comparison.a.model,
      provider: comparison.provider,
      baselineAccuracy: comparison.b.numeric_accuracy_pct,
      toolsAccuracy: comparison.a.numeric_accuracy_pct,
      baselineInvented: comparison.b.invented_rate_pct,
      toolsInvented: comparison.a.invented_rate_pct,
      accuracyDelta: comparison.delta_numeric_accuracy_pp,
      inventedDelta: comparison.delta_invented_rate_pp,
    }));
}
