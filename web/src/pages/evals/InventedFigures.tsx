import { Link } from 'react-router-dom';
import type { EvalTrace } from '../../data/types';
import type { EvalReport } from './types';
import { categoryLabel, groupLabel, groupsOf, integer, modeLabel } from './metrics';
import styles from './InventedFigures.module.css';

export function InventedFigures({ report, traces }: { report: EvalReport; traces: EvalTrace[] }) {
  const flagged = traces.filter((trace) => trace.invented.length > 0);
  // The report's own counts decide whether "none" may be said; nothing is recomputed here.
  const counted = groupsOf(report).filter((group) => group.invented_figures > 0);

  return (
    <section aria-labelledby="evals-invented">
      <h2 id="evals-invented">Invented figures</h2>
      <p>
        Every R$ or % in an answer must appear in a tool output. A figure that came from nowhere is
        invented. Open a trace to see the question, the tools and the answer.
      </p>
      {flagged.length === 0 && counted.length === 0 ? (
        <p>No invented figures in this report.</p>
      ) : flagged.length === 0 ? (
        <>
          <p>
            The report counts invented figures, but this data file has no traces to list them. The
            counts below come from the report.
          </p>
          <ul className={styles.counts} aria-label="Invented figures counted by the report">
            {counted.map((group) => (
              <li key={`${group.model}|${group.mode}`}>
                {groupLabel(group)}: {integer(group.invented_figures)} invented
              </li>
            ))}
          </ul>
        </>
      ) : (
        <ul className={styles.list}>
          {flagged.map((trace) => {
            const params = new URLSearchParams({
              q: trace.question_id,
              m: trace.model,
              mode: trace.mode,
            });
            return (
              <li key={`${trace.question_id}|${trace.model}|${trace.mode}`}>
                <div className={styles.heading}>
                  <Link to={`/evals?${params.toString()}`}>{trace.question_id}</Link>
                  <span>{trace.question}</span>
                </div>
                <p className={styles.meta}>
                  {trace.model} · {modeLabel(trace.mode)} · {categoryLabel(trace.category)}
                </p>
                <ul
                  className={styles.figures}
                  aria-label={`Invented figures in ${trace.question_id}`}
                >
                  {trace.invented.map((figure, index) => (
                    <li key={`${figure}-${index}`}>
                      <mark className={styles.mark}>{figure}</mark>
                    </li>
                  ))}
                </ul>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
