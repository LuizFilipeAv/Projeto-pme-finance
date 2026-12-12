export function DataState({
  status,
  error,
  retry,
}: {
  status: 'loading' | 'error';
  error?: string;
  retry: () => void;
}) {
  return status === 'loading' ? (
    <div className="data-skeleton" aria-label="Loading data" />
  ) : (
    <p role="alert" className="state-enter">
      {error ?? 'Data could not be loaded.'}{' '}
      <button type="button" onClick={retry}>
        Retry
      </button>
    </p>
  );
}
