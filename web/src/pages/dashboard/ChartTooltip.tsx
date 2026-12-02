import styles from './ChartTooltip.module.css';

interface TooltipDatum {
  payload?: Record<string, unknown>;
}

interface ChartTooltipProps {
  active?: boolean;
  label?: string | number;
  payload?: ReadonlyArray<TooltipDatum>;
  rows: Array<{ label: string; key: string }>;
}

export function ChartTooltip({ active, label, payload, rows }: ChartTooltipProps) {
  const datum = payload?.[0]?.payload;
  if (!active || !datum) return null;

  return (
    <div className={styles.tooltip}>
      {label === undefined ? null : <p className={styles.title}>{String(label)}</p>}
      <dl>
        {rows.map((row) => (
          <div key={row.key}>
            <dt>{row.label}</dt>
            <dd className="tabular">{String(datum[row.key] ?? '—')}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
