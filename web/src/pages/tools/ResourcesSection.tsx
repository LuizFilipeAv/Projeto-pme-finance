import { DataTable, type Column } from '../../components/DataTable';
import type { Catalog } from '../../data/types';
import styles from './tools.module.css';

type Resource = Catalog['resources'][number];

const columns: Column<Resource>[] = [
  {
    id: 'uri',
    label: 'URI',
    render: (row) => <code>{row.uri}</code>,
  },
  {
    id: 'mime_type',
    label: 'MIME type',
    render: (row) => <code>{row.mime_type}</code>,
  },
  {
    id: 'description',
    label: 'Description',
  },
];

export function ResourcesSection({ resources }: { resources: Catalog['resources'] }) {
  return (
    <section id="resources" aria-labelledby="resources-title" className={styles.resourcesSection}>
      <h2 id="resources-title" className={styles.sectionHeading}>
        Resources
      </h2>
      <p className={styles.sectionLead}>Read-only context the server exposes to the client.</p>
      <DataTable
        rows={resources}
        columns={columns}
        rowKey={(row) => row.uri}
        caption="Resources exposed by the server"
      />
    </section>
  );
}
