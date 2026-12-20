import type { EvalReport, GroupSummary } from './types';
import { decimal, groupsOf, integer, meanWithSpread, pct, seconds, usd } from './metrics';
import styles from './ModelTable.module.css';

interface Metric {
  label: string;
  value: (group: GroupSummary) => string;
  /** Hidden when no group has judge scores. */
  judge?: boolean;
}

const metrics: Metric[] = [
  { label: 'Questions', value: (group) => integer(group.questions) },
  { label: 'Traces', value: (group) => integer(group.traces) },
  { label: 'Numeric accuracy', value: (group) => pct(group.numeric_accuracy_pct) },
  { label: 'All keys correct', value: (group) => pct(group.all_keys_correct_pct) },
  {
    label: 'Accuracy by repeat, mean ± std',
    value: (group) => meanWithSpread(group.accuracy_by_repeat_mean, group.accuracy_by_repeat_std),
  },
  { label: 'Figures checked', value: (group) => integer(group.figures_total) },
  { label: 'Invented figures', value: (group) => integer(group.invented_figures) },
  { label: 'Invented rate', value: (group) => pct(group.invented_rate_pct) },
  { label: 'Refusals handled correctly', value: (group) => pct(group.refusals_ok_pct) },
  { label: 'Tool selection', value: (group) => pct(group.tool_selection_pct) },
  { label: 'Average tool calls', value: (group) => decimal(group.avg_tool_calls) },
  {
    label: 'Judge score, mean ± std',
    judge: true,
    value: (group) => meanWithSpread(group.judge_mean, group.judge_std),
  },
  { label: 'Average input tokens', value: (group) => integer(group.avg_input_tokens) },
  { label: 'Average output tokens', value: (group) => integer(group.avg_output_tokens) },
  { label: 'Latency p50', value: (group) => seconds(group.latency_p50_s) },
  { label: 'Latency p95', value: (group) => seconds(group.latency_p95_s) },
  { label: 'Cost per question, real', value: (group) => usd(group.cost_per_question_usd) },
  {
    label: 'Cost per question, estimate if paid',
    value: (group) => usd(group.estimated_cost_per_question_usd),
  },
  { label: 'Errors', value: (group) => integer(group.errors) },
];

export function ModelTable({ report }: { report: EvalReport }) {
  const groups = groupsOf(report).filter((group) => group.mode === 'tools');

  return (
    <section aria-labelledby="evals-models">
      <h2 id="evals-models">Model comparison with tools</h2>
      {groups.length === 0 ? (
        <p>No tools-mode groups in this report.</p>
      ) : (
        <>
          <p>
            The same tools and questions for every model. The last cost row is an estimate of what a
            paid API would charge, not money spent.
          </p>
          <div className={styles.tableWrap}>
            <table>
              <caption className="sr-only">
                Eval metrics for each model in tools mode, including estimated paid-API cost
              </caption>
              <thead>
                <tr>
                  <th scope="col">Metric</th>
                  {groups.map((group) => (
                    <th key={group.model} scope="col" className="numeric">
                      {group.model}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {metrics
                  .filter(
                    (metric) =>
                      !metric.judge || groups.some((g) => typeof g.judge_mean === 'string'),
                  )
                  .map((metric) => (
                    <tr key={metric.label}>
                      <th scope="row">{metric.label}</th>
                      {groups.map((group) => (
                        <td
                          key={group.model}
                          className={`numeric tabular ${
                            metric.label.includes('estimate') ? styles.estimate : ''
                          }`}
                        >
                          {metric.value(group)}
                        </td>
                      ))}
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
