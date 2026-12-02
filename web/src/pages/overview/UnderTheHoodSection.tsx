import styles from './OverviewPage.module.css';

const ADRS = [
  {
    href: 'https://github.com/luizfilipeav/pme-finance-mcp/blob/main/docs/adr/0001-analytics-puras.md',
    label: 'ADR 0001',
    decision: 'Keep analytics pure and deterministic, separate from MCP and LLM layers.',
  },
  {
    href: 'https://github.com/luizfilipeav/pme-finance-mcp/blob/main/docs/adr/0002-duckdb-csv.md',
    label: 'ADR 0002',
    decision: 'Use DuckDB over CSV files for local, reproducible analytical queries.',
  },
  {
    href: 'https://github.com/luizfilipeav/pme-finance-mcp/blob/main/docs/adr/0003-integer-cents.md',
    label: 'ADR 0003',
    decision: 'Represent money as integer cents to avoid floating-point drift.',
  },
  {
    href: 'https://github.com/luizfilipeav/pme-finance-mcp/blob/main/docs/adr/0004-sdk-mcp-direto.md',
    label: 'ADR 0004',
    decision: 'Use the MCP SDK directly instead of an agent framework for transparent tool loops.',
  },
];

export function UnderTheHoodSection() {
  return (
    <section className={styles.section} aria-labelledby="under-the-hood">
      <h2 id="under-the-hood">Under the hood</h2>
      <ul className={styles.adrList}>
        {ADRS.map((adr) => (
          <li key={adr.label}>
            <a href={adr.href} target="_blank" rel="noreferrer">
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
