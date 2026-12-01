import { useCallback, useEffect, useState } from 'react';
type State<T> =
  | { status: 'loading' }
  | { status: 'error'; error: string }
  | { status: 'ready'; data: T };
export function useData<T>(file: string): State<T> & { retry: () => void } {
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<State<T>>({ status: 'loading' });
  const retry = useCallback(() => setAttempt((value) => value + 1), []);
  useEffect(() => {
    let active = true;
    setState({ status: 'loading' });
    void fetch(`${import.meta.env.BASE_URL}data/${file}`)
      .then(async (response) => {
        if (!response.ok) throw new Error(`Could not load ${file}.`);
        return response.json() as Promise<T>;
      })
      .then((data) => active && setState({ status: 'ready', data }))
      .catch(
        (error: unknown) =>
          active &&
          setState({
            status: 'error',
            error: error instanceof Error ? error.message : 'Could not load data.',
          }),
      );
    return () => {
      active = false;
    };
  }, [attempt, file]);
  return { ...state, retry };
}
