import type { Catalog } from '../../data/types';
import styles from './OverviewPage.module.css';

interface Props {
  catalog?: Catalog;
}

export function HowItWorksSection({ catalog }: Props) {
  // Counts come only from catalog.json; without it the diagram names the parts without numbers.
  const serverParts = catalog
    ? `${catalog.tools.length} tools, ${catalog.resources.length} resources, ${catalog.prompts.length} prompts`
    : 'tools, resources and prompts';

  return (
    <section className={styles.section} aria-labelledby="how-it-works">
      <h2 id="how-it-works">How it works</h2>
      <div className={styles.diagram}>
        <ol
          className={styles.flow}
          aria-label="Flow from MCP client to server, analytics, and DuckDB with synthetic data"
        >
          <li className={styles.flowStep}>
            <strong>MCP client</strong>
            <span>Claude Desktop / Claude Code</span>
            <span>eval harness</span>
          </li>
          <li className={styles.flowStep}>
            <strong>pme-finance-mcp server</strong>
            <span>{serverParts}</span>
          </li>
          <li className={styles.flowStep}>
            <strong>Analytics</strong>
            <span>pure Python, integer cents</span>
          </li>
          <li className={styles.flowStep}>
            <strong>DuckDB</strong>
            <span>synthetic data,</span>
            <span>7 planted anomalies</span>
          </li>
        </ol>
        <svg
          viewBox="0 0 920 160"
          role="img"
          aria-label="Flow from MCP client to server, analytics, and DuckDB with synthetic data"
        >
          <rect className={styles.diagramBox} x="10" y="35" width="190" height="90" rx="6" />
          <text className={styles.diagramText} x="105" y="68" textAnchor="middle">
            MCP client
          </text>
          <text className={styles.diagramMuted} x="105" y="90" textAnchor="middle">
            Claude Desktop / Claude Code
          </text>
          <text className={styles.diagramMuted} x="105" y="106" textAnchor="middle">
            eval harness
          </text>

          <path className={styles.diagramArrow} d="M200 80 L245 80" />
          <polygon points="245,80 237,75 237,85" fill="var(--ink-2)" />

          <rect className={styles.diagramBox} x="245" y="35" width="210" height="90" rx="6" />
          <text className={styles.diagramText} x="350" y="68" textAnchor="middle">
            pme-finance-mcp server
          </text>
          <text className={styles.diagramMuted} x="350" y="92" textAnchor="middle">
            {serverParts}
          </text>

          <path className={styles.diagramArrow} d="M455 80 L500 80" />
          <polygon points="500,80 492,75 492,85" fill="var(--ink-2)" />

          <rect className={styles.diagramBox} x="500" y="35" width="185" height="90" rx="6" />
          <text className={styles.diagramText} x="592" y="68" textAnchor="middle">
            Analytics
          </text>
          <text className={styles.diagramMuted} x="592" y="92" textAnchor="middle">
            pure Python, integer cents
          </text>

          <path className={styles.diagramArrow} d="M685 80 L730 80" />
          <polygon points="730,80 722,75 722,85" fill="var(--ink-2)" />

          <rect className={styles.diagramBox} x="730" y="35" width="180" height="90" rx="6" />
          <text className={styles.diagramText} x="820" y="68" textAnchor="middle">
            DuckDB
          </text>
          <text className={styles.diagramMuted} x="820" y="90" textAnchor="middle">
            synthetic data,
          </text>
          <text className={styles.diagramMuted} x="820" y="106" textAnchor="middle">
            7 planted anomalies
          </text>
        </svg>
      </div>
      <div className={styles.principles}>
        <div className={styles.principle}>
          <h3>Tools compute, the model explains</h3>
          <p>
            Business math stays in deterministic Python. The model chooses tools and explains the
            result.
          </p>
        </div>
        <div className={styles.principle}>
          <h3>Integer cents, no floats</h3>
          <p>Money uses integer cents and audited rules, so totals and margins do not drift.</p>
        </div>
        <div className={styles.principle}>
          <h3>Measured with evals, not vibes</h3>
          <p>
            The same questions run with raw data and with MCP tools to measure accuracy and invented
            figures.
          </p>
        </div>
      </div>
    </section>
  );
}
