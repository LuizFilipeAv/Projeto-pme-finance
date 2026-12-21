import { CodeBlock } from './CodeBlock';
import styles from './NotPublishedNote.module.css';

// TEMPORARY (T6.10). Remove after T5.1, the first PyPI and GHCR release: delete this file,
// NotPublishedNote.module.css and the two uses (overview InstallSection, tools InstallSnippets).

const cloneCommands = `git clone https://github.com/LuizFilipeAv/Projeto-pme-finance.git
cd Projeto-pme-finance
uv sync
uv run pme-finance-mcp serve --demo`;

const cloneClient =
  'claude mcp add pme-finance -- uv run --directory /path/to/Projeto-pme-finance pme-finance-mcp serve --demo';

export function NotPublishedNote() {
  return (
    <div className={styles.note} data-temporary="remove-after-t5-1">
      <p>
        <strong>Not published yet.</strong> PyPI and GHCR releases are pending, so the{' '}
        <code>uvx</code> and <code>docker</code> commands below do not work yet. Until then, run it
        from a clone:
      </p>
      <CodeBlock>{cloneCommands}</CodeBlock>
      <p>To use it from Claude Code, point the client at the clone:</p>
      <CodeBlock>{cloneClient}</CodeBlock>
    </div>
  );
}
