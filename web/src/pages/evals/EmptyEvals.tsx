import { CodeBlock } from '../../components/CodeBlock';
import styles from './EmptyEvals.module.css';

export function EmptyEvals() {
  return (
    <div className={styles.stack}>
      <section aria-labelledby="evals-measured">
        <h2 id="evals-measured">What the eval suite measures</h2>
        <p>
          The company is fictitious and its data is synthetic. The evals measure numeric accuracy
          against a 42-question golden set generated from the code, never typed by hand; invented
          figures, where every R$ or % in an answer must appear in a tool output; tool selection; an
          LLM judge with a rubric calibrated against 10 human labels; cost, which is zero on local
          and free models plus an estimate if it were a paid API; and latency.
        </p>
      </section>
      <section aria-labelledby="evals-run">
        <h2 id="evals-run">Run them for free</h2>
        <p>
          The default provider is Ollama on the local machine, so no paid key is needed. Run the
          smoke subset first, then build the report the site reads.
        </p>
        <CodeBlock>uv run python -m evals.run --provider ollama --subset smoke</CodeBlock>
        <p>
          When a run finishes, generate the latest report. This page keeps an honest empty state
          until that report exists.
        </p>
        <CodeBlock>uv run python -m evals.report --latest</CodeBlock>
      </section>
    </div>
  );
}
