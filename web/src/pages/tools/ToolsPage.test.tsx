import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Catalog, ToolExamples } from '../../data/types';
import { ToolsPage } from '../ToolsPage';
import { catalogFixture, examplesFixture } from './__fixtures__/catalog';

function stubFetch(catalog: Catalog, examples: ToolExamples) {
  vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
    const url = String(input);
    const body = url.endsWith('catalog.json') ? catalog : examples;
    return Promise.resolve({ ok: true, json: () => Promise.resolve(body) } as Response);
  });
}

function renderPage() {
  render(
    <MemoryRouter initialEntries={['/tools']}>
      <ToolsPage />
    </MemoryRouter>,
  );
}

describe('ToolsPage', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('renders the catalog, a real example value and every section', async () => {
    stubFetch(catalogFixture, examplesFixture);
    renderPage();

    expect(await screen.findByRole('heading', { name: 'compute_fator_r' })).toBeTruthy();
    expect(screen.getByText('FatorRReport')).toBeTruthy();
    expect(screen.getByText('"30.37"')).toBeTruthy();
    expect(screen.getByText('This tool takes no parameters.')).toBeTruthy();
    expect(screen.getByRole('heading', { name: 'Resources' })).toBeTruthy();
    expect(screen.getByRole('heading', { name: 'Prompts' })).toBeTruthy();
    expect(screen.getByRole('heading', { name: 'Connect' })).toBeTruthy();
    expect(screen.getByRole('link', { name: 'compute_fator_r' }).getAttribute('href')).toBe(
      '#/tools?tool=compute_fator_r',
    );
  });

  it('shows the empty state when the catalog has no tools', async () => {
    stubFetch({ tools: [], resources: [], prompts: [] }, []);
    renderPage();

    expect(await screen.findByText('No tool catalog is available.')).toBeTruthy();
    expect(screen.getByText('uv run pme-finance-mcp export-site')).toBeTruthy();
  });

  it('shows the error state with a retry action', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue({
      ok: false,
      status: 500,
      json: () => Promise.resolve({}),
    } as Response);
    renderPage();

    expect(await screen.findByRole('alert')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Retry' })).toBeTruthy();
  });
});
