import { DataState } from '../../components/DataState';
import { Pill } from '../../components/Pill';
import { useData } from '../../data/useData';
import type { Anomalies, Anomaly } from '../../data/types';
import { monthLabel, signed } from '../../lib/format';
import { humanize } from './dashboardFormat';
import styles from './AnomaliesSection.module.css';

export function AnomaliesSection() {
  const anomalies = useData<Anomalies>('anomalies.json');

  if (anomalies.status !== 'ready') {
    return (
      <DataState
        status={anomalies.status}
        error={anomalies.status === 'error' ? anomalies.error : undefined}
        retry={anomalies.retry}
      />
    );
  }

  const data = anomalies.data;
  const groups = Object.entries(data.counts_by_type).filter(([, count]) => count > 0);

  return (
    <section aria-labelledby="anomalies-heading" className={styles.section}>
      <div>
        <h2 id="anomalies-heading">Anomalies</h2>
        <p className={styles.note}>
          Detected at {data.sensitivity} sensitivity from {monthLabel(data.start)} to{' '}
          {monthLabel(data.end)}.
        </p>
      </div>

      {groups.length === 0 ? (
        <p>No anomalies were detected at this sensitivity.</p>
      ) : (
        groups.map(([type, count]) => {
          const rows = data.anomalies.filter((anomaly) => anomaly.type === type);
          return (
            <div key={type} className={styles.group}>
              <h3>
                {humanize(type)} <span className={styles.count}>({count})</span>
              </h3>
              <ul>
                {rows.map((anomaly) => (
                  <AnomalyItem
                    key={`${anomaly.type}-${anomaly.month ?? 'none'}-${anomaly.client_id ?? 'none'}-${anomaly.category ?? 'none'}`}
                    anomaly={anomaly}
                  />
                ))}
              </ul>
            </div>
          );
        })
      )}
    </section>
  );
}

function AnomalyItem({ anomaly }: { anomaly: Anomaly }) {
  return (
    <li>
      <div className={styles.meta}>
        <Pill severity={anomaly.severity}>{humanize(anomaly.severity)}</Pill>
        <span>{anomaly.month ? monthLabel(anomaly.month) : 'Whole period'}</span>
        <span className={`${styles.impact} tabular`}>Impact {signed(anomaly.impact.brl)}</span>
      </div>
      <p>{anomaly.description}</p>
    </li>
  );
}
