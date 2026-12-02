import { useEffect } from 'react';
import { useLocation } from 'react-router-dom';
import { DataState } from '../components/DataState';
import { EmptyState } from '../components/EmptyState';
import { Page } from '../components/Page';
import type { Catalog } from '../data/types';
import { useData } from '../data/useData';
import { Intro } from './tools/Intro';
import { ToolIndex } from './tools/ToolIndex';
import { ToolSection } from './tools/ToolSection';
import styles from './tools/tools.module.css';

const generateCommand = 'uv run pme-finance-mcp export-site';

export function ToolsPage() {
  const catalogState = useData<Catalog>('catalog.json');
  const location = useLocation();
  const target = new URLSearchParams(location.search).get('tool');

  useEffect(() => {
    if (!target || catalogState.status !== 'ready') return;
    const element = document.getElementById(target);
    if (!element) return;
    const frame = requestAnimationFrame(() => element.scrollIntoView({ block: 'start' }));
    return () => cancelAnimationFrame(frame);
  }, [target, catalogState.status]);

  if (catalogState.status === 'loading') {
    return (
      <Page title="Tools">
        <DataState status="loading" retry={catalogState.retry} />
      </Page>
    );
  }

  if (catalogState.status === 'error') {
    return (
      <Page title="Tools">
        <DataState status="error" error={catalogState.error} retry={catalogState.retry} />
      </Page>
    );
  }

  const catalog = catalogState.data;

  if (catalog.tools.length === 0) {
    return (
      <Page title="Tools">
        <EmptyState missing="No tool catalog is available." command={generateCommand} />
      </Page>
    );
  }

  return (
    <Page title="Tools">
      <div className={styles.layout}>
        <ToolIndex tools={catalog.tools} active={target} />
        <div className={styles.mainColumn}>
          <Intro />
          {catalog.tools.map((tool) => (
            <ToolSection key={tool.name} tool={tool} />
          ))}
        </div>
      </div>
    </Page>
  );
}
