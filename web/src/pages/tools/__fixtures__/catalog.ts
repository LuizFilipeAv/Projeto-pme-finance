import type { Catalog, ToolExamples } from '../../../data/types';

export const catalogFixture: Catalog = {
  tools: [
    {
      name: 'list_available_periods',
      title: null,
      description:
        'List the months covered by the data, the client ids and the expense categories.\n\n        It returns no financial figures.\n        ',
      input_schema: {
        properties: {},
        title: 'list_available_periodsArguments',
        type: 'object',
      },
      output_schema: {
        properties: {},
        title: 'AvailablePeriods',
        type: 'object',
      },
      read_only: true,
    },
    {
      name: 'compute_fator_r',
      title: null,
      description:
        'Simples Nacional Fator R for a month: payroll over the last twelve months.\n\n        It compares the effective rate with the other annex.\n        ',
      input_schema: {
        properties: {
          reference_month: {
            description: 'Month in YYYY-MM format, e.g. 2026-03.',
            title: 'Reference Month',
            type: 'string',
          },
        },
        required: ['reference_month'],
        title: 'compute_fator_rArguments',
        type: 'object',
      },
      output_schema: {
        properties: {},
        title: 'FatorRReport',
        type: 'object',
      },
      read_only: true,
    },
  ],
  resources: [
    {
      description: 'Fictitious company, tax regime, available months and dataset version.',
      mime_type: 'application/json',
      name: 'profile',
      uri: 'company://profile',
    },
  ],
  prompts: [
    {
      arguments: [
        {
          description: 'Month to review, in YYYY-MM format, e.g. 2026-03.',
          name: 'month',
          required: true,
        },
      ],
      description:
        'Month-end close review: DRE, cash, anomalies and Fator R, then an executive summary.',
      name: 'monthly_close_review',
    },
  ],
};

export const examplesFixture: ToolExamples = [
  {
    tool: 'list_available_periods',
    arguments: {},
    output: {
      first_month: '2025-01',
      last_month: '2026-12',
      months: ['2025-01', '2025-02'],
      clients: [],
      expense_categories: ['payroll', 'software'],
      provenance: {
        tool: 'list_available_periods',
        params: {},
        computed_at: '2026-01-01T00:00:00+00:00',
        data_version: '2026-12-31',
      },
    },
  },
  {
    tool: 'compute_fator_r',
    arguments: { reference_month: '2026-07' },
    output: {
      reference_month: '2026-07',
      window_start: '2025-08',
      window_end: '2026-07',
      fator_r_pct: '30.37',
      threshold_pct: '28.00',
      annex: 'III',
      other_annex: 'V',
      provenance: {
        tool: 'compute_fator_r',
        params: { reference_month: '2026-07' },
        computed_at: '2026-01-01T00:00:00+00:00',
        data_version: '2026-12-31',
      },
    },
  },
];
