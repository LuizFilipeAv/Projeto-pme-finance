import { DataState } from '../../components/DataState';
import { EmptyState } from '../../components/EmptyState';
import { Figure, FigureRow } from '../../components/FigureRow';
import { useData } from '../../data/useData';
import type { Aging, CashFlow, IncomeYearly } from '../../data/types';
import { monthLabel, pctBR } from '../../lib/format';
import { asOfLabel, runwayLabel } from './dashboardFormat';
import styles from './KeyFigures.module.css';

const COMMAND = 'uv run pme-finance-mcp export-site';

export function KeyFigures({ year }: { year: string }) {
  const yearly = useData<IncomeYearly>('income_yearly.json');
  const cash = useData<CashFlow>('cash_flow.json');
  const aging = useData<Aging>('aging.json');

  const retry = () => {
    yearly.retry();
    cash.retry();
    aging.retry();
  };

  if (yearly.status !== 'ready' || cash.status !== 'ready' || aging.status !== 'ready') {
    const failed = [yearly, cash, aging].find((state) => state.status === 'error');
    if (failed?.status === 'error') {
      return <DataState status="error" error={failed.error} retry={retry} />;
    }
    return <DataState status="loading" retry={retry} />;
  }

  const statement = yearly.data[year];
  const row = statement?.rows[0];
  if (!statement || !row) {
    return <EmptyState missing={`There is no income statement for ${year}.`} command={COMMAND} />;
  }

  const lastMonth = cash.data.months.filter((month) => month.month.startsWith(`${year}-`)).at(-1);
  const closing = lastMonth ? lastMonth.closing_balance.brl : '—';
  const runway = lastMonth ? runwayLabel(lastMonth.runway_months) : '—';
  const monthName = lastMonth ? monthLabel(lastMonth.month) : year;

  return (
    <section aria-labelledby="key-figures">
      <h2 id="key-figures" className="sr-only">
        Key figures for {year}
      </h2>
      <div className={styles.figures}>
        <FigureRow>
          <Figure label={`Gross revenue · ${year}`} value={row.gross_revenue.brl} />
          <Figure label={`Operating result · ${year}`} value={row.operating_result.brl} />
          <Figure
            label={`Operating margin · ${year}`}
            value={row.operating_margin_pct ? pctBR(row.operating_margin_pct) : '—'}
          />
          <Figure label={`Closing balance · ${monthName}`} value={closing} />
          <Figure label={`Runway · ${monthName}`} value={runway} />
          <Figure
            label={`Overdue · as of ${asOfLabel(aging.data.as_of)}`}
            value={aging.data.total_overdue.brl}
          />
        </FigureRow>
      </div>
    </section>
  );
}
