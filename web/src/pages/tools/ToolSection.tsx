import { Pill } from '../../components/Pill';
import type { CatalogTool, ToolExample } from '../../data/types';
import { ExampleBlock } from './ExampleBlock';
import { ParamsTable } from './ParamsTable';
import { paragraphs, parameters, schemaTitle } from './schema';
import styles from './tools.module.css';

export function ToolSection({ tool, example }: { tool: CatalogTool; example?: ToolExample }) {
  const outputTitle = schemaTitle(tool.output_schema) ?? 'Unnamed output';

  return (
    <section id={tool.name} aria-labelledby={`${tool.name}-title`} className={styles.toolSection}>
      <div className={styles.toolHeader}>
        <h2 id={`${tool.name}-title`}>
          <code className={styles.toolName}>{tool.name}</code>
        </h2>
        {tool.title ? <span className={styles.toolTitle}>{tool.title}</span> : null}
      </div>
      <div className={styles.toolDescription}>
        {paragraphs(tool.description).map((paragraph) => (
          <p key={paragraph}>{paragraph}</p>
        ))}
      </div>
      <div className={styles.toolMeta}>
        <span>
          Returns <code>{outputTitle}</code>
        </span>
        <Pill severity="low">{tool.read_only ? 'Read-only' : 'Read and write'}</Pill>
      </div>
      <h3 className={styles.subheading}>Parameters</h3>
      <ParamsTable rows={parameters(tool)} tool={tool.name} />
      <h3 className={styles.subheading}>Example</h3>
      <ExampleBlock example={example} />
    </section>
  );
}
