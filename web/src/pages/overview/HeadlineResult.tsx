import { useEffect, useRef, useState } from 'react';
import { EmptyState } from '../../components/EmptyState';
import type { Evals } from '../../data/types';
import { prefersReducedMotion } from '../../components/motion';
import { summarizeReport, type EvalSummary } from './evals';
import styles from './HeadlineResult.module.css';

interface Props {
  evals: Evals;
}

function clampPct(value: number | null): number {
  if (value === null || !Number.isFinite(value)) return 0;
  return Math.max(0, Math.min(100, value));
}

function formatPct(value: number | null): string {
  return value === null ? '—' : `${value.toFixed(0)}%`;
}

function MetricBars({
  label,
  baseline,
  tools,
  animate,
  tone,
}: {
  label: string;
  baseline: number | null;
  tools: number | null;
  animate: boolean;
  tone: 'accuracy' | 'invented';
}) {
  const b = clampPct(baseline);
  const t = clampPct(tools);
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
        <span className={styles.value}>{formatPct(baseline)}</span>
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
        <span className={styles.value}>{formatPct(tools)}</span>
      </div>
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
        animate={animate}
        tone="accuracy"
      />
      <MetricBars
        label="Invented figures"
        baseline={summary.baselineInvented}
        tools={summary.toolsInvented}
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

  const summaries = summarizeReport(evals.report as never);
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
            <ModelResult key={summary.model} summary={summary} animate={visible || reduced} />
          ))}
        </div>
      )}
    </section>
  );
}
