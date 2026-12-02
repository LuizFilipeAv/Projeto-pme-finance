import { OpeningSection } from './overview/OpeningSection';
import styles from './overview/OverviewPage.module.css';

export function OverviewPage() {
  return (
    <main className="page-shell">
      <div className={styles.page}>
        <OpeningSection />
      </div>
    </main>
  );
}
