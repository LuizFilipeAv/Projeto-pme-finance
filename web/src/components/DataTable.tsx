import { useMemo, useState, type ReactNode } from 'react';

export interface Column<T> {
  /** Stable id of the column; also the default cell value when it is a key of the row. */
  id: string;
  label: string;
  numeric?: boolean;
  render?: (row: T) => ReactNode;
  /** Present on sortable columns. Return cents for money, never the formatted string. */
  sortValue?: (row: T) => number | string | null;
}

type Direction = 'ascending' | 'descending';

export interface Sort {
  id: string;
  direction: Direction;
}

function compare(a: number | string | null, b: number | string | null): number {
  if (a === b) return 0;
  if (a === null) return 1;
  if (b === null) return -1;
  if (typeof a === 'number' && typeof b === 'number') return a - b;
  return String(a).localeCompare(String(b), 'pt-BR');
}

export function DataTable<T extends object>({
  rows,
  columns,
  caption,
  rowKey,
  initialSort,
}: {
  rows: T[];
  columns: Column<T>[];
  caption?: string;
  rowKey: (row: T) => string;
  initialSort?: Sort;
}) {
  const [sort, setSort] = useState<Sort | undefined>(initialSort);

  const sorted = useMemo(() => {
    const column = columns.find((c) => c.id === sort?.id);
    if (!sort || !column?.sortValue) return rows;
    const value = column.sortValue;
    const sign = sort.direction === 'ascending' ? 1 : -1;
    return [...rows].sort((a, b) => sign * compare(value(a), value(b)));
  }, [rows, columns, sort]);

  function toggle(column: Column<T>) {
    setSort((current) =>
      current?.id === column.id
        ? {
            id: column.id,
            direction: current.direction === 'ascending' ? 'descending' : 'ascending',
          }
        : { id: column.id, direction: column.numeric ? 'descending' : 'ascending' },
    );
  }

  function cell(row: T, column: Column<T>): ReactNode {
    if (column.render) return column.render(row);
    const value = (row as Record<string, unknown>)[column.id];
    return value === null || value === undefined ? '—' : String(value);
  }

  return (
    <div className="table-wrap">
      <table>
        {caption ? <caption className="sr-only">{caption}</caption> : null}
        <thead>
          <tr>
            {columns.map((column) => {
              const active = sort?.id === column.id;
              return (
                <th
                  key={column.id}
                  scope="col"
                  className={column.numeric ? 'numeric' : undefined}
                  aria-sort={column.sortValue ? (active ? sort.direction : 'none') : undefined}
                >
                  {column.sortValue ? (
                    <button type="button" className="sort-button" onClick={() => toggle(column)}>
                      {column.label}
                      <span aria-hidden="true" className="sort-mark">
                        {active ? (sort.direction === 'ascending' ? '↑' : '↓') : ''}
                      </span>
                    </button>
                  ) : (
                    column.label
                  )}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {sorted.map((row) => (
            <tr key={rowKey(row)}>
              {columns.map((column) => (
                <td key={column.id} className={column.numeric ? 'numeric tabular' : undefined}>
                  {cell(row, column)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
