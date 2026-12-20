import type { EvalReport } from './types';
import styles from './JudgeNotice.module.css';

/** Shows the report's own warnings and judge coverage; nothing is computed here. */
export function JudgeNotice({ report }: { report: EvalReport }) {
  const warnings = report.warnings ?? [];
  const judge = report.judge;
  if (warnings.length === 0 && (judge === undefined || judge.judged > 0)) return null;

  return (
    <aside className={styles.notice} aria-label="Judge status">
      <p className={styles.title}>
        {judge === undefined
          ? 'Judge status'
          : `LLM judge: ${judge.judged} of ${judge.eligible} traces scored.`}
      </p>
      {warnings.map((warning) => (
        <p key={warning} className={styles.warning}>
          {warning}
        </p>
      ))}
      <p className={styles.warning}>Judge scores stay hidden until the judge has run.</p>
    </aside>
  );
}
