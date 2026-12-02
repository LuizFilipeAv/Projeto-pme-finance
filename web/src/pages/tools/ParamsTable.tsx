import { DataTable, type Column } from '../../components/DataTable';
import type { ParameterRow } from './schema';
import styles from './tools.module.css';

const columns: Column<ParameterRow>[] = [
  {
    id: 'name',
    label: 'Name',
    render: (row) => <code>{row.name}</code>,
  },
  {
    id: 'type',
    label: 'Type',
    render: (row) => <code>{row.type}</code>,
  },
  {
    id: 'required',
    label: 'Required',
    render: (row) => (row.required ? 'Yes' : 'No'),
  },
  {
    id: 'defaultValue',
    label: 'Default',
    render: (row) => (row.defaultValue === null ? '—' : <code>{row.defaultValue}</code>),
  },
  {
    id: 'description',
    label: 'Description',
    render: (row) => row.description || '—',
  },
];

export function ParamsTable({ rows, tool }: { rows: ParameterRow[]; tool: string }) {
  if (rows.length === 0) {
    return <p className={styles.noParameters}>This tool takes no parameters.</p>;
  }
  return (
    <div className={styles.paramsTable}>
      <DataTable
        rows={rows}
        columns={columns}
        rowKey={(row) => row.name}
        caption={`Parameters for ${tool}`}
      />
    </div>
  );
}
