import { repoFile } from '../../lib/repo';
import styles from './OverviewPage.module.css';

const ADRS = [
  {
    file: 'docs/adr/0001-tools-compute-model-explains.md',
    label: 'ADR 0001',
    decision: 'Tools compute, the model explains: business math lives in tested Python only.',
  },
  {
    file: 'docs/adr/0002-integer-cents.md',
    label: 'ADR 0002',
    decision: 'Represent money as integer cents to avoid floating-point drift.',
  },
  {
    file: 'docs/adr/0003-duckdb.md',
    label: 'ADR 0003',
    decision: 'Use DuckDB over CSV files for local, reproducible analytical queries.',
  },
  {
    file: 'docs/adr/0004-no-agent-framework.md',
    label: 'ADR 0004',
    decision: 'Write the eval tool loop directly instead of using an agent framework.',
  },
];

export function UnderTheHoodSection() {
  return (
    <section className={styles.section} aria-labelledby="under-the-hood">
      <h2 id="under-the-hood">Under the hood</h2>
      <ul className={styles.adrList}>
        {ADRS.map((adr) => (
          <li key={adr.label}>
            <a href={repoFile(adr.file)} target="_blank" rel="noreferrer">
              {adr.label}
            </a>
            : {adr.decision}
          </li>
        ))}
      </ul>
      <p className={styles.stack}>
        Python 3.12, MCP SDK, DuckDB, Pydantic, Ollama/Gemini free tier for evals.
      </p>
    </section>
  );
}
