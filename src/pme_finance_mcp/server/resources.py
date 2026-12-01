"""MCP resources: company profile, data dictionary and glossary."""

from __future__ import annotations

import json

from mcp.server.mcpserver import MCPServer

from pme_finance_mcp.server.runtime import Dataset

DATA_DICTIONARY = """\
# PME Finance data dictionary

All money columns are integer cents. Months use `YYYY-MM`, dates use `YYYY-MM-DD`.
The income statement excludes `taxes` (the DAS is recomputed from revenue) and
`profit_distribution` (partners' withdrawals); the cash flow includes both.

## Tables

### `clients`
| Column | Meaning |
|---|---|
| `client_id` | Primary key, e.g. `C01`. |
| `name` | Fictitious client name. |
| `segment` | Business segment, e.g. `logistics`. |
| `since` | Date the client started. |
| `status` | `active` or `churned` at the end of the period. |

### `contracts`
| Column | Meaning |
|---|---|
| `contract_id` | Primary key, e.g. `K001`. |
| `client_id` | Client that signed the contract. |
| `service_type` | Service sold: social media, ads, consulting, maintenance, website. |
| `monthly_fee_cents` | Fee at contract start, before January readjustment. |
| `start` | First day of the contract. |
| `end` | Last day, or NULL for an open-ended contract. |
| `billing_day` | Day of the month the invoice is issued (1-28). |

### `invoices`
| Column | Meaning |
|---|---|
| `invoice_id` | Primary key, e.g. `INV-202601-001`. |
| `client_id`, `contract_id` | Client and contract billed. |
| `issue_date` | Invoice date; accrual revenue uses this month. |
| `due_date` | `issue_date` plus 15 days. |
| `amount_cents` | Invoice amount in cents. |
| `paid_date` | Payment date, or NULL if still open. |
| `paid_amount_cents` | Amount paid, or 0 when unpaid. |

### `expenses`
| Column | Meaning |
|---|---|
| `expense_id` | Primary key, e.g. `E00001`. |
| `date` | Date the expense was paid. |
| `category` | Operating category, `taxes` or `profit_distribution`. |
| `subcategory` | Detail in snake_case. |
| `amount_cents` | Positive amount in cents. |
| `vendor` | Supplier or payee. |
| `allocated_client_id` | Client directly charged, or NULL. |
| `is_recurring` | True for fixed monthly commitments. |

### `payroll`
| Column | Meaning |
|---|---|
| `month` | Month of the payroll row. |
| `employee_id` | Employee (`EMP01`...) or partner (`PTN01`, `PTN02`). |
| `role` | Job role, including `partner`. |
| `gross_salary_cents` | Gross salary; 0 for partners. |
| `employer_charges_cents` | FGTS only; 0 for partners. |
| `pro_labore_cents` | Partners' pro-labore; 0 for employees. |
| `monthly_hours` | Contractual hours, 160 for employees and 0 for partners. |
| `allocated_hours_by_client` | JSON map of hours charged to each client. |

### `bank_balance`
| Column | Meaning |
|---|---|
| `date` | Last day of the month. |
| `balance_cents` | Closing bank balance after receipts and payments. |

### `prior_history`
| Column | Meaning |
|---|---|
| `month` | One of the 12 months before the period. |
| `gross_revenue_cents` | Revenue used in RBT12. |
| `payroll_cents` | Salaries + FGTS + pro-labore used in Fator R. |

## Definitions used by the tools

- **Gross revenue (accrual)**: sum of `invoices.amount_cents` by `issue_date` month, not by
  payment date.
- **Cost per hour**: (gross salary + employer charges) / `monthly_hours` for one employee-month.
- **Allocated cost**: hours on a client x that employee's cost per hour, plus expenses with
  `allocated_client_id` set to the client.
- **Margin**: client revenue minus allocated cost; `margin_pct` divides it by revenue. Margins are
  before Simples tax.
- **Fixed monthly cost**: payroll for the month plus expenses with `is_recurring = true`.
- **runway**: closing bank balance / mean fixed monthly cost of the last 3 months, in months.
- **Fator R**: payroll of the previous 12 months / RBT12; at least 28% means Anexo III, otherwise
  Anexo V.
- **RBT12**: gross revenue of the 12 months before the reference month, using `prior_history` for
  months outside the period.
- **Open invoice / days overdue**: unpaid at the requested date; days overdue = that date minus
  `due_date`, bucketed as not due, 1-30, 31-60, 61-90 and over 90 days.
"""

