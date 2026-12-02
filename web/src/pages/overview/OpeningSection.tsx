import { ExternalLink } from 'lucide-react';
import { REPO_URL } from '../../lib/repo';
import styles from './OverviewPage.module.css';

export function OpeningSection() {
  return (
    <section className={styles.section} aria-labelledby="overview-title">
      <h1 id="overview-title">LLMs get the math wrong. So the math moved into tools.</h1>
      <p className={styles.lead}>
        pme-finance-mcp is an MCP server for the finances of a small Brazilian company.
        Deterministic, tested Python computes every figure; the model only picks tools and explains.
        The company is fictitious and the data is synthetic.
      </p>
      <div className={styles.actions}>
        <a href="#/evals" className={styles.primaryLink}>
          See the eval results
        </a>
        <a href="#/tools">Browse the tools</a>
        <a href={REPO_URL} target="_blank" rel="noreferrer">
          GitHub <ExternalLink size={14} aria-hidden="true" />
        </a>
      </div>
    </section>
  );
}
