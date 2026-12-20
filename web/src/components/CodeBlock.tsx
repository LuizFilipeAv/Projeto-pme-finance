import { CopyButton } from './CopyButton';

export function CodeBlock({ children }: { children: string }) {
  return (
    <pre>
      <code>{children}</code>
      <CopyButton text={children} />
    </pre>
  );
}
