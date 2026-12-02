import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { EvalsScreen } from './EvalsScreen';
import { EvalsReport } from './EvalsReport';
import fixture from './__fixtures__/sample-report.fixture.json';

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
