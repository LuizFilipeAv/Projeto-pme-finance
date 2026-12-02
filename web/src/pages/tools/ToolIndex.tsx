import { useNavigate } from 'react-router-dom';
import type { CatalogTool } from '../../data/types';
import styles from './tools.module.css';

const sections = [
  { id: 'resources', label: 'Resources' },
  { id: 'prompts', label: 'Prompts' },
];

function href(id: string) {
  return `#/tools?tool=${id}`;
}

export function ToolIndex({ tools, active }: { tools: CatalogTool[]; active: string | null }) {
  const navigate = useNavigate();
  const ids = [...tools.map((tool) => tool.name), ...sections.map((section) => section.id)];
  const current = active && ids.includes(active) ? active : '';

  return (
    <nav className={styles.index} aria-label="On this page">
      <p className={styles.indexTitle}>On this page</p>
      <label className={styles.mobileSelect}>
        <span className="sr-only">Jump to a section</span>
        <select value={current} onChange={(event) => navigate(`/tools?tool=${event.target.value}`)}>
          <option value="" disabled>
            Jump to a section
          </option>
          <optgroup label="Tools">
            {tools.map((tool) => (
              <option key={tool.name} value={tool.name}>
                {tool.name}
              </option>
            ))}
          </optgroup>
          <optgroup label="Sections">
            {sections.map((section) => (
              <option key={section.id} value={section.id}>
                {section.label}
              </option>
            ))}
          </optgroup>
        </select>
      </label>
      <div className={styles.indexDesktop}>
        <p className={styles.indexGroup}>Tools</p>
        <ul className={styles.indexList}>
          {tools.map((tool) => (
            <li key={tool.name}>
              <a
                href={href(tool.name)}
                aria-current={active === tool.name ? 'location' : undefined}
              >
                <code>{tool.name}</code>
              </a>
            </li>
          ))}
        </ul>
        <p className={styles.indexGroup}>Sections</p>
        <ul className={styles.indexList}>
          {sections.map((section) => (
            <li key={section.id}>
              <a
                href={href(section.id)}
                aria-current={active === section.id ? 'location' : undefined}
              >
                {section.label}
              </a>
            </li>
          ))}
        </ul>
      </div>
    </nav>
  );
}
