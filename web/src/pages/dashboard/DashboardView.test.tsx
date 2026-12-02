import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AgingSection } from './AgingSection';
import { DashboardView } from './DashboardView';
import agingJson from './__fixtures__/aging.json';
import anomaliesJson from './__fixtures__/anomalies.json';
import cashJson from './__fixtures__/cash_flow.json';
import clientsJson from './__fixtures__/clients.json';
import fatorJson from './__fixtures__/fator_r.json';
import monthlyJson from './__fixtures__/income_monthly.json';
import yearlyJson from './__fixtures__/income_yearly.json';
import metaJson from './__fixtures__/meta.json';

const files: Record<string, unknown> = {
  'aging.json': agingJson,
  'anomalies.json': anomaliesJson,
  'cash_flow.json': cashJson,
  'clients.json': clientsJson,
  'fator_r.json': fatorJson,
  'income_monthly.json': monthlyJson,
  'income_yearly.json': yearlyJson,
  'meta.json': metaJson,
};

function mockFetch(overrides: Record<string, unknown> = {}) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const file = String(input).split('/data/').at(-1) ?? '';
    const body = overrides[file] ?? files[file];
    if (body === undefined) {
      return { ok: false, status: 404, json: async () => ({}) };
    }
    return { ok: true, status: 200, json: async () => body };
  });
  vi.stubGlobal('fetch', fetchMock);
}

class ResizeObserverMock {
  observe() {}
  unobserve() {}
  disconnect() {}
}

beforeEach(() => {
  vi.stubGlobal('ResizeObserver', ResizeObserverMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('DashboardView', () => {
  it('renders the dashboard from the site data', async () => {
    mockFetch();
    render(<DashboardView />);

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Ipê Studio Digital' }),
    ).toBeTruthy();
    expect((await screen.findAllByText('R$ 1.365.580,00')).length).toBeGreaterThan(0);
    expect((await screen.findAllByText('Studio Pilates Equilíbrio')).length).toBeGreaterThan(0);
    expect(await screen.findByRole('heading', { name: 'Anomalies' })).toBeTruthy();
  });

  it('switches the year used by the figures and the DRE', async () => {
    mockFetch();
    render(<DashboardView />);

    const button = await screen.findByRole('button', { name: '2025' });
    fireEvent.click(button);

    expect(button.getAttribute('aria-pressed')).toBe('true');
    expect((await screen.findAllByText('R$ 1.395.300,00')).length).toBeGreaterThan(0);
  });

  it('shows an error state when a data file fails', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const file = String(input).split('/data/').at(-1) ?? '';
        if (file === 'aging.json') {
          return { ok: false, status: 500, json: async () => ({}) };
        }
        return { ok: true, status: 200, json: async () => files[file] };
      }),
    );

    render(<DashboardView />);

    expect((await screen.findAllByText(/Could not load aging\.json/)).length).toBeGreaterThan(0);
  });

  it('shows an empty state when no invoices are overdue', async () => {
    mockFetch({ 'aging.json': { ...agingJson, clients: [] } });
    render(<AgingSection />);

    expect(await screen.findByText('No invoices are overdue.')).toBeTruthy();
  });
});
