import { CartesianGrid, Line, LineChart, ReferenceLine, Tooltip, XAxis, YAxis } from 'recharts';
import { ChartFrame } from '../../components/ChartFrame';
import { DataState } from '../../components/DataState';
import { EmptyState } from '../../components/EmptyState';
import { useData } from '../../data/useData';
import type { FatorR } from '../../data/types';
import { monthLabel, pctBR, signed } from '../../lib/format';
import { ChartTooltip } from './ChartTooltip';
import { decimalBR } from './dashboardFormat';
import styles from './FatorRSection.module.css';

const COMMAND = 'uv run pme-finance-mcp export-site';

export function FatorRSection() {
  const fatorR = useData<FatorR>('fator_r.json');

  if (fatorR.status !== 'ready') {
    return (
      <DataState
        status={fatorR.status}
        error={fatorR.status === 'error' ? fatorR.error : undefined}
        retry={fatorR.retry}
      />
    );
  }

  const data = fatorR.data;
  if (data.annex_timeline.length === 0) {
    return <EmptyState missing="There is no Fator R timeline." command={COMMAND} />;
  }

  const chartData = data.annex_timeline.map((point) => ({
    label: monthLabel(point.month),
    fatorR: Number(point.fator_r_pct),
    fatorText: pctBR(point.fator_r_pct),
    annex: `Anexo ${point.annex}`,
  }));

  const first = data.annex_timeline[0];
  const last = data.annex_timeline[data.annex_timeline.length - 1];
  const summary = `Step line of Fator R from ${monthLabel(first.month)} (${pctBR(
    first.fator_r_pct,
  )}) to ${monthLabel(last.month)} (${pctBR(last.fator_r_pct)}), against the ${pctBR(
    data.threshold_pct,
  )} threshold.${data.annex_changes
    .map(
      (change) =>
        ` Annex change in ${monthLabel(change.month)}: Anexo ${change.from_annex} to ${change.to_annex}.`,
    )
    .join('')}`;

  return (
    <section aria-labelledby="fator-r-heading" className={styles.section}>
      <div>
        <h2 id="fator-r-heading">Fator R</h2>
        <p className={styles.note}>
          Fator R (payroll as a share of revenue) per month, with the {pctBR(data.threshold_pct)}{' '}
          threshold and the annex change.
        </p>
      </div>

      <div className={styles.layout}>
        <figure className={styles.chart}>
          <figcaption className="sr-only">{summary}</figcaption>
          <ChartFrame height={280}>
            {(series) => (
              <LineChart data={chartData} margin={{ top: 28, right: 16, left: 0, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke="var(--rule)" />
                <XAxis
                  dataKey="label"
                  interval={2}
                  tickFormatter={(value: string) => `${value.slice(0, 3)} ${value.slice(-2)}`}
                  tick={{ fill: 'var(--ink-2)', fontSize: 12 }}
                  axisLine={{ stroke: 'var(--rule)' }}
                  tickLine={false}
                />
                <YAxis
                  domain={['auto', 'auto']}
                  tickFormatter={(value: number) => `${decimalBR(String(value))}%`}
                  tick={{ fill: 'var(--ink-2)', fontSize: 12 }}
                  axisLine={false}
                  tickLine={false}
                  width={56}
                />
                <Tooltip
                  cursor={{ stroke: 'var(--rule)' }}
                  content={
                    <ChartTooltip
                      rows={[
                        { label: 'Fator R', key: 'fatorText' },
                        { label: 'Annex', key: 'annex' },
                      ]}
                    />
                  }
                />
                <ReferenceLine
                  y={Number(data.threshold_pct)}
                  stroke="var(--negative)"
                  strokeDasharray="4 4"
                  label={{
                    value: `${pctBR(data.threshold_pct)} threshold`,
                    position: 'insideTopLeft',
                    fill: 'var(--negative)',
                    fontSize: 12,
                  }}
                />
                {data.annex_changes.map((change) => (
                  <ReferenceLine
                    key={change.month}
                    x={monthLabel(change.month)}
                    stroke="var(--brand-ink)"
                    strokeDasharray="4 4"
                    label={{
                      value: `${monthLabel(change.month)}: Anexo ${change.from_annex} → ${change.to_annex}`,
                      position: 'insideTopRight',
                      fill: 'var(--brand-ink)',
                      fontSize: 12,
                    }}
                  />
                ))}
                <Line
                  {...series}
                  type="stepAfter"
                  dataKey="fatorR"
                  name="Fator R"
                  stroke="var(--brand)"
                  strokeWidth={2}
                  dot={false}
                />
              </LineChart>
            )}
          </ChartFrame>
        </figure>

        <dl className={styles.facts}>
          <div>
            <dt>Current Fator R</dt>
            <dd className="tabular">{pctBR(data.fator_r_pct)}</dd>
          </div>
          <div>
            <dt>Current annex</dt>
            <dd>Anexo {data.annex}</dd>
          </div>
          <div>
            <dt>Effective rate</dt>
            <dd className="tabular">{pctBR(data.effective_rate_pct)}</dd>
          </div>
          <div>
            <dt>Difference vs Anexo {data.other_annex}</dt>
            <dd className="tabular">{signed(data.difference_vs_other.brl)}</dd>
          </div>
        </dl>
      </div>
    </section>
  );
}
