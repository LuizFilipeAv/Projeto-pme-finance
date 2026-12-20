import { DataState } from '../components/DataState';
import { useData } from '../data/useData';
import type { Catalog, Evals } from '../data/types';
import { HeadlineResult } from './overview/HeadlineResult';
import { HowItWorksSection } from './overview/HowItWorksSection';
import { InstallSection } from './overview/InstallSection';
import { OpeningSection } from './overview/OpeningSection';
import { UnderTheHoodSection } from './overview/UnderTheHoodSection';
import styles from './overview/OverviewPage.module.css';

export function OverviewPage() {
  const evals = useData<Evals>('evals.json');
  const catalog = useData<Catalog>('catalog.json');

  return (
    <main className="page-shell">
      <div className={`${styles.page} stagger`}>
        <OpeningSection />

        {evals.status === 'ready' ? (
          <HeadlineResult evals={evals.data} />
        ) : (
          <section className={styles.section} aria-labelledby="headline-result">
            <h2 id="headline-result">Headline result</h2>
            {evals.status === 'error' ? (
              <DataState status="error" error={evals.error} retry={evals.retry} />
            ) : (
              <DataState status="loading" retry={evals.retry} />
            )}
          </section>
        )}

        <HowItWorksSection catalog={catalog.status === 'ready' ? catalog.data : undefined} />
        <InstallSection />
        <UnderTheHoodSection />
      </div>
    </main>
  );
}
