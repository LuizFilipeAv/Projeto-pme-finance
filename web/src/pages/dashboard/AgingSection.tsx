import { Bar, BarChart, Tooltip, XAxis, YAxis } from 'recharts';
import { ChartFrame } from '../../components/ChartFrame';
import { DataState } from '../../components/DataState';
import { DataTable, type Column } from '../../components/DataTable';
import { EmptyState } from '../../components/EmptyState';
import { useData } from '../../data/useData';
import type { Aging, AgingClient } from '../../data/types';
import { chartReais } from '../../lib/format';
import { ChartTooltip } from './ChartTooltip';
import { asOfLabel, compactBRL } from './dashboardFormat';
import styles from './AgingSection.module.css';

const COMMAND = 'uv run pme-finance-mcp export-site';

type BucketKey = 'not_due' | 'd1_30' | 'd31_60' | 'd61_90' | 'd90_plus';

const BUCKETS: Array<{ key: BucketKey; label: string; color: string }> = [
  { key: 'not_due', label: 'Not due', color: 'var(--ink-2)' },
  { key: 'd1_30', label: '1–30 days', color: 'var(--sky-strong)' },
  { key: 'd31_60', label: '31–60 days', color: 'var(--brand)' },
  { key: 'd61_90', label: '61–90 days', color: 'var(--brand-ink)' },
  { key: 'd90_plus', label: '90+ days', color: 'var(--flame)' },
];

const columns: Column<AgingClient>[] = [
  { id: 'name', label: 'Client', sortValue: (row) => row.name },
  {
    id: 'overdue_invoices',
    label: 'Overdue invoices',
    numeric: true,
    render: (row) => String(row.overdue_invoices),
    sortValue: (row) => row.overdue_invoices,
  },
  {
    id: 'oldest_days_overdue',
    label: 'Oldest days overdue',
    numeric: true,
    render: (row) => String(row.oldest_days_overdue),
    sortValue: (row) => row.oldest_days_overdue,
  },
  {
    id: 'total_overdue',
    label: 'Total overdue',
    numeric: true,
    render: (row) => row.total_overdue.brl,
    sortValue: (row) => row.total_overdue.cents,
  },
];

export function AgingSection() {
  const aging = useData<Aging>('aging.json');

  if (aging.status !== 'ready') {
    return (
      <DataState
        status={aging.status}
        error={aging.status === 'error' ? aging.error : undefined}
        retry={aging.retry}
      />
    );
  }

  const data = aging.data;
  const point: Record<string, string | number> = { name: 'Open receivables' };
  for (const bucket of BUCKETS) {
    point[bucket.key] = chartReais(data[bucket.key]);
    point[`${bucket.key}Brl`] = data[bucket.key].brl;
  }

  const summary = `Stacked bar of open receivables as of ${asOfLabel(data.as_of)}: ${BUCKETS.map(
    (bucket) => `${bucket.label} ${data[bucket.key].brl}`,
  ).join(', ')}.`;

  return (
    <section aria-labelledby="aging-heading" className={styles.section}>
      <div>
        <h2 id="aging-heading">Receivables aging</h2>
        <p className={styles.note}>
          Open receivables as of {asOfLabel(data.as_of)}. Open {data.total_open.brl}; overdue{' '}
          {data.total_overdue.brl}.
        </p>
      </div>

      <figure className={styles.chart}>
        <figcaption className="sr-only">{summary}</figcaption>
        <ChartFrame height={96}>
          {(series) => (
            <BarChart
              layout="vertical"
              data={[point]}
              margin={{ top: 4, right: 8, left: 0, bottom: 0 }}
            >
              <XAxis
                type="number"
                tickFormatter={(value: number) => compactBRL(value)}
                tick={{ fill: 'var(--ink-2)', fontSize: 12 }}
                axisLine={{ stroke: 'var(--rule)' }}
                tickLine={false}
              />
              <YAxis type="category" dataKey="name" hide />
              <Tooltip
                cursor={{ fill: 'var(--surface)' }}
                content={
                  <ChartTooltip
                    rows={BUCKETS.map((bucket) => ({
                      label: bucket.label,
                      key: `${bucket.key}Brl`,
                    }))}
                  />
                }
              />
              {BUCKETS.map((bucket) => (
                <Bar
                  {...series}
                  key={bucket.key}
                  dataKey={bucket.key}
                  name={bucket.label}
                  stackId="aging"
                  fill={bucket.color}
                />
              ))}
            </BarChart>
          )}
        </ChartFrame>
        <dl className={styles.legend}>
          {BUCKETS.map((bucket) => (
            <div key={bucket.key}>
              <dt>
                <span
                  aria-hidden="true"
                  className={styles.swatch}
                  style={{ backgroundColor: bucket.color }}
                />
                {bucket.label}
              </dt>
              <dd className="tabular">{data[bucket.key].brl}</dd>
            </div>
          ))}
        </dl>
      </figure>

      {data.clients.length === 0 ? (
        <EmptyState missing="No invoices are overdue." command={COMMAND} />
      ) : (
        <DataTable
          rows={data.clients}
          columns={columns}
          rowKey={(row) => row.client_id}
          caption="Clients with overdue invoices"
          initialSort={{ id: 'oldest_days_overdue', direction: 'descending' }}
        />
      )}
    </section>
  );
}
