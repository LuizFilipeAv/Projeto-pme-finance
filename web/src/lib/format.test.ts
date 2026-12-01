import { describe, expect, it } from 'vitest';
import { chartReais, monthLabel, pctBR, signed } from './format';
describe('formatters', () => {
  it('formats display values', () => {
    expect(pctBR('25.73')).toBe('25,73%');
    expect(signed('-R$ 12,00')).toBe('−R$ 12,00');
    expect(monthLabel('2026-03')).toBe('Mar 2026');
    expect(chartReais({ cents: 1234, brl: 'R$ 12,34' })).toBe(12.34);
  });
});
