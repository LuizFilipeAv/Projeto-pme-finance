import { CodeBlock } from '../../components/CodeBlock';
import { NotPublishedNote } from '../../components/NotPublishedNote';
import styles from './tools.module.css';

const claudeCode = 'claude mcp add pme-finance -- uvx pme-finance-mcp serve --demo';

const claudeDesktop = `{
  "mcpServers": {
    "pme-finance": {
      "command": "uvx",
      "args": ["pme-finance-mcp", "serve", "--demo"]
    }
  }
}`;

const docker = 'docker run -i ghcr.io/luizfilipeav/pme-finance-mcp serve --demo';

export function InstallSnippets() {
  return (
    <section id="connect" aria-labelledby="connect-title" className={styles.connectSection}>
      <h2 id="connect-title" className={styles.sectionHeading}>
        Connect
      </h2>
      <p className={styles.sectionLead}>
        Run the server locally with synthetic demo data. The <code>--demo</code> flag generates the
        seed-42 dataset on first run.
      </p>
      <NotPublishedNote />
      <div className={styles.connectGrid}>
        <div>
          <h3>Claude Code</h3>
          <CodeBlock>{claudeCode}</CodeBlock>
        </div>
        <div>
          <h3>Claude Desktop</h3>
          <p>Add this to claude_desktop_config.json.</p>
          <CodeBlock>{claudeDesktop}</CodeBlock>
        </div>
        <div>
          <h3>Docker</h3>
          <CodeBlock>{docker}</CodeBlock>
        </div>
      </div>
    </section>
  );
}
