import { useId, useMemo, useState } from 'react';
import { CopyButton } from '../../components/CopyButton';
import { tokenizeJson, type JsonTokenType } from './highlight';
import styles from './tools.module.css';

const maxLines = 20;

const tokenClass: Record<Exclude<JsonTokenType, 'plain'>, string> = {
  key: styles.tokKey,
  string: styles.tokString,
  number: styles.tokNumber,
  literal: styles.tokLiteral,
  punct: styles.tokPunct,
};

export function JsonBlock({
  value,
  name,
  collapsible = false,
}: {
  value: unknown;
  name: string;
  collapsible?: boolean;
}) {
  const [expanded, setExpanded] = useState(false);
  const source = useMemo(() => JSON.stringify(value, null, 2), [value]);
  const lines = source.split('\n');
  const isLong = collapsible && lines.length > maxLines;
  const shown = isLong && !expanded ? `${lines.slice(0, maxLines).join('\n')}\n…` : source;
  const tokens = useMemo(() => tokenizeJson(shown), [shown]);
  const outputId = useId();

  return (
    <>
      <pre id={isLong ? outputId : undefined}>
        <code>
          {tokens.map((token, index) =>
            token.type === 'plain' ? (
              <span key={index}>{token.value}</span>
            ) : (
              <span key={index} className={tokenClass[token.type]}>
                {token.value}
              </span>
            ),
          )}
        </code>
        <CopyButton text={source} label={`Copy ${name}`} />
      </pre>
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
    </>
  );
}
