import { Area, AreaChart, CartesianGrid, ReferenceLine, Tooltip, XAxis, YAxis } from 'recharts';
import { ChartFrame } from '../../components/ChartFrame';
import { DataState } from '../../components/DataState';
import { EmptyState } from '../../components/EmptyState';
import { useData } from '../../data/useData';
import type { CashFlow, CashFlowMonth } from '../../data/types';
import { chartReais, monthLabel } from '../../lib/format';
import { ChartTooltip } from './ChartTooltip';
import { compactBRL, decimalBR } from './dashboardFormat';
import styles from './CashSection.module.css';

const COMMAND = 'uv run pme-finance-mcp export-site';

function runwayText(month: CashFlowMonth): string {
  return month.runway_months === null ? '—' : `${decimalBR(month.runway_months)} months`;
}

export function CashSection() {
  const cash = useData<CashFlow>('cash_flow.json');

  if (cash.status !== 'ready') {
    return (
      <DataState
        status={cash.status}
        error={cash.status === 'error' ? cash.error : undefined}
        retry={cash.retry}
      />
    );
  }

  if (cash.data.months.length === 0) {
    return <EmptyState missing="There is no cash flow data." command={COMMAND} />;
  }

  const chartData = cash.data.months.map((month) => ({
    label: monthLabel(month.month),
    balance: chartReais(month.closing_balance),
    balanceBrl: month.closing_balance.brl,
    runwayText: runwayText(month),
    lowRunway: cash.data.months_below_one_month_runway.includes(month.month),
  }));

  const lowMonths = cash.data.months.filter((month) =>
    cash.data.months_below_one_month_runway.includes(month.month),
  );
  const lowest = cash.data.months.find((month) => month.month === cash.data.lowest_runway_month);

  const summary = lowest
    ? `Area chart of month-end cash balance from ${monthLabel(cash.data.start)} to ${monthLabel(cash.data.end)}. Lowest runway: ${monthLabel(lowest.month)} with ${runwayText(lowest)} of fixed cost.`
    : `Area chart of month-end cash balance from ${monthLabel(cash.data.start)} to ${monthLabel(cash.data.end)}.`;

  return (
    <section aria-labelledby="cash-heading" className={styles.section}>
      <div>
        <h2 id="cash-heading">Cash and runway</h2>
        <p className={styles.note}>
          Month-end balance over the whole period. A dashed line marks each month below one month of
          fixed cost.
        </p>
      </div>

      <figure className={styles.chart}>
        <figcaption className="sr-only">{summary}</figcaption>
        <ChartFrame height={300}>
          {(series) => (
            <AreaChart data={chartData} margin={{ top: 24, right: 16, left: 0, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke="var(--rule)" />
              <XAxis
                dataKey="label"
                interval={2}
                tickFormatter={(value: string) => `${value.slice(0, 3)} ${value.slice(-2)}`}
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
                cursor={{ stroke: 'var(--rule)' }}
                content={
                  <ChartTooltip
                    rows={[
                      { label: 'Closing balance', key: 'balanceBrl' },
                      { label: 'Runway', key: 'runwayText' },
                    ]}
                  />
                }
              />
              <Area
                {...series}
                type="monotone"
                dataKey="balance"
                name="Closing balance"
                stroke="var(--brand)"
                strokeWidth={2}
                fill="var(--brand)"
                fillOpacity={0.12}
              />
              {lowMonths.map((month) => (
                <ReferenceLine
                  key={month.month}
                  x={monthLabel(month.month)}
                  stroke="var(--negative)"
                  strokeDasharray="4 4"
                  label={{
                    value: `${monthLabel(month.month)} · ${runwayText(month)} of fixed cost`,
                    position: 'insideTopLeft',
                    fill: 'var(--negative)',
                    fontSize: 12,
                  }}
                />
              ))}
            </AreaChart>
          )}
        </ChartFrame>
      </figure>

      {lowMonths.length > 0 ? (
        <p className={styles.low}>
          Below one month of fixed cost:{' '}
          {lowMonths.map((month) => `${monthLabel(month.month)} · ${runwayText(month)}`).join('; ')}
        </p>
      ) : null}
    </section>
  );
}
