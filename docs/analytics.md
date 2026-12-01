# Analytics contract

Every function in `src/pme_finance_mcp/analytics/` has the shape
`(conn: duckdb.DuckDBPyConnection, params...) -> <PydanticModel>` and is pure: no MCP, no LLM, no
clock, no I/O other than reading the connection. Shared definitions are in
[data-model.md §3](data-model.md#3-definitions-shared-by-generator-and-analytics).

Conventions:
- Money fields are `Money {cents: int, brl: str}` built with `money(cents)`.
- Percentages are `Decimal` in percent units with 2 places, half-even (`25.73` means 25.73%).
  Ratios that cannot be computed (division by zero) are `None`.
- Periods are `YYYY-MM`, ranges inclusive. A month outside the data raises `PeriodOutOfRangeError`
  (message lists the available range). Unknown ids raise `NotFoundError`. Both subclass
  `AnalyticsError`; the MCP layer turns them into tool errors.
- Lists are sorted deterministically and capped (`limit` parameters) to keep tool output small.

## Income statement (DRE) — `income_statement(conn, start, end, group_by)`

Per month (or one `total` row):
- `gross_revenue` = Σ invoices issued in the month (accrual).
- `simples_tax` = Σ per month of `monthly_tax(revenue, RBT12, annex)` (data-model §3).
- `net_revenue` = gross_revenue − simples_tax.
- `cost_of_services` = payroll (gross + charges + pro-labore) + expenses of category `contractors`.
- `operating_expenses` = other expense categories, broken down by category
  (`taxes` and `profit_distribution` are excluded: not operating).
- `operating_result` = net_revenue − cost_of_services − operating_expenses.
- `operating_margin_pct` = operating_result ÷ gross_revenue.

## Cash flow — `cash_flow(conn, start, end)`

Per month: opening balance, inflows (invoice payments received), outflows split into payroll,
operating expenses, taxes and profit distributions, closing balance (`bank_balance`), fixed monthly
cost 3-month mean and `runway_months` = closing ÷ that mean (2 places). Summary: totals, the month
with the lowest runway and the months with runway < 1.

## Margin by client — `margin_by_client(conn, start, end, top_n)`

- `labor_cost` = Σ over employee-months of hours on the client × cost per hour, where
  cost per hour = (gross + charges) ÷ monthly_hours, computed exactly and rounded half-even once
  per client.
- `direct_expenses` = Σ expenses with `allocated_client_id` = client.
- `allocated_cost` = labor_cost + direct_expenses; `margin` = revenue − allocated_cost;
  `margin_pct` = margin ÷ revenue; `revenue_share_pct` = revenue ÷ total revenue.
- Summary: total revenue, total allocated cost, `unallocated_cost` (payroll and expenses not
  attributed to any client), the largest revenue share and a `concentration_risk` flag
  (share > 30%), and `negative_margin_clients` (always complete, even when `top_n` truncates).
- Rows sorted by revenue descending, then client_id.
- Margins are before Simples tax.

## Receivables aging — `receivables_aging(conn, as_of)`

Open invoices at `as_of`: issued on or before `as_of` and unpaid at that date
(`paid_date` NULL or after `as_of`). Days overdue = as_of − due_date. Buckets: `not_due` (≤ 0),
`d1_30`, `d31_60`, `d61_90`, `d90_plus`. Per client: bucket totals, number of overdue invoices,
oldest days overdue, the overdue invoice ids. Totals per bucket and `total_overdue`.

## Expense breakdown — `expense_breakdown(conn, period, compare_to=None)`

Operating expenses + contractors of `period` by category (taxes and distributions excluded).
`compare_to` defaults to the previous month. Per category: amount, comparison amount, delta in
cents and delta % (None when the comparison is 0). Sorted by amount descending.

## Anomaly detection — `detect_anomalies(conn, start, end, sensitivity)`

| type | rule |
|---|---|
| `expense_spike` | category total of month M vs the mean and population std. dev. of the 6 previous months (at least 3 months of history): increase > k × std **and** increase ≥ `min_increase_pct` × mean **and** increase ≥ R$ 500. |
| `duplicate_expense` | two expenses with the same vendor and amount, dates at most 3 days apart. |
| `revenue_concentration` | a client with > 30% of the revenue of the range. |
| `negative_margin_client` | a client with margin < 0 in the range (margin-by-client rules). |
| `low_runway` | a month with runway < 1. |
| `overdue_concentration` | a client with ≥ 2 invoices more than 30 days overdue at the end of the range. |

Sensitivity: `low` k = 3, min_increase_pct = 100%; `medium` k = 2, 75%; `high` k = 1.5, 50%.
Each anomaly: type, severity (`high`/`medium`/`low`), month (if any), client_id (if any),
`impact` in Money, a one-line description and `evidence` (the numbers that justify it).
Sorted by severity, then impact descending.

## Fator R — `fator_r_report(conn, reference_month)`

Window = the 12 months before `reference_month`. Returns payroll_12m, RBT12, Fator R (%), annex,
effective rate, revenue and tax of the reference month, the same tax under the other annex and the
difference, the extra 12-month payroll needed to reach 28% (0 when already in Anexo III), and the
annex timeline of every month in the data with the list of annex changes.

## What-if — `simulate_scenario(conn, start, end, changes)`

Recomputes the income statement of the range with the changes applied, month by month:
- `price_change_pct`: every invoice amount × (1 + pct/100).
- `drop_client_id`: removes the client's revenue and its `direct_expenses` (labor stays: people are
  not fired in the simulation).
- `add_payroll_cents`: extra monthly payroll (counts for Fator R).
- `cut_expense_category_pct`: `{category, pct}` reduction of one operating category.
Taxes are recomputed with the simulated RBT12/payroll12 (annex can change). Output: base vs simulated
gross revenue, tax, costs, operating result, the difference in result and in cash (equal to the
result difference: the simulation assumes accrual = cash) and Fator R of the last month, base vs
simulated.
