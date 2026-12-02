import { DataState } from '../../components/DataState';
import { DataTable, type Column } from '../../components/DataTable';
import { EmptyState } from '../../components/EmptyState';
import { useData } from '../../data/useData';
import type { ClientMargin, Clients } from '../../data/types';
import { pctBR, signed } from '../../lib/format';
import styles from './ClientsSection.module.css';

const COMMAND = 'uv run pme-finance-mcp export-site';

function negativeClass(value: number): string | undefined {
  return value < 0 ? styles.negative : undefined;
}

const columns: Column<ClientMargin>[] = [
  { id: 'name', label: 'Client', sortValue: (row) => row.name },
  {
    id: 'revenue',
    label: 'Revenue',
    numeric: true,
    render: (row) => row.revenue.brl,
    sortValue: (row) => row.revenue.cents,
  },
  {
    id: 'allocated_cost',
    label: 'Allocated cost',
    numeric: true,
    render: (row) => row.allocated_cost.brl,
    sortValue: (row) => row.allocated_cost.cents,
  },
  {
    id: 'margin',
    label: 'Margin',
    numeric: true,
    render: (row) => (
      <span className={negativeClass(row.margin.cents)}>{signed(row.margin.brl)}</span>
    ),
    sortValue: (row) => row.margin.cents,
  },
  {
    id: 'margin_pct',
    label: 'Margin %',
    numeric: true,
    render: (row) =>
      row.margin_pct === null ? (
        '—'
      ) : (
        <span className={negativeClass(Number(row.margin_pct))}>
          {signed(pctBR(row.margin_pct))}
        </span>
      ),
    sortValue: (row) => (row.margin_pct === null ? null : Number(row.margin_pct)),
  },
  {
    id: 'revenue_share_pct',
    label: 'Revenue share',
    numeric: true,
    render: (row) => (row.revenue_share_pct === null ? '—' : pctBR(row.revenue_share_pct)),
    sortValue: (row) => (row.revenue_share_pct === null ? null : Number(row.revenue_share_pct)),
  },
];

export function ClientsSection() {
  const clients = useData<Clients>('clients.json');

  if (clients.status !== 'ready') {
    return (
      <DataState
        status={clients.status}
        error={clients.status === 'error' ? clients.error : undefined}
        retry={clients.retry}
      />
    );
  }

  if (clients.data.clients.length === 0) {
    return <EmptyState missing="There are no client margins." command={COMMAND} />;
  }

  const largest = clients.data.clients.find(
    (client) => client.client_id === clients.data.largest_client_id,
  );

  return (
    <section aria-labelledby="clients-heading" className={styles.section}>
      <div>
        <h2 id="clients-heading">Clients</h2>
        <p className={styles.note}>
          Revenue, allocated cost and margin over the whole period, sorted by revenue.
        </p>
      </div>

      {clients.data.concentration_risk && largest && clients.data.largest_revenue_share_pct ? (
        <p className={styles.alert}>
          <strong>Concentration risk.</strong> {largest.name} is{' '}
          {pctBR(clients.data.largest_revenue_share_pct)} of revenue.
        </p>
      ) : null}

      {clients.data.negative_margin_clients.map((client) => (
        <p key={client.client_id} className={styles.alert}>
          <strong>Negative margin.</strong> {client.name} at{' '}
          {client.margin_pct ? signed(pctBR(client.margin_pct)) : signed(client.margin.brl)}.
        </p>
      ))}

      <DataTable
        rows={clients.data.clients}
        columns={columns}
        rowKey={(row) => row.client_id}
        caption="Revenue, allocated cost and margin by client"
        initialSort={{ id: 'revenue', direction: 'descending' }}
      />
    </section>
  );
}
