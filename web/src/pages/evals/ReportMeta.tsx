import { decimal } from './metrics';
import type { EvalReport } from './types';
import styles from './ReportMeta.module.css';

export function ReportMeta({ report }: { report: EvalReport }) {
  const providers = report.providers.map((item) => `${item.provider} · ${item.model}`).join(', ');
  const judge =
    report.judge_agreement_pct === null ? '—' : `${decimal(report.judge_agreement_pct)}%`;

  return (
    <section aria-labelledby="evals-about" className={styles.meta}>
      <h2 id="evals-about">About this report</h2>
      <dl className={styles.list}>
        <div>
          <dt>Generated</dt>
          <dd>{report.generated_at}</dd>
        </div>
        <div>
          <dt>Providers</dt>
          <dd>{providers === '' ? '—' : providers}</dd>
        </div>
        <div>
          <dt>Data and tools version</dt>
          <dd>
            {report.data_version} · {report.tools_version}
          </dd>
        </div>
        <div>
          <dt>Judge agreement with human labels</dt>
          <dd>
            {judge} ({report.human_labels} labels)
          </dd>
        </div>
      </dl>
      <p className={styles.cost}>{report.cost_note}</p>
    </section>
  );
}
