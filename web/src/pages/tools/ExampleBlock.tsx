import type { ToolExample } from '../../data/types';
import { JsonBlock } from './JsonBlock';
import styles from './tools.module.css';

export function ExampleBlock({ example }: { example?: ToolExample }) {
  if (!example) {
    return <p className={styles.exampleMissing}>No recorded example for this tool.</p>;
  }

  return (
    <>
      <div className={styles.exampleGrid}>
        <div>
          <h4 className={styles.exampleLabel}>Call arguments</h4>
          <JsonBlock value={example.arguments} name={`${example.tool} call arguments`} />
        </div>
        <div>
          <h4 className={styles.exampleLabel}>Response</h4>
          <JsonBlock value={example.output} name={`${example.tool} response`} collapsible />
          <aside className={styles.provenance}>
            <p>
              <strong>Provenance.</strong> tool, params, computed_at, data_version: every answer is
              traceable.
            </p>
          </aside>
        </div>
      </div>
    </>
  );
}
