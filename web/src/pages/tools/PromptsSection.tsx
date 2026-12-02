import { DataTable, type Column } from '../../components/DataTable';
import type { Catalog } from '../../data/types';
import styles from './tools.module.css';

type Prompt = Catalog['prompts'][number];
type PromptArgument = Prompt['arguments'][number];

const argumentColumns: Column<PromptArgument>[] = [
  {
    id: 'name',
    label: 'Name',
    render: (row) => <code>{row.name}</code>,
  },
  {
    id: 'required',
    label: 'Required',
    render: (row) => (row.required ? 'Yes' : 'No'),
  },
  {
    id: 'description',
    label: 'Description',
  },
];

export function PromptsSection({ prompts }: { prompts: Catalog['prompts'] }) {
  return (
    <section id="prompts" aria-labelledby="prompts-title" className={styles.promptsSection}>
      <h2 id="prompts-title" className={styles.sectionHeading}>
        Prompts
      </h2>
      {prompts.map((prompt) => (
        <article className={styles.prompt} key={prompt.name}>
          <div className={styles.promptHeader}>
            <h3>
              <code className={styles.promptName}>{prompt.name}</code>
            </h3>
          </div>
          <p>{prompt.description}</p>
          {prompt.arguments.length > 0 ? (
            <DataTable
              rows={prompt.arguments}
              columns={argumentColumns}
              rowKey={(row) => row.name}
              caption={`Arguments for ${prompt.name}`}
            />
          ) : (
            <p className={styles.noParameters}>This prompt takes no arguments.</p>
          )}
        </article>
      ))}
    </section>
  );
}
