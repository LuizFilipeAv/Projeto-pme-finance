import { useEffect } from 'react';
import { useLocation } from 'react-router-dom';
import { DataState } from '../components/DataState';
import { EmptyState } from '../components/EmptyState';
import { Page } from '../components/Page';
import type { Catalog, ToolExamples } from '../data/types';
import { useData } from '../data/useData';
import { InstallSnippets } from './tools/InstallSnippets';
import { Intro } from './tools/Intro';
import { PromptsSection } from './tools/PromptsSection';
import { ResourcesSection } from './tools/ResourcesSection';
import { ToolIndex } from './tools/ToolIndex';
import { ToolSection } from './tools/ToolSection';
import styles from './tools/tools.module.css';

const generateCommand = 'uv run pme-finance-mcp export-site';

export function ToolsPage() {
  const catalogState = useData<Catalog>('catalog.json');
  const examplesState = useData<ToolExamples>('tool_examples.json');
  const location = useLocation();
  const target = new URLSearchParams(location.search).get('tool');

  useEffect(() => {
    if (!target || catalogState.status !== 'ready') return;
    const element = document.getElementById(target);
    if (!element) return;
    const frame = requestAnimationFrame(() => element.scrollIntoView({ block: 'start' }));
    return () => cancelAnimationFrame(frame);
  }, [target, catalogState.status]);

  const retry = () => {
    catalogState.retry();
    examplesState.retry();
  };

  if (catalogState.status === 'loading' || examplesState.status === 'loading') {
    return (
      <Page title="Tools">
        <DataState status="loading" retry={retry} />
      </Page>
    );
  }

  if (catalogState.status === 'error' || examplesState.status === 'error') {
    const error =
      catalogState.status === 'error'
        ? catalogState.error
        : examplesState.status === 'error'
          ? examplesState.error
          : undefined;
    return (
      <Page title="Tools">
        <DataState status="error" error={error} retry={retry} />
      </Page>
    );
  }

  const catalog = catalogState.data;
  const examples = examplesState.data;
  const exampleByTool = new Map(examples.map((example) => [example.tool, example]));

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
        <div className={`${styles.mainColumn} stagger`}>
          <Intro />
          {catalog.tools.map((tool) => (
            <ToolSection key={tool.name} tool={tool} example={exampleByTool.get(tool.name)} />
          ))}
          <ResourcesSection resources={catalog.resources} />
          <PromptsSection prompts={catalog.prompts} />
          <InstallSnippets />
        </div>
      </div>
    </Page>
  );
}
