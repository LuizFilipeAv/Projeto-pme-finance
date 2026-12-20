import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { OverviewPage } from '../OverviewPage';
import catalog from './__fixtures__/catalog.json';
import evalsEmpty from './__fixtures__/evals.empty.json';
import evalsReady from './__fixtures__/evals.ready.json';
import evalsNulls from './__fixtures__/evals.nulls.json';

function mockFetch(payloads: Record<string, unknown>) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string | URL) => {
      const url = String(input);
      const key = Object.keys(payloads).find((k) => url.endsWith(k));
      if (!key) return { ok: false, status: 404, json: async () => ({}) };
      return { ok: true, json: async () => payloads[key] };
    }),
  );
}

describe('OverviewPage', () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
    Object.defineProperty(window, 'matchMedia', {
      writable: true,
      value: vi.fn().mockImplementation(() => ({
        matches: true,
        media: '(prefers-reduced-motion: reduce)',
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      })),
    });
  });

  it('renders empty eval state with command and no placeholder numbers', async () => {
    mockFetch({ 'evals.json': evalsEmpty, 'catalog.json': catalog });
    render(
      <MemoryRouter>
        <OverviewPage />
      </MemoryRouter>,
    );

    expect(await screen.findByText(/No eval report has been run yet/i)).toBeTruthy();
    expect(
      screen.getByText('uv run python -m evals.run --provider ollama --subset smoke'),
    ).toBeTruthy();
    expect(screen.queryByText('97%')).toBeNull();
  });

  it('renders headline result from eval report and catalog counts', async () => {
    mockFetch({ 'evals.json': evalsReady, 'catalog.json': catalog });
    render(
      <MemoryRouter>
        <OverviewPage />
      </MemoryRouter>,
    );

    expect(await screen.findByText('llama3.2:3b')).toBeTruthy();
    // Headline values come from the tools_vs_baseline comparisons, not from the groups.
    expect(screen.getAllByText('93%').length).toBeGreaterThan(0);
    expect(screen.getAllByText('55%').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Change with tools: +38,10 pp').length).toBe(1);
    expect(screen.getAllByText('Change with tools: −20,19 pp').length).toBe(1);
    // gemini_vs_local is not a headline: only the two tools_vs_baseline models appear.
    expect(screen.getAllByRole('article').length).toBe(2);
    // The SVG and the narrow-screen list both render it; CSS shows only one.
    expect(screen.getAllByText('9 tools, 3 resources, 2 prompts')).toHaveLength(2);
    expect(
      screen.getByRole('heading', {
        name: /LLMs get the math wrong\. So the math moved into tools\./i,
      }),
    ).toBeTruthy();
  });

  it('shows a dash for a null value in a comparison, never a made-up 0', async () => {
    mockFetch({ 'evals.json': evalsNulls, 'catalog.json': catalog });
    render(
      <MemoryRouter>
        <OverviewPage />
      </MemoryRouter>,
    );

    expect(await screen.findByText('llama3.2:3b')).toBeTruthy();
    expect(screen.getAllByText('—').length).toBe(1);
    expect(screen.getByText('Change with tools: —')).toBeTruthy();
    expect(screen.queryByText('0,00%')).toBeNull();
  });

  it('shows error state when evals fail to load', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: string | URL) => {
        const url = String(input);
        if (url.endsWith('evals.json')) return { ok: false, status: 500, json: async () => ({}) };
        return { ok: true, json: async () => catalog };
      }),
    );
    render(
      <MemoryRouter>
        <OverviewPage />
      </MemoryRouter>,
    );

    expect(await screen.findByRole('alert')).toBeTruthy();
  });

  it('names the server parts without numbers when the catalog is missing', async () => {
    mockFetch({ 'evals.json': evalsEmpty });
    render(
      <MemoryRouter>
        <OverviewPage />
      </MemoryRouter>,
    );

    expect(await screen.findAllByText('tools, resources and prompts')).toHaveLength(2);
  });
});
