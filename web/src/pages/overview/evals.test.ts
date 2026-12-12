import { describe, expect, it } from 'vitest';
import { wholePct } from './evals';

describe('wholePct', () => {
  it('rounds half up from the decimal string', () => {
    expect(wholePct('92.86')).toBe('93%');
    expect(wholePct('92.50')).toBe('93%');
    expect(wholePct('92.49')).toBe('92%');
    expect(wholePct('99.60')).toBe('100%');
    expect(wholePct('0.00')).toBe('0%');
    expect(wholePct('97')).toBe('97%');
  });

  it('keeps null as a dash', () => {
    expect(wholePct(null)).toBe('—');
  });
});