GLOSSARY = """\
# Glossary

- **Income statement (DRE)**: a report of revenue, costs and result for a month or range.
  It uses invoices issued in the period, not cash received.
- **Gross revenue (receita bruta)**: everything billed before tax. Net revenue (receita líquida)
  is gross revenue minus Simples Nacional tax.
- **Simples Nacional (Simples Nacional)**: a simplified Brazilian tax regime for small companies,
  paid through a single monthly guide. This server covers only the service annexes III and V.
- **DAS (DAS)**: the single monthly tax payment under Simples Nacional. In the data it is an
  expense in the `taxes` category; the DRE computes the tax instead of reusing it.
- **Annex III / Annex V (Anexo III/V)**: two Simples Nacional tables for services. A higher Fator R
  means the lower-rate Anexo III; a lower Fator R means Anexo V.
- **Fator R (Fator R)**: payroll in the last 12 months divided by revenue in the same window.
  At 28% or above the company uses Anexo III; below 28% it uses Anexo V.
- **RBT12 (receita bruta dos últimos 12 meses)**: receita bruta total dos últimos 12 meses; gross revenue of the 12 months
  before the month being analysed.
- **Effective rate (alíquota efetiva)**: (RBT12 x nominal rate of the band - deduction of the
  band) / RBT12. It is the share of the month's gross revenue paid as Simples tax.
- **Pro-labore (pro-labore)**: the monthly salary partners withdraw from the company. It counts as
  payroll for Fator R, unlike profit distributions.
- **FGTS (FGTS)**: the Brazilian severance fund deposit paid by the employer. It is the only
  employer charge modelled here and counts toward payroll for Fator R.
- **Runway (runway)**: how many months the current bank balance would last if fixed monthly costs
  stayed the same. Less than one month signals liquidity risk.
- **Aging (aging)**: a breakdown of unpaid invoices by how many days they are overdue.
- **Default (inadimplência)**: unpaid invoices past their due date; the tools group them into
  aging buckets and flag clients with several late invoices.
- **Revenue concentration (concentração de receita)**: dependence on one client for more than
  30% of revenue. Losing such a client would strongly affect the business.
- **Margin (margem)**: revenue minus the cost attributed to the work that produced it. A negative
  margin means the client costs more than it brings in.
"""


def register_resources(server: MCPServer, dataset: Dataset) -> None:
    """Register company://profile, company://data-dictionary and company://glossary."""

    @server.resource(
        "company://profile",
        name="profile",
        title="Company profile",
        description="Fictitious company, tax regime, available months and dataset version.",
        mime_type="application/json",
    )
    def profile() -> str:
        """Fictitious company profile, tax regime, period and data version."""
        payload: dict[str, object] = {
            "company": dict(dataset.metadata.company),
            "tax_regime": "Simples Nacional (Anexo III or V by Fator R)",
            "fator_r_threshold_pct": 28,
            "first_month": dataset.metadata.start_month,
            "last_month": dataset.metadata.end_month,
            "months": dataset.metadata.months,
            "data_version": dataset.metadata.data_version,
            "disclaimer": "Fictitious company with synthetic data. Educational, not tax advice.",
        }
        return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"

    @server.resource(
        "company://data-dictionary",
        name="data_dictionary",
        title="Data dictionary",
        description="Tables, columns and metric definitions used by the tools.",
        mime_type="text/markdown",
    )
    def data_dictionary() -> str:
        """Tables, columns and metric definitions used by the tools."""
        return DATA_DICTIONARY

    @server.resource(
        "company://glossary",
        name="glossary",
        title="Glossary",
        description="Plain-language definitions of accounting and Simples Nacional terms.",
        mime_type="text/markdown",
    )
    def glossary() -> str:
        """Plain-language definitions of accounting and tax terms."""
        return GLOSSARY
