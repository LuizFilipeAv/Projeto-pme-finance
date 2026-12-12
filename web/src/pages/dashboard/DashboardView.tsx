import { useState } from 'react';
import { DataState } from '../../components/DataState';
import { useData } from '../../data/useData';
import type { Meta } from '../../data/types';
import { AgingSection } from './AgingSection';
import { AnomaliesSection } from './AnomaliesSection';
import { CashSection } from './CashSection';
import { ClientsSection } from './ClientsSection';
import { DashboardHeader } from './DashboardHeader';
import { DreSection } from './DreSection';
import { FatorRSection } from './FatorRSection';
import { KeyFigures } from './KeyFigures';
import styles from './DashboardView.module.css';

function yearsBetween(first: string, last: string): string[] {
  const start = Number(first.slice(0, 4));
  const end = Number(last.slice(0, 4));
  return Array.from({ length: end - start + 1 }, (_, index) => String(start + index));
}

export function DashboardView() {
  const meta = useData<Meta>('meta.json');

  if (meta.status !== 'ready') {
    return (
      <main className="page-shell">
        <DataState
          status={meta.status}
          error={meta.status === 'error' ? meta.error : undefined}
          retry={meta.retry}
        />
      </main>
    );
  }

  return <DashboardContent meta={meta.data} />;
}

function DashboardContent({ meta }: { meta: Meta }) {
  const years = yearsBetween(meta.first_month, meta.last_month);
  const [year, setYear] = useState(meta.last_month.slice(0, 4));

  return (
    <main className="page-shell">
      <DashboardHeader meta={meta} years={years} year={year} onYearChange={setYear} />
      <div className={`${styles.sections} stagger`}>
        <KeyFigures year={year} />
        <DreSection year={year} />
        <CashSection />
        <ClientsSection />
        <AgingSection />
        <FatorRSection />
        <AnomaliesSection />
      </div>
    </main>
  );
}
