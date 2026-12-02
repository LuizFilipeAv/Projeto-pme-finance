import type { Meta } from '../../data/types';
import { monthLabel } from '../../lib/format';
import styles from './DashboardHeader.module.css';

interface DashboardHeaderProps {
  meta: Meta;
  years: string[];
  year: string;
  onYearChange: (year: string) => void;
}

function companyName(name: string): string {
  return name.replace(/\s+Ltda\.?$/, '');
}

export function DashboardHeader({ meta, years, year, onYearChange }: DashboardHeaderProps) {
  return (
    <header className={styles.header}>
      <div className={styles.identity}>
        <h1>{companyName(meta.company.name)}</h1>
        <p>
          Fictitious {meta.company.activity} · {meta.company.regime} · synthetic data ·{' '}
          {monthLabel(meta.first_month)} – {monthLabel(meta.last_month)}
        </p>
      </div>
      <div className={styles.switch} role="group" aria-label="Reporting year">
        {years.map((option) => (
          <button
            key={option}
            type="button"
            aria-pressed={option === year}
            onClick={() => onYearChange(option)}
          >
            {option}
          </button>
        ))}
      </div>
    </header>
  );
}
