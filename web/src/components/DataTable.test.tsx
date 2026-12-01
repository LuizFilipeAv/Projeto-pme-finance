import { fireEvent, render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { DataTable, type Column } from './DataTable';

interface Row {
  name: string;
  cents: number;
}

const rows: Row[] = [
  { name: 'Beta', cents: 500 },
  { name: 'Alfa', cents: -200 },
  { name: 'Gama', cents: 1200 },
];

const columns: Column<Row>[] = [
  { id: 'name', label: 'Client', sortValue: (r) => r.name },
  { id: 'cents', label: 'Margin', numeric: true, sortValue: (r) => r.cents },
];

function firstColumn(): string[] {
  return screen
    .getAllByRole('row')
    .slice(1)
    .map((row) => within(row).getAllByRole('cell')[0].textContent ?? '');
}

describe('DataTable', () => {
  it('keeps the given order until a header is used', () => {
    render(<DataTable rows={rows} columns={columns} rowKey={(r) => r.name} />);
    expect(firstColumn()).toEqual(['Beta', 'Alfa', 'Gama']);
  });

  it('sorts numeric columns descending first, then toggles, and reports aria-sort', () => {
    render(<DataTable rows={rows} columns={columns} rowKey={(r) => r.name} />);
    const button = screen.getByRole('button', { name: 'Margin' });
    fireEvent.click(button);
    expect(firstColumn()).toEqual(['Gama', 'Beta', 'Alfa']);
    expect(screen.getByRole('columnheader', { name: 'Margin' }).getAttribute('aria-sort')).toBe(
      'descending',
    );
    fireEvent.click(button);
    expect(firstColumn()).toEqual(['Alfa', 'Beta', 'Gama']);
    expect(screen.getByRole('columnheader', { name: 'Client' }).getAttribute('aria-sort')).toBe(
      'none',
    );
  });

  it('sorts text columns ascending first', () => {
    render(<DataTable rows={rows} columns={columns} rowKey={(r) => r.name} />);
    fireEvent.click(screen.getByRole('button', { name: 'Client' }));
    expect(firstColumn()).toEqual(['Alfa', 'Beta', 'Gama']);
  });
});
