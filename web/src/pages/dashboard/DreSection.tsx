import { Bar, BarChart, CartesianGrid, Cell, Tooltip, XAxis, YAxis } from 'recharts';
import { ChartFrame } from '../../components/ChartFrame';
import { DataState } from '../../components/DataState';
import { EmptyState } from '../../components/EmptyState';
import { useData } from '../../data/useData';
import type { IncomeMonthly, IncomeRow, IncomeYearly } from '../../data/types';
import { chartReais, monthLabel, pctBR, signed } from '../../lib/format';
import { ChartTooltip } from './ChartTooltip';
import { compactBRL, humanize } from './dashboardFormat';
import styles from './DreSection.module.css';

const COMMAND = 'uv run pme-finance-mcp export-site';

export function DreSection({ year }: { year: string }) {
  const monthly = useData<IncomeMonthly>('income_monthly.json');
  const yearly = useData<IncomeYearly>('income_yearly.json');

  const retry = () => {
    monthly.retry();
    yearly.retry();
  };

  if (monthly.status !== 'ready' || yearly.status !== 'ready') {
    const failed = [monthly, yearly].find((state) => state.status === 'error');
    if (failed?.status === 'error') {
      return <DataState status="error" error={failed.error} retry={retry} />;
    }
    return <DataState status="loading" retry={retry} />;
  }

  const statement = yearly.data[year];
  const total = statement?.rows[0];
  const months = monthly.data.rows.filter((row) => row.period.startsWith(`${year}-`));
  if (!total || months.length === 0) {
    return <EmptyState missing={`There is no income statement for ${year}.`} command={COMMAND} />;
  }

  const chartData = months.map((row) => ({
    label: monthLabel(row.period),
    gross: chartReais(row.gross_revenue),
    grossBrl: row.gross_revenue.brl,
    result: chartReais(row.operating_result),
    resultBrl: row.operating_result.brl,
  }));

  const categories = Object.entries(total.operating_expenses_by_category).sort(
    ([, first], [, second]) => second.cents - first.cents,
  );

  return (
    <section aria-labelledby="dre-heading" className={styles.section}>
      <div>
        <h2 id="dre-heading">DRE (income statement)</h2>
        <p className={styles.note}>Monthly gross revenue and operating result for {year}.</p>
      </div>

      <figure className={styles.chart}>
        <figcaption className="sr-only">
          Column chart of monthly gross revenue and operating result for {year}. The table below
          lists the annual totals.
        </figcaption>
        <ChartFrame height={280}>
          {(series) => (
            <BarChart data={chartData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke="var(--rule)" />
              <XAxis
                dataKey="label"
                tickFormatter={(value: string) => value.split(' ')[0]}
                tick={{ fill: 'var(--ink-2)', fontSize: 12 }}
                axisLine={{ stroke: 'var(--rule)' }}
                tickLine={false}
              />
              <YAxis
                tickFormatter={(value: number) => compactBRL(value)}
                tick={{ fill: 'var(--ink-2)', fontSize: 12 }}
                axisLine={false}
                tickLine={false}
                width={72}
              />
              <Tooltip
                cursor={{ fill: 'var(--surface)' }}
                content={
                  <ChartTooltip
                    rows={[
                      { label: 'Gross revenue', key: 'grossBrl' },
                      { label: 'Operating result', key: 'resultBrl' },
                    ]}
                  />
                }
              />
              <Bar {...series} dataKey="gross" name="Gross revenue" fill="var(--brand)" />
              <Bar {...series} dataKey="result" name="Operating result">
                {chartData.map((row) => (
                  <Cell
                    key={row.label}
                    fill={row.result < 0 ? 'var(--negative)' : 'var(--positive)'}
                  />
                ))}
              </Bar>
            </BarChart>
          )}
        </ChartFrame>
      </figure>

      <DreTable total={total} year={year} categories={categories} />
    </section>
  );
}

function DreTable({
  total,
  year,
  categories,
}: {
  total: IncomeRow;
  year: string;
  categories: Array<[string, IncomeRow['operating_expenses']]>;
}) {
  return (
    <div className="table-wrap">
      <table>
        <caption className="sr-only">DRE for {year}</caption>
        <thead>
          <tr>
            <th scope="col">Line</th>
            <th scope="col" className="numeric">
              Amount
            </th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">Gross revenue</th>
            <td className="numeric tabular">{signed(total.gross_revenue.brl)}</td>
          </tr>
          <tr>
            <th scope="row">Simples tax</th>
            <td className="numeric tabular">{signed(total.simples_tax.brl)}</td>
          </tr>
          <tr>
            <th scope="row">Net revenue</th>
            <td className="numeric tabular">{signed(total.net_revenue.brl)}</td>
          </tr>
          <tr>
            <th scope="row">Cost of services</th>
            <td className="numeric tabular">{signed(total.cost_of_services.brl)}</td>
          </tr>
          <tr>
            <th scope="row">Operating expenses</th>
            <td className="numeric tabular">{signed(total.operating_expenses.brl)}</td>
          </tr>
          {categories.map(([category, money]) => (
            <tr key={category}>
              <th scope="row" className={styles.category}>
                {humanize(category)}
              </th>
              <td className="numeric tabular">{signed(money.brl)}</td>
            </tr>
          ))}
          <tr className={styles.result}>
            <th scope="row">Operating result</th>
            <td className="numeric tabular">{signed(total.operating_result.brl)}</td>
          </tr>
          <tr>
            <th scope="row">Operating margin</th>
            <td className="numeric tabular">
              {total.operating_margin_pct ? signed(pctBR(total.operating_margin_pct)) : '—'}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  );
}
