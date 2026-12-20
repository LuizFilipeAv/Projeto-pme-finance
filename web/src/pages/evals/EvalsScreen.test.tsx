import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { EvalsScreen } from './EvalsScreen';
import { EvalsReport } from './EvalsReport';
import type { EvalTrace } from '../../data/types';
import type { EvalReport } from './types';
import raw from './__fixtures__/sample-report.fixture.json';

const fixture = raw as unknown as { status: 'ready'; report: EvalReport; traces: EvalTrace[] };

function mockFetch(body: unknown, ok = true) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => ({ ok, json: async () => body })),
  );
}

function renderScreen(path = '/evals') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <EvalsScreen />
    </MemoryRouter>,
  );
}

function renderReport(path = '/evals') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <EvalsReport report={fixture.report} traces={fixture.traces} />
    </MemoryRouter>,
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('EvalsScreen', () => {
  it('shows what is measured and how to run the evals when the report is empty', async () => {
    mockFetch({ status: 'empty' });
    renderScreen();
    expect(
      await screen.findByRole('heading', { name: 'What the eval suite measures' }),
    ).toBeTruthy();
    expect(screen.getByText(/42-question golden set/)).toBeTruthy();
    expect(screen.getByText(/uv run python -m evals\.run/)).toBeTruthy();
    expect(screen.getByText(/uv run python -m evals\.report/)).toBeTruthy();
    expect(screen.queryByText('92,86%')).toBeNull();
  });

  it('shows the loading failure with a retry action', async () => {
    mockFetch({}, false);
    renderScreen();
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toContain('Could not load evals.json.');
    expect(within(alert).getByRole('button', { name: 'Retry' })).toBeTruthy();
  });

  it('renders the ready report from the data file', async () => {
    mockFetch(fixture);
    renderScreen();
    expect((await screen.findAllByText('92,86%')).length).toBeGreaterThan(0);
    expect(screen.getByText('R$ 48.210,00')).toBeTruthy();
    expect(screen.getByRole('heading', { name: 'Raw data vs MCP tools' })).toBeTruthy();
  });
});

