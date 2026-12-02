import { pctBR } from '../../lib/format';
import type { EvalReport, GroupSummary, NumericValue } from './types';

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

export function asNumber(value: unknown): number | null {
  if (typeof value === 'number') return Number.isFinite(value) ? value : null;
  if (typeof value === 'string' && value.trim() !== '') {
    const number = Number(value);
    return Number.isFinite(number) ? number : null;
  }
  return null;
}

export function groupsOf(report: EvalReport | unknown): GroupSummary[] {
  if (!isRecord(report)) return [];
  for (const key of ['groups', 'summaries', 'results']) {
    const value = report[key];
    if (Array.isArray(value)) {
      return value.filter(isRecord).map((item) => item as GroupSummary);
    }
    if (isRecord(value)) {
      return Object.values(value)
        .filter(isRecord)
        .map((item) => item as GroupSummary);
    }
  }
  return [];
}

export function pct(value: unknown): string {
  const number = asNumber(value);
  return number === null ? '—' : pctBR(number.toFixed(2));
}

export function decimal(value: unknown, digits = 1): string {
  const number = asNumber(value);
  return number === null ? '—' : number.toFixed(digits).replace('.', ',');
}

export function integer(value: unknown): string {
  const number = asNumber(value);
  return number === null ? '—' : new Intl.NumberFormat('en-US').format(number);
}

export function usd(value: unknown): string {
  const number = asNumber(value);
  if (number === null) return '—';
  if (number === 0) return '$0.00';
  return number < 0.01 ? `$${number.toFixed(4)}` : `$${number.toFixed(2)}`;
}

export function seconds(value: unknown): string {
  const number = asNumber(value);
  return number === null ? '—' : `${number.toFixed(2)} s`;
}

export function meanWithSpread(mean: unknown, spread: unknown): string {
  const value = asNumber(mean);
  if (value === null) return '—';
  const deviation = asNumber(spread);
  return deviation === null
    ? value.toFixed(2).replace('.', ',')
    : `${value.toFixed(2).replace('.', ',')} ± ${deviation.toFixed(2).replace('.', ',')}`;
}

export function modeLabel(mode: unknown): string {
  if (mode === 'tools') return 'MCP tools';
  if (mode === 'baseline') return 'Raw data, no tools';
  return typeof mode === 'string' && mode !== '' ? mode : 'Unknown mode';
}

export function isToolsMode(mode: unknown): boolean {
  return typeof mode === 'string' && mode.toLowerCase().includes('tool');
}

export function isBaselineMode(mode: unknown): boolean {
  return typeof mode === 'string' && /base|raw/.test(mode.toLowerCase());
}

export function groupLabel(group: GroupSummary): string {
  const model =
    typeof group.model === 'string' && group.model !== '' ? group.model : 'Unknown model';
  return group.mode ? `${model} · ${modeLabel(group.mode)}` : model;
}

export function categoryValue(group: GroupSummary, category: string): NumericValue {
  const table = group.accuracy_by_category;
  if (!isRecord(table)) return null;
  const value = table[category];
  if (isRecord(value)) {
    const inner = value.numeric_accuracy_pct ?? value.accuracy_pct ?? value.pct ?? null;
    return inner as NumericValue;
  }
  return value as NumericValue;
}

export function categoriesOf(groups: GroupSummary[]): string[] {
  const names = new Set<string>();
  for (const group of groups) {
    if (isRecord(group.accuracy_by_category)) {
      for (const name of Object.keys(group.accuracy_by_category)) names.add(name);
    }
  }
  return [...names].sort((a, b) => a.localeCompare(b));
}

export function uniqueModels(groups: GroupSummary[]): string[] {
  const models: string[] = [];
  for (const group of groups) {
    if (typeof group.model === 'string' && group.model !== '' && !models.includes(group.model)) {
      models.push(group.model);
    }
  }
  return models;
}
