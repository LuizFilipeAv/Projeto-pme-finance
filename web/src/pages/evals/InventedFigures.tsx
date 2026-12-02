import { Link } from 'react-router-dom';
import type { EvalTrace } from '../../data/types';
import { modeLabel } from './metrics';
import styles from './InventedFigures.module.css';

export function InventedFigures({ traces }: { traces: EvalTrace[] }) {
  const flagged = traces.filter((trace) => trace.invented.length > 0);

  return (
    <section aria-labelledby="evals-invented">
      <h2 id="evals-invented">Invented figures</h2>
      <p>
        Every R$ or % in an answer must appear in a tool output. A figure that came from nowhere is
        invented. Open a trace to see the question, the tools and the answer.
      </p>
      {flagged.length === 0 ? (
        <p>No invented figures in this report.</p>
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
                  {trace.model} · {modeLabel(trace.mode)} · {trace.category.replace(/_/g, ' ')}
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
