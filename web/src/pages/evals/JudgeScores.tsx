import { decimal, groupLabel, groupsOf, integer, meanWithSpread, pct } from './metrics';
import type { EvalReport } from './types';
import styles from './JudgeScores.module.css';

/** Judge mean per model and mode, the calibration against human labels and the caveat. */
export function JudgeScores({ report }: { report: EvalReport }) {
  const groups = groupsOf(report).filter((group) => typeof group.judge_mean === 'string');
  // No judge scores in the report: hide the section instead of showing zeros.
  if (groups.length === 0) return null;

  const agreement = report.judge?.agreement ?? null;
  const model = report.judge?.model ?? null;

  return (
    <section aria-labelledby="evals-judge">
      <h2 id="evals-judge">LLM judge scores</h2>
      <p>
        An LLM judge scores each answer from 1 to 5{model !== null ? ` (${model})` : ''}. Mean and
        standard deviation over the scored traces.
      </p>
      <div className={styles.tableWrap}>
        <table>
          <caption className="sr-only">Judge score for each model and mode, from 1 to 5</caption>
          <thead>
            <tr>
              <th scope="col">Model and mode</th>
              <th scope="col" className="numeric">
                Judge score, mean ± std
              </th>
            </tr>
          </thead>
          <tbody>
            {groups.map((group) => (
              <tr key={`${group.model}-${group.mode}`}>
                <th scope="row">{groupLabel(group)}</th>
                <td className="numeric tabular">
                  {meanWithSpread(group.judge_mean, group.judge_std)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {agreement !== null && (
        <p className={styles.calibration}>
          Calibration: {integer(agreement.n)} human labels. Within 1 point of the human score:{' '}
          {pct(agreement.within_one_pct)}. Exact match: {pct(agreement.exact_pct)}. Quadratic
          weighted kappa: {decimal(agreement.quadratic_weighted_kappa)}.
        </p>
      )}
      <p className={styles.caveat}>
        <strong>Read with care.</strong> The judge rates clarity. It does not detect invented
        numbers. Deterministic accuracy is what shows the tools work.
      </p>
    </section>
  );
}
