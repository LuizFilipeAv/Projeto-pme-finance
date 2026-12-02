import { useId, useState } from 'react';
import { CodeBlock } from '../../components/CodeBlock';
import type { ToolExample } from '../../data/types';
import styles from './tools.module.css';

const maxLines = 20;

export function ExampleBlock({ example }: { example?: ToolExample }) {
  const [expanded, setExpanded] = useState(false);
  const outputId = useId();

  if (!example) {
    return <p className={styles.exampleMissing}>No recorded example for this tool.</p>;
  }

  const call = JSON.stringify(example.arguments, null, 2);
  const output = JSON.stringify(example.output, null, 2);
  const lines = output.split('\n');
  const isLong = lines.length > maxLines;
  const shown = isLong && !expanded ? `${lines.slice(0, maxLines).join('\n')}\n…` : output;

  return (
    <>
      <div className={styles.exampleGrid}>
        <div>
          <h4 className={styles.exampleLabel}>Call arguments</h4>
          <CodeBlock>{call}</CodeBlock>
        </div>
        <div>
          <h4 className={styles.exampleLabel}>Response</h4>
          <div id={outputId}>
            <CodeBlock>{shown}</CodeBlock>
          </div>
          {isLong ? (
            <button
              type="button"
              className={styles.exampleToggle}
              aria-expanded={expanded}
              aria-controls={outputId}
              onClick={() => setExpanded((value) => !value)}
            >
              {expanded ? 'Collapse output' : 'Show full output'}
            </button>
          ) : null}
        </div>
      </div>
      <aside className={styles.provenance}>
        <p>
          <strong>Provenance.</strong> tool, params, computed_at, data_version: every answer is
          traceable.
        </p>
      </aside>
    </>
  );
}
