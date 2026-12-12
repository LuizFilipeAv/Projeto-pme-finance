import { CodeBlock } from './CodeBlock';

const DEFAULT_HINT = 'Generate the site data, then reload this page.';

/** Honest empty state: what is missing and the command that produces it. Pass hint={null} to omit the second line. */
export function EmptyState({
  missing,
  command,
  hint = DEFAULT_HINT,
}: {
  missing: string;
  command: string;
  hint?: string | null;
}) {
  return (
    <section className="state-enter">
      <p>{missing}</p>
      {hint ? <p>{hint}</p> : null}
      <CodeBlock>{command}</CodeBlock>
    </section>
  );
}
