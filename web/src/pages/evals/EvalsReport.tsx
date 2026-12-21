import type { EvalTrace } from '../../data/types';
import type { EvalReport } from './types';
import { CategoryTable } from './CategoryTable';
import { HeadlineComparison } from './HeadlineComparison';
import { InventedFigures } from './InventedFigures';
import { JudgeNotice } from './JudgeNotice';
import { JudgeScores } from './JudgeScores';
import { ModelTable } from './ModelTable';
import { ReportMeta } from './ReportMeta';
import { TraceExplorer } from './TraceExplorer';
import styles from './EvalsReport.module.css';

export interface EvalsReportProps {
  report: EvalReport;
  traces: EvalTrace[];
}

export function EvalsReport({ report, traces }: EvalsReportProps) {
  return (
    <div className={`${styles.stack} stagger`}>
      <p className={styles.note}>
        The company is fictitious and its data is synthetic. The numbers on this page come from the
        latest eval report.
      </p>
      <p>
        LLMs get numbers wrong. This project moves the math into tested tools and measures the
        difference with evals: raw data against MCP tools, and a local model against Gemini.
      </p>
      <JudgeNotice report={report} />
      <HeadlineComparison report={report} />
      <ModelTable report={report} />
      <JudgeScores report={report} />
      <CategoryTable report={report} />
      <InventedFigures report={report} traces={traces} />
      <TraceExplorer traces={traces} />
      <ReportMeta report={report} />
    </div>
  );
}
