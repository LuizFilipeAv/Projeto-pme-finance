import { useEffect, useRef, useState } from 'react';
import { EmptyState } from '../../components/EmptyState';
import type { Evals } from '../../data/types';
import { prefersReducedMotion } from '../../components/motion';
import { points } from '../evals/metrics';
import type { Decimal } from '../evals/types';
import { barWidth, summarizeReport, wholePct, type EvalSummary } from './evals';
import styles from './HeadlineResult.module.css';

interface Props {
  evals: Evals;
}

function MetricBars({
  label,
  baseline,
  tools,
  delta,
  animate,
  tone,
}: {
  label: string;
  baseline: Decimal;
  tools: Decimal;
  delta: Decimal;
  animate: boolean;
  tone: 'accuracy' | 'invented';
}) {
  const b = barWidth(baseline);
  const t = barWidth(tools);
  return (
    <div className={styles.metric}>
      <p className={styles.metricLabel}>{label}</p>
      <div className={styles.row}>
        <span className={styles.rowLabel}>Raw data, no tools</span>
        <div className={styles.track} aria-hidden="true">
          <div
            className={`${styles.bar} ${styles.baseline}`}
            data-drawn={animate}
            style={{ width: `${b}%` }}
          />
        </div>
        <span className={styles.value}>{wholePct(baseline)}</span>
      </div>
      <div className={styles.row}>
        <span className={styles.rowLabel}>MCP tools</span>
        <div className={styles.track} aria-hidden="true">
          <div
            className={`${styles.bar} ${tone === 'accuracy' ? styles.tools : styles.inventedTools}`}
            data-drawn={animate}
            style={{ width: `${t}%` }}
          />
        </div>
        <span className={styles.value}>{wholePct(tools)}</span>
      </div>
      <p className={styles.delta}>Change with tools: {points(delta)}</p>
    </div>
  );
}

function ModelResult({ summary, animate }: { summary: EvalSummary; animate: boolean }) {
  return (
    <article className={styles.model} aria-label={summary.model}>
      <h3 className={styles.modelName}>{summary.model}</h3>
      <MetricBars
        label="Numeric accuracy"
        baseline={summary.baselineAccuracy}
        tools={summary.toolsAccuracy}
        delta={summary.accuracyDelta}
        animate={animate}
        tone="accuracy"
      />
      <MetricBars
        label="Invented figures"
        baseline={summary.baselineInvented}
        tools={summary.toolsInvented}
        delta={summary.inventedDelta}
        animate={animate}
        tone="invented"
      />
    </article>
  );
}

export function HeadlineResult({ evals }: Props) {
  const ref = useRef<HTMLDivElement | null>(null);
  const [visible, setVisible] = useState(false);
  const reduced = prefersReducedMotion();

  useEffect(() => {
    if (reduced) {
      setVisible(true);
      return;
    }
    const node = ref.current;
    if (!node) return;
    const obs = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setVisible(true);
          obs.disconnect();
        }
      },
      { threshold: 0.3 },
    );
    obs.observe(node);
    return () => obs.disconnect();
  }, [reduced]);

  if (evals.status === 'empty') {
    return (
      <section className={styles.section} aria-labelledby="headline-result">
        <h2 id="headline-result">Headline result</h2>
        <p className={styles.missing}>
          No eval report has been run yet. Evals measure numeric accuracy, invented figures, tool
          selection, and judge score by comparing the same questions answered with raw data and with
          MCP tools.
        </p>
        <EmptyState
          missing="Run the free local evals to generate a report."
          hint={null}
          command="uv run python -m evals.run --provider ollama --subset smoke"
        />
      </section>
    );
  }

  const summaries = summarizeReport(evals.report);
  return (
    <section className={styles.section} aria-labelledby="headline-result" ref={ref}>
      <h2 id="headline-result">Headline result</h2>
      <p className={styles.caption}>
        Same questions, two modes. Bars compare raw data with MCP tools.
      </p>
      {summaries.length === 0 ? (
        <p className={styles.missing}>
          The eval report is present but has no baseline-vs-tools groups to display yet.
        </p>
      ) : (
        <div className={styles.models}>
          {summaries.map((summary) => (
            <ModelResult key={summary.key} summary={summary} animate={visible || reduced} />
          ))}
        </div>
      )}
    </section>
  );
}
