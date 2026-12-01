import { CodeBlock } from './CodeBlock';
export function EmptyState({ missing, command }: { missing: string; command: string }) {
  return (
    <section>
      <p>{missing}</p>
      <p>Generate the site data, then reload this page.</p>
      <CodeBlock>{command}</CodeBlock>
    </section>
  );
}
