import type { EvalReport, GroupSummary } from './types';
import { groupsOf, integer, pct, points, uniqueModels } from './metrics';
import styles from './HeadlineComparison.module.css';

function invented(group: GroupSummary | undefined): string {
  if (!group) return '—';
  return `${integer(group.invented_figures)} · ${pct(group.invented_rate_pct)}`;
}

export function HeadlineComparison({ report }: { report: EvalReport }) {
  const groups = groupsOf(report);
  const models = uniqueModels(groups);

  return (
    <section aria-labelledby="evals-headline">
      <h2 id="evals-headline">Raw data vs MCP tools</h2>
      {models.length === 0 ? (
        <p>The report does not contain group summaries yet.</p>
      ) : (
        <>
          <p>
            Same questions, same model. The raw-data baseline receives the tables in context; the
            tools run queries deterministic code and the model only explains. Every figure below
            comes from the report, including the change, which the report itself calculated.
          </p>
          <div className={styles.tableWrap}>
            <table className={styles.table}>
              <caption className="sr-only">
                Numeric accuracy and invented figures for each model, with raw data and with MCP
                tools
              </caption>
              <thead>
                <tr>
                  <th scope="col">Model</th>
                  <th scope="col" className="numeric">
                    Accuracy, raw data
                  </th>
                  <th scope="col" className="numeric">
                    Accuracy, MCP tools
                  </th>
                  <th scope="col" className="numeric">
                    Invented, raw data
                  </th>
                  <th scope="col" className="numeric">
                    Invented, MCP tools
                  </th>
                  <th scope="col" className="numeric">
                    Accuracy change
                  </th>
                  <th scope="col" className="numeric">
                    Invented rate change
                  </th>
                </tr>
              </thead>
              <tbody>
                {models.map((model) => {
                  const baseline = groups.find(
                    (group) => group.model === model && group.mode === 'baseline',
                  );
                  const tools = groups.find(
                    (group) => group.model === model && group.mode === 'tools',
                  );
                  const comparison = report.comparisons.find(
                    (item) => item.kind === 'tools_vs_baseline' && item.a.model === model,
                  );
                  return (
                    <tr key={model}>
                      <th scope="row">{model}</th>
                      <td className="numeric tabular">{pct(baseline?.numeric_accuracy_pct)}</td>
                      <td className="numeric tabular">{pct(tools?.numeric_accuracy_pct)}</td>
                      <td className="numeric tabular">{invented(baseline)}</td>
                      <td className="numeric tabular">{invented(tools)}</td>
                      <td className="numeric tabular">
                        {points(comparison?.delta_numeric_accuracy_pp)}
                      </td>
                      <td className="numeric tabular">
                        {points(comparison?.delta_invented_rate_pp)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
