import { fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import type { EvalTrace } from '../../data/types';
import { EvalsReport } from './EvalsReport';
import { categoryLabel } from './metrics';
import type { EvalReport, GroupSummary } from './types';
import raw from './__fixtures__/sample-report.fixture.json';

// Data shaped like the real export: 2 models x 2 modes x 42 questions = 168 traces, a report that
// counts invented figures, and snake_case category keys.
const MODELS = ['gemini-3.5-flash-lite', 'qwen3:4b-instruct'];
const MODES = ['baseline', 'tools'];
const CATEGORIES = [
  'anomalies',
  'cashflow',
  'clients',
  'dre',
  'expenses',
  'fator_r',
  'multi_step',
  'receivables',
  'scenario',
];

function realShapedTraces(): EvalTrace[] {
  const traces: EvalTrace[] = [];
  for (const model of MODELS) {
    for (const mode of MODES) {
      for (let index = 1; index <= 42; index += 1) {
        const id = `q${String(index).padStart(3, '0')}`;
        const invented =
          mode === 'baseline' && index === 1 ? ['R$ 1.259.980,00', '1259980.00'] : [];
        traces.push({
          question_id: id,
          question: `Question ${id}`,
          category: CATEGORIES[index % CATEGORIES.length],
          model,
          mode,
          final_text: `Answer ${id}`,
          tool_calls: [],
          numeric_correct: 0,
          numeric_total: 1,
          invented,
        });
      }
    }
  }
  return traces;
}

function realShapedReport(inventedFigures: number): EvalReport {
  const base = (raw as unknown as { report: EvalReport }).report;
  const groups: GroupSummary[] = MODELS.flatMap((model) =>
    MODES.map((mode) => ({
      ...base.groups[0],
      model,
      mode: mode as GroupSummary['mode'],
      invented_figures: inventedFigures,
      accuracy_by_category: Object.fromEntries(CATEGORIES.map((name) => [name, '50.00'])),
    })),
  );
  return { ...base, groups, comparisons: [] };
}

function renderReport(report: EvalReport, traces: EvalTrace[], path = '/evals') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <EvalsReport report={report} traces={traces} />
    </MemoryRouter>,
  );
}

describe('Evals with real-shaped data', () => {
  it('lists the invented figures from the traces', () => {
    renderReport(realShapedReport(3), realShapedTraces());
    const section = screen.getByRole('region', { name: 'Invented figures' });
    expect(within(section).queryByText('No invented figures in this report.')).toBeNull();
    expect(within(section).getAllByText('R$ 1.259.980,00')).toHaveLength(2);
    expect(within(section).getAllByText('1259980.00')).toHaveLength(2);
  });

  it('never says "No invented figures" when the report counts some but has no traces', () => {
    renderReport(realShapedReport(3), []);
    const section = screen.getByRole('region', { name: 'Invented figures' });
    expect(section.textContent).not.toContain('No invented figures in this report.');
    expect(section.textContent).toContain('The report counts invented figures');
    const counts = within(section).getByRole('list', {
      name: 'Invented figures counted by the report',
    });
    expect(within(counts).getAllByRole('listitem')).toHaveLength(4);
  });

  it('says "No invented figures" only when the report counts none', () => {
    renderReport(realShapedReport(0), []);
    const section = screen.getByRole('region', { name: 'Invented figures' });
    expect(section.textContent).toContain('No invented figures in this report.');
  });

  it('shows 168 traces and filters them', () => {
    renderReport(realShapedReport(3), realShapedTraces());
    expect(screen.getByText('168 traces')).toBeTruthy();
    fireEvent.change(screen.getByLabelText('Model'), { target: { value: 'qwen3:4b-instruct' } });
    expect(screen.getByText('84 traces')).toBeTruthy();
    fireEvent.change(screen.getByLabelText('Mode'), { target: { value: 'tools' } });
    expect(screen.getByText('42 traces')).toBeTruthy();
    fireEvent.change(screen.getByLabelText('Category'), { target: { value: 'dre' } });
    expect(screen.getByText('5 traces')).toBeTruthy();
    expect(screen.queryByText('No traces match these filters.')).toBeNull();
  });

  it('says the data file has no traces instead of a failed filter', () => {
    renderReport(realShapedReport(3), []);
    const section = screen.getByRole('region', { name: 'Trace explorer' });
    expect(section.textContent).toContain('This data file has no traces');
    expect(section.textContent).not.toContain('No traces match these filters.');
    expect(within(section).queryByLabelText('Model')).toBeNull();
  });

  it('writes acronyms and names from a label map', () => {
    expect(categoryLabel('dre')).toBe('DRE');
    expect(categoryLabel('fator_r')).toBe('Fator R');
    expect(categoryLabel('multi_step')).toBe('Multi-step');
    expect(categoryLabel('cashflow')).toBe('Cash flow');
    expect(categoryLabel('some_new_one')).toBe('Some new one');
    renderReport(realShapedReport(3), realShapedTraces());
    const table = screen.getByRole('table', {
      name: 'Numeric accuracy by question category and eval group',
    });
    expect(within(table).getByRole('rowheader', { name: 'DRE' })).toBeTruthy();
    expect(within(table).getByRole('rowheader', { name: 'Fator R' })).toBeTruthy();
    expect(within(table).queryByRole('rowheader', { name: 'Dre' })).toBeNull();
  });

  it('labels every cell of the headline table for the stacked narrow layout', () => {
    renderReport(realShapedReport(3), realShapedTraces());
    const table = screen.getByRole('table', {
      name: /Numeric accuracy and invented figures for each model/,
    });
    const body = table.querySelectorAll('tbody td');
    expect(body.length).toBeGreaterThan(0);
    for (const cell of body) expect(cell.getAttribute('data-label')).toBeTruthy();
  });
});