describe('EvalsReport', () => {
  it('shows the judge warning and coverage when the judge has not run', () => {
    const report = {
      ...fixture.report,
      judge: { judged: 0, eligible: 500 },
      warnings: ['Judge not run: GEMINI_API_KEY is not set; judge scores are null.'],
    };
    render(
      <MemoryRouter>
        <EvalsReport report={report} traces={fixture.traces} />
      </MemoryRouter>,
    );
    const notice = screen.getByRole('complementary', { name: 'Judge status' });
    expect(notice.textContent).toContain('0 of 500 traces scored');
    expect(notice.textContent).toContain('Judge not run');
  });

  it('shows no judge notice when the judge scored traces and there are no warnings', () => {
    const report = { ...fixture.report, judge: { judged: 10, eligible: 10 }, warnings: [] };
    render(
      <MemoryRouter>
        <EvalsReport report={report} traces={fixture.traces} />
      </MemoryRouter>,
    );
    expect(screen.queryByRole('complementary', { name: 'Judge status' })).toBeNull();
  });

  it('shows the report-calculated changes, the cost note and the real vs estimated cost', () => {
    renderReport();
    expect(screen.getByText('+38,10 pp')).toBeTruthy();
    expect(screen.getByText('−20,19 pp')).toBeTruthy();
    expect(screen.getByRole('heading', { name: 'About this report' })).toBeTruthy();
    expect(screen.getByText(/estimated_cost_per_question_usd is an estimate/)).toBeTruthy();
    expect(screen.getByText('Cost per question, real')).toBeTruthy();
    expect(screen.getByText('Cost per question, estimate if paid')).toBeTruthy();
    // Real cost is zero; the estimate keeps its decimals.
    expect(screen.getAllByText('US$ 0,00').length).toBeGreaterThan(0);
    expect(screen.getAllByText('US$ 0,0018').length).toBeGreaterThan(0);
    expect(screen.getAllByText('16,400 s').length).toBeGreaterThan(0);
  });

  it('shows a dash for null fields instead of inventing a number', () => {
    const report: EvalReport = structuredClone(fixture.report);
    report.judge_agreement_pct = null;
    report.groups[1].judge_mean = null;
    report.groups[1].judge_std = null;
    report.groups[1].tool_selection_pct = null;
    report.groups[1].accuracy_by_category.dre = null;
    report.comparisons = [];
    render(
      <MemoryRouter>
        <EvalsReport report={report} traces={fixture.traces} />
      </MemoryRouter>,
    );
    const row = screen.getByRole('row', { name: /^Tool selection/ });
    expect(within(row).getAllByText('—').length).toBeGreaterThan(0);
    expect(screen.getByText(/— \(10 labels\)/)).toBeTruthy();
    // Without a comparison the change cells read "—", never a computed delta.
    expect(screen.queryByText('+38,10 pp')).toBeNull();
  });

  it('shows the judge mean per model and mode, the calibration and the caveat', () => {
    const report: EvalReport = structuredClone(fixture.report);
    report.judge = {
      judged: 500,
      eligible: 500,
      model: 'gemini-3.5-flash-lite',
      partial: false,
      agreement: {
        n: 10,
        exact_pct: '60.00',
        within_one_pct: '100.00',
        mean_abs_diff: '0.40',
        quadratic_weighted_kappa: '0.765',
      },
    };
    report.warnings = [];
    render(
      <MemoryRouter>
        <EvalsReport report={report} traces={fixture.traces} />
      </MemoryRouter>,
    );
    const section = screen.getByRole('region', { name: 'LLM judge scores' });
    for (const group of report.groups) {
      const row = within(section).getByRole('row', {
        name: new RegExp(
          `^${group.model.replace(/[.]/g, '\\.')} · .*${group.judge_mean?.replace('.', ',')}`,
        ),
      });
      expect(row.textContent).toContain(
        `${group.judge_mean?.replace('.', ',')} ± ${group.judge_std?.replace('.', ',')}`,
      );
    }
    // The judge mean lives only in this section, not in the model table.
    for (const group of report.groups) {
      const text = `${group.judge_mean?.replace('.', ',')} ± ${group.judge_std?.replace('.', ',')}`;
      expect(screen.getAllByText(text)).toHaveLength(1);
    }
    expect(section.textContent).toContain('10 human labels');
    expect(section.textContent).toContain('100,00%');
    expect(section.textContent).toContain('60,00%');
    expect(section.textContent).toContain('0,765');
    expect(section.textContent).toContain('does not detect invented numbers');
    expect(section.textContent).toContain('Deterministic accuracy');
  });

  it('hides the judge section and the judge row when the report has no judge scores', () => {
    const report: EvalReport = structuredClone(fixture.report);
    for (const group of report.groups) {
      group.judge_mean = null;
      group.judge_std = null;
    }
    render(
      <MemoryRouter>
        <EvalsReport report={report} traces={fixture.traces} />
      </MemoryRouter>,
    );
    expect(screen.queryByRole('region', { name: 'LLM judge scores' })).toBeNull();
  });

  it('opens a trace from the URL query and shows its tool calls and answer', () => {
    renderReport('/evals?q=q031&m=llama3.2%3A3b&mode=tools');
    expect(
      screen.getByRole('heading', {
        name: /Fator R de julho de 2026 mantém a empresa no Anexo III/,
      }),
    ).toBeTruthy();
    expect(screen.getByText('compute_fator_r')).toBeTruthy();
    expect(screen.getByText('2 / 2')).toBeTruthy();
    expect(screen.getByText(/Sim\. Em 2026-07 o Fator R ficou acima do limite/)).toBeTruthy();
  });
});
