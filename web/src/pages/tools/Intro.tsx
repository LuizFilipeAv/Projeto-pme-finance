import styles from './tools.module.css';

const analyticsDocs = 'https://github.com/LuizFilipeAv/pme-finance-mcp/blob/main/docs/analytics.md';

export function Intro() {
  return (
    <div className={styles.intro}>
      <p>
        Every tool is read-only and returns integer cents plus BRL strings and a provenance block;
        months use YYYY-MM. For the calculation details, read{' '}
        <a href={analyticsDocs}>docs/analytics.md</a> on GitHub.
      </p>
      <p>The company is fictitious and the data synthetic.</p>
    </div>
  );
}
