// Checks the committed public/data files against the types the screens rely on, so a change in
// `pme-finance-mcp export-site` fails here instead of rendering blanks. Values are the seed-42 data.
import { describe, expect, it } from 'vitest';
import agingJson from '../../public/data/aging.json';
import anomaliesJson from '../../public/data/anomalies.json';
import cashJson from '../../public/data/cash_flow.json';
import catalogJson from '../../public/data/catalog.json';
import clientsJson from '../../public/data/clients.json';
import evalsJson from '../../public/data/evals.json';
import fatorJson from '../../public/data/fator_r.json';
import monthlyJson from '../../public/data/income_monthly.json';
import yearlyJson from '../../public/data/income_yearly.json';
import metaJson from '../../public/data/meta.json';
import examplesJson from '../../public/data/tool_examples.json';
import type {
  Aging,
  Anomalies,
  CashFlow,
  Catalog,
  Clients,
  Evals,
  FatorR,
  IncomeMonthly,
  IncomeYearly,
  Meta,
  ToolExamples,
} from './types';

const files: Record<string, unknown> = {
  'aging.json': agingJson,
  'anomalies.json': anomaliesJson,
  'cash_flow.json': cashJson,
  'catalog.json': catalogJson,
  'clients.json': clientsJson,
  'evals.json': evalsJson,
  'fator_r.json': fatorJson,
  'income_monthly.json': monthlyJson,
  'income_yearly.json': yearlyJson,
  'meta.json': metaJson,
  'tool_examples.json': examplesJson,
};

function load<T>(file: string): T {
  return files[file] as T;
}

const isMoney = (v: unknown) =>
  typeof v === 'object' &&
  v !== null &&
  Number.isInteger((v as { cents: unknown }).cents) &&
  typeof (v as { brl: unknown }).brl === 'string';

describe('site data contract', () => {
  it('meta covers the 24 demo months', () => {
    const meta = load<Meta>('meta.json');
    expect(meta.first_month).toBe('2025-01');
    expect(meta.last_month).toBe('2026-12');
    expect(meta.company.name).toBe('Ipê Studio Digital Ltda.');
  });

  it('income files hold monthly and yearly rows with money values', () => {
    const monthly = load<IncomeMonthly>('income_monthly.json');
    expect(monthly.rows).toHaveLength(24);
    expect(isMoney(monthly.rows[0].gross_revenue)).toBe(true);
    const yearly = load<IncomeYearly>('income_yearly.json');
    expect(Object.keys(yearly)).toEqual(['2025', '2026']);
    expect(yearly['2025'].rows[0].gross_revenue.cents).toBe(139_530_000);
  });

  it('cash flow flags February 2026 as the only month under one month of runway', () => {
    const cash = load<CashFlow>('cash_flow.json');
    expect(cash.months).toHaveLength(24);
    expect(cash.months_below_one_month_runway).toEqual(['2026-02']);
    expect(cash.months.find((m) => m.month === '2026-02')?.runway_months).toBe('0.62');
  });

  it('clients, aging, Fator R and anomalies match the planted scenarios', () => {
    const clients = load<Clients>('clients.json');
    expect(clients.largest_revenue_share_pct).toBe('30.37');
    expect(clients.negative_margin_clients.map((c) => c.client_id)).toEqual(['C07']);
    const aging = load<Aging>('aging.json');
    expect(aging.clients.find((c) => c.client_id === 'C11')?.overdue_invoices).toBe(6);
    const fator = load<FatorR>('fator_r.json');
    expect(fator.annex_changes).toEqual([{ month: '2026-07', from_annex: 'V', to_annex: 'III' }]);
    const anomalies = load<Anomalies>('anomalies.json');
    expect(anomalies.anomalies.length).toBe(
      Object.values(anomalies.counts_by_type).reduce((a, b) => a + b, 0),
    );
  });

  it('catalog and examples cover the nine tools', () => {
    const catalog = load<Catalog>('catalog.json');
    expect(catalog.tools).toHaveLength(9);
    const examples = load<ToolExamples>('tool_examples.json');
    expect(examples.map((e) => e.tool)).toEqual(catalog.tools.map((t) => t.name));
    expect(examples.every((e) => e.output.provenance?.tool === e.tool)).toBe(true);
  });

  it('evals is either empty or ready', () => {
    const evals = load<Evals>('evals.json');
    expect(['empty', 'ready']).toContain(evals.status);
  });
});
