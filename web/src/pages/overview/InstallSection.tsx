import { CodeBlock } from '../../components/CodeBlock';
import { NotPublishedNote } from '../../components/NotPublishedNote';
import styles from './OverviewPage.module.css';

export function InstallSection() {
  return (
    <section className={styles.section} aria-labelledby="install">
      <h2 id="install">Install</h2>
      <NotPublishedNote />
      <div className={styles.installGrid}>
        <div className={styles.installItem}>
          <h3>Claude Code</h3>
          <CodeBlock>{`claude mcp add pme-finance -- uvx pme-finance-mcp serve --demo`}</CodeBlock>
        </div>
        <div className={styles.installItem}>
          <h3>Claude Desktop</h3>
          <CodeBlock>{`{
  "mcpServers": {
    "pme-finance": {
      "command": "uvx",
      "args": ["pme-finance-mcp", "serve", "--demo"]
    }
  }
}`}</CodeBlock>
        </div>
        <div className={styles.installItem}>
          <h3>Docker</h3>
          <CodeBlock>{`docker run -i ghcr.io/luizfilipeav/pme-finance-mcp serve --demo`}</CodeBlock>
        </div>
      </div>
      <p className={styles.note}>Zero cost. Runs offline on synthetic data.</p>
    </section>
  );
}
