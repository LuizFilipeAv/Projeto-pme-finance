import { DataState } from '../../components/DataState';
import { Page } from '../../components/Page';
import { useData } from '../../data/useData';
import type { Evals } from '../../data/types';
import { EmptyEvals } from './EmptyEvals';
import { EvalsReport } from './EvalsReport';

export function EvalsScreen() {
  const state = useData<Evals>('evals.json');
  return (
    <Page title="Evals">
      {state.status === 'ready' ? (
        state.data.status === 'ready' ? (
          <EvalsReport report={state.data.report} traces={state.data.traces} />
        ) : (
          <EmptyEvals />
        )
      ) : (
        <DataState
          status={state.status}
          error={state.status === 'error' ? state.error : undefined}
          retry={state.retry}
        />
      )}
    </Page>
  );
}
