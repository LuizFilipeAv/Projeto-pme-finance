import type { ReactNode } from 'react';
import { CodeBlock } from '../../components/CodeBlock';
import type { EvalTrace } from '../../data/types';
import { categoryLabel, modeLabel } from './metrics';
import styles from './TraceDetail.module.css';

interface AnswerPart {
  type: 'text' | 'json';
  content: string;
}

function splitAnswer(text: string): AnswerPart[] {
  const parts: AnswerPart[] = [];
  const pattern = /```json\s*([\s\S]*?)```/g;
  let last = 0;
  let match = pattern.exec(text);
  while (match !== null) {
    const before = text.slice(last, match.index).trim();
    if (before !== '') parts.push({ type: 'text', content: before });
    parts.push({ type: 'json', content: match[1].trim() });
    last = pattern.lastIndex;
    match = pattern.exec(text);
  }
  const rest = text.slice(last).trim();
  if (rest !== '') parts.push({ type: 'text', content: rest });
  return parts;
}

function prettyJson(value: string): string {
  try {
    return JSON.stringify(JSON.parse(value), null, 2);
  } catch {
    return value;
  }
}

function highlight(text: string, figures: string[]): ReactNode[] {
  if (figures.length === 0) return [text];
  const nodes: ReactNode[] = [];
  let cursor = 0;
  let key = 0;
  while (cursor < text.length) {
    let index = -1;
    let found = '';
    for (const figure of figures) {
      const at = text.indexOf(figure, cursor);
      if (at !== -1 && (index === -1 || at < index)) {
        index = at;
        found = figure;
      }
    }
    if (index === -1) {
      nodes.push(text.slice(cursor));
      break;
    }
    if (index > cursor) nodes.push(text.slice(cursor, index));
    nodes.push(
      <mark key={key++} className={styles.mark} title="Figure not found in any tool output">
        {found}
      </mark>,
    );
    cursor = index + found.length;
  }
  return nodes;
}

export function TraceDetail({ trace }: { trace: EvalTrace }) {
  const parts = splitAnswer(trace.final_text);
  const headingId = `trace-${trace.question_id}-${trace.model}-${trace.mode}`;

  return (
    <article className={`${styles.detail} state-enter`} aria-labelledby={headingId}>
      <header className={styles.header}>
        <h3 id={headingId}>{trace.question}</h3>
        <p className={styles.meta}>
          {trace.question_id} · {trace.model} · {modeLabel(trace.mode)} ·{' '}
          {categoryLabel(trace.category)}
        </p>
      </header>

      <dl className={styles.stats}>
        <div>
          <dt>Numeric keys</dt>
          <dd className="tabular">
            {trace.numeric_correct} / {trace.numeric_total}
          </dd>
        </div>
        <div>
          <dt>Invented figures</dt>
          <dd className="tabular">{trace.invented.length}</dd>
        </div>
      </dl>

      <section aria-label="Tool calls">
        <h4>Tool calls</h4>
        {trace.tool_calls.length === 0 ? (
          <p>No tools were called in this run.</p>
        ) : (
          <ol className={styles.calls}>
            {trace.tool_calls.map((call, index) => (
              <li key={`${call.name}-${index}`} className={styles.call}>
                <p className={styles.callName}>{call.name}</p>
                <CodeBlock>{JSON.stringify(call.arguments, null, 2)}</CodeBlock>
              </li>
            ))}
          </ol>
        )}
      </section>

      <section aria-label="Final answer">
        <h4>Final answer</h4>
        {parts.length === 0 ? (
          <p>No final answer text.</p>
        ) : (
          <div className={styles.answer}>
            {parts.map((part, index) =>
              part.type === 'json' ? (
                <CodeBlock key={index}>{prettyJson(part.content)}</CodeBlock>
              ) : (
                <p key={index} className={styles.answerText}>
                  {highlight(part.content, trace.invented)}
                </p>
              ),
            )}
          </div>
        )}
      </section>

      <section aria-label="Invented figures">
        <h4>Invented figures</h4>
        {trace.invented.length === 0 ? (
          <p>None in this trace.</p>
        ) : (
          <ul className={styles.figures}>
            {trace.invented.map((figure, index) => (
              <li key={`${figure}-${index}`}>
                <mark className={styles.mark} title="Figure not found in any tool output">
                  {figure}
                </mark>
              </li>
            ))}
          </ul>
        )}
      </section>
    </article>
  );
}
