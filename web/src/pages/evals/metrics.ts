import { pctBR } from '../../lib/format';
import type { Decimal, EvalReport, GroupSummary } from './types';

const DASH = '—';
const intFormat = new Intl.NumberFormat('pt-BR');

/** Parses a contract decimal for presentation only (heat tint, bar length). */
export function asNumber(value: Decimal | number | undefined): number | null {
  if (typeof value === 'number') return Number.isFinite(value) ? value : null;
  if (typeof value === 'string' && value.trim() !== '') {
    const number = Number(value);
    return Number.isFinite(number) ? number : null;
  }
  return null;
}

export function groupsOf(report: EvalReport): GroupSummary[] {
  return Array.isArray(report.groups) ? report.groups : [];
}

const comma = (value: string) => value.replace('.', ',');

/** "92.86" -> "92,86%". The string already has its 2 decimals. */
export function pct(value: Decimal | undefined): string {
  return typeof value === 'string' && value !== '' ? pctBR(value) : DASH;
}

/** "-16.67" -> "−16,67 pp"; positive values get a leading "+". Comes from the contract delta. */
export function points(value: Decimal | undefined): string {
  if (typeof value !== 'string' || value === '') return DASH;
  if (value.startsWith('-')) return `−${comma(value.slice(1))} pp`;
  return `${Number(value) > 0 ? '+' : ''}${comma(value)} pp`;
}

export function decimal(value: Decimal | undefined): string {
  return typeof value === 'string' && value !== '' ? comma(value) : DASH;
}

export function integer(value: number | null | undefined): string {
  return typeof value === 'number' && Number.isFinite(value) ? intFormat.format(value) : DASH;
}

/** Money string with 6 decimals: "0.000000" -> "US$ 0,00", "0.000500" -> "US$ 0,0005". */
export function usd(value: Decimal | undefined): string {
  if (typeof value !== 'string' || value === '') return DASH;
  const [whole, fraction = ''] = value.split('.');
  const trimmed = fraction.replace(/0+$/, '').padEnd(2, '0');
  return `US$ ${whole},${trimmed}`;
}

/** Latency string with 3 decimals: "2.000" -> "2,000 s". */
export function seconds(value: Decimal | undefined): string {
  return typeof value === 'string' && value !== '' ? `${comma(value)} s` : DASH;
}

export function meanWithSpread(mean: Decimal | undefined, spread: Decimal | undefined): string {
  if (typeof mean !== 'string' || mean === '') return DASH;
  return typeof spread === 'string' && spread !== ''
    ? `${comma(mean)} ± ${comma(spread)}`
    : comma(mean);
}

export function modeLabel(mode: string): string {
  if (mode === 'tools') return 'MCP tools';
  if (mode === 'baseline') return 'Raw data, no tools';
  return mode !== '' ? mode : 'Unknown mode';
}

const CATEGORY_LABELS: Record<string, string> = {
  anomalies: 'Anomalies',
  cashflow: 'Cash flow',
  clients: 'Clients',
  dre: 'DRE',
  expenses: 'Expenses',
  fator_r: 'Fator R',
  multi_step: 'Multi-step',
  receivables: 'Receivables',
  scenario: 'Scenario',
};

/** Display name of a question category. A map, not title case: acronyms stay as they are. */
export function categoryLabel(category: string): string {
  const known = CATEGORY_LABELS[category];
  if (known !== undefined) return known;
  const spaced = category.replace(/_/g, ' ').trim();
  return spaced === '' ? category : spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

export function groupLabel(group: GroupSummary): string {
  return `${group.model} · ${modeLabel(group.mode)}`;
}

export function categoryValue(group: GroupSummary, category: string): Decimal {
  return group.accuracy_by_category?.[category] ?? null;
}

export function categoriesOf(groups: GroupSummary[]): string[] {
  const names = new Set<string>();
  for (const group of groups) {
    for (const name of Object.keys(group.accuracy_by_category ?? {})) names.add(name);
  }
  return [...names].sort((a, b) => a.localeCompare(b));
}

export function uniqueModels(groups: GroupSummary[]): string[] {
  const models: string[] = [];
  for (const group of groups) {
    if (!models.includes(group.model)) models.push(group.model);
  }
  return models;
}
