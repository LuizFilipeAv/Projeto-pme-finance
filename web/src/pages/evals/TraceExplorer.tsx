import { useSearchParams } from 'react-router-dom';
import type { EvalTrace } from '../../data/types';
import { categoryLabel, modeLabel } from './metrics';
import { TraceDetail } from './TraceDetail';
import styles from './TraceExplorer.module.css';

function traceKey(trace: EvalTrace): string {
  return `${trace.question_id}|${trace.model}|${trace.mode}`;
}

function options(values: string[]): string[] {
  return [...new Set(values)].sort((a, b) => a.localeCompare(b));
}

export function TraceExplorer({ traces }: { traces: EvalTrace[] }) {
  const [params, setParams] = useSearchParams();
  const category = params.get('c') ?? '';
  const model = params.get('m') ?? '';
  const mode = params.get('mode') ?? '';
  const questionId = params.get('q') ?? '';

  const categories = options(traces.map((trace) => trace.category));
  const models = options(traces.map((trace) => trace.model));
  const modes = options(traces.map((trace) => trace.mode));

  const filtered = traces.filter(
    (trace) =>
      (category === '' || trace.category === category) &&
      (model === '' || trace.model === model) &&
      (mode === '' || trace.mode === mode),
  );

  const selected =
    traces.find(
      (trace) =>
        trace.question_id === questionId &&
        (model === '' || trace.model === model) &&
        (mode === '' || trace.mode === mode),
    ) ?? traces.find((trace) => trace.question_id === questionId);

  function update(key: string, value: string) {
    const next = new URLSearchParams(params);
    if (value === '') next.delete(key);
    else next.set(key, value);
    if (key !== 'q') next.delete('q');
    setParams(next);
  }

  function select(trace: EvalTrace) {
    const next = new URLSearchParams();
    if (category !== '') next.set('c', category);
    next.set('q', trace.question_id);
    next.set('m', trace.model);
    next.set('mode', trace.mode);
    setParams(next);
  }

  if (traces.length === 0) {
    return (
      <section aria-labelledby="evals-traces">
        <h2 id="evals-traces">Trace explorer</h2>
        <p>
          This data file has no traces, so there is nothing to open here. The report numbers above
          do not depend on them.
        </p>
      </section>
    );
  }

  return (
    <section aria-labelledby="evals-traces">
      <h2 id="evals-traces">Trace explorer</h2>
      <p>
        Each trace is one question answered by one model in one mode. Filter the set, then open a
        trace to see every tool call and the final answer.
      </p>
      <div className={styles.filters}>
        <label>
          Category
          <select value={category} onChange={(event) => update('c', event.target.value)}>
            <option value="">All categories</option>
            {categories.map((value) => (
              <option key={value} value={value}>
                {categoryLabel(value)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Model
          <select value={model} onChange={(event) => update('m', event.target.value)}>
            <option value="">All models</option>
            {models.map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
        </label>
        <label>
          Mode
          <select value={mode} onChange={(event) => update('mode', event.target.value)}>
            <option value="">All modes</option>
            {modes.map((value) => (
              <option key={value} value={value}>
                {modeLabel(value)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <p className={styles.count} aria-live="polite">
        {filtered.length} trace{filtered.length === 1 ? '' : 's'}
      </p>
      <div className={styles.layout}>
        {filtered.length === 0 ? (
          <p>No traces match these filters.</p>
        ) : (
          <ul className={styles.list} aria-label="Filtered traces">
            {filtered.map((trace) => {
              const active = selected !== undefined && traceKey(selected) === traceKey(trace);
              return (
                <li key={traceKey(trace)}>
                  <button
                    type="button"
                    aria-pressed={active}
                    className={styles.trace}
                    onClick={() => select(trace)}
                  >
                    <span className={styles.id}>{trace.question_id}</span>
                    <span className={styles.question}>{trace.question}</span>
                    <span className={styles.meta}>
                      {trace.model} · {modeLabel(trace.mode)}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
        {selected ? (
          <TraceDetail key={traceKey(selected)} trace={selected} />
        ) : (
          <div className={styles.detail}>
            <p>Select a trace to see the question, tool calls and final answer.</p>
          </div>
        )}
      </div>
    </section>
  );
}
