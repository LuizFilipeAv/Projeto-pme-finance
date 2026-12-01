# Data model and synthetic generator

This document is the contract for the `data/` layer: table schemas, file formats, the generator
rules and the planted scenarios (A1–A7). Analytics code and tests rely on it.

All money is integer cents (`Cents`). The fictitious company is **Ipê Studio Digital Ltda.**, a
digital services agency taxed under Simples Nacional (Anexo III or V depending on the Fator R).

## 1. Files

`pme-finance-mcp generate --seed 42 --months 24 --out data/` writes:

| File | Content |
|---|---|
| `clients.csv`, `contracts.csv`, `invoices.csv`, `expenses.csv`, `payroll.csv`, `bank_balance.csv`, `prior_history.csv` | One file per table (schemas below) |
| `metadata.json` | Company profile, period, seed, opening balance, `data_version` |
| `ground_truth.json` | Planted scenarios A1–A7 and the facts the tools must surface |

CSV format: UTF-8, `\n` line endings, header row, `,` separator, ISO dates (`YYYY-MM-DD`),
months as `YYYY-MM`, booleans `true`/`false`, NULL as an empty field. Rows sorted by primary key.
JSON files: `indent=2`, `sort_keys=True`, trailing newline. Same seed ⇒ byte-identical files.

`data_version` = first 12 hex chars of SHA-256 over the concatenated CSV bytes in the table order above.

## 2. Tables

### clients
| column | type | notes |
|---|---|---|
| client_id | VARCHAR PK | `C01`…`C20` |
| name | VARCHAR | fictitious |
| segment | VARCHAR | e.g. `logistics`, `health`, `retail` |
| since | DATE | customer since |
| status | VARCHAR | `active` if it has a contract active in the last month of the period, else `churned` |

### contracts
| column | type | notes |
|---|---|---|
| contract_id | VARCHAR PK | `K001`… |
| client_id | VARCHAR FK | |
| service_type | VARCHAR | `social_media`, `performance_ads`, `consulting`, `maintenance`, `website` |
| monthly_fee_cents | BIGINT | fee at contract start (see readjustment) |
| start | DATE | first day of a month |
| end | DATE NULL | last day of a month; NULL = open-ended |
| billing_day | INTEGER | 1–28 |

### invoices
| column | type | notes |
|---|---|---|
| invoice_id | VARCHAR PK | `INV-YYYYMM-NNN` (NNN sequential within the month, ordered by contract_id) |
| client_id, contract_id | VARCHAR FK | |
| issue_date | DATE | `billing_day` of the month |
| due_date | DATE | issue_date + 15 days |
| amount_cents | BIGINT | fee in force that month |
| paid_date | DATE NULL | NULL if unpaid at the end of the period |
| paid_amount_cents | BIGINT | `amount_cents` when paid, `0` when unpaid |

### expenses
| column | type | notes |
|---|---|---|
| expense_id | VARCHAR PK | `E00001`…, numbered after sorting by (date, category, vendor, amount) |
| date | DATE | |
| category | VARCHAR | see list below |
| subcategory | VARCHAR | free text, snake_case |
| amount_cents | BIGINT | > 0 |
| vendor | VARCHAR | |
| allocated_client_id | VARCHAR NULL | cost attributable to one client |
| is_recurring | BOOLEAN | monthly fixed commitment |

Categories: `rent`, `utilities`, `software`, `accounting`, `contractors`, `marketing`,
`bank_fees`, `office`, `travel`, `equipment` (operating expenses) and two **non-operating**
categories: `taxes` (Simples Nacional DAS payments) and `profit_distribution` (partners' withdrawals).
The income statement (DRE) excludes both: tax is computed from revenue (see §4) and distributions
are below the line. The cash flow includes every expense row.

### payroll
| column | type | notes |
|---|---|---|
| month | VARCHAR | `YYYY-MM`; PK (month, employee_id) |
| employee_id | VARCHAR | `EMP01`…`EMP08` (CLT), `PTN01`, `PTN02` (partners) |
| role | VARCHAR | `designer`, `developer`, `social_media`, `account_manager`, `ads_analyst`, `partner` |
| gross_salary_cents | BIGINT | 0 for partners; doubled in December (13th salary) |
| employer_charges_cents | BIGINT | FGTS = 8% of gross (half-even); 0 for partners |
| pro_labore_cents | BIGINT | partners only |
| monthly_hours | INTEGER | 160 for CLT, 0 for partners |
| allocated_hours_by_client | JSON | `{"C01": 40, ...}` sorted keys; `{}` for partners |

Simplification: CPP (employer INSS) is included in the DAS for Anexos III and V, so the only employer
charge modeled is FGTS. Payroll is paid on the last day of the month.

### bank_balance
| column | type | notes |
|---|---|---|
| date | DATE PK | last day of each month |
| balance_cents | BIGINT | opening balance + Σ paid invoices − Σ expenses − Σ payroll, cumulative |

### prior_history
Monthly aggregates for the 12 months **before** the period (needed for RBT12 and Fator R, which
look at the 12 months before the reference month).

| column | type | notes |
|---|---|---|
| month | VARCHAR PK | `YYYY-MM` |
| gross_revenue_cents | BIGINT | |
| payroll_cents | BIGINT | Fator R payroll (salaries + FGTS + pro-labore) |

## 3. Definitions shared by generator and analytics

- **Gross revenue of month M** (accrual basis): Σ `invoices.amount_cents` with `issue_date` in M.
- **Fator R payroll of month M**: Σ (gross_salary + employer_charges + pro_labore) of M.
- **RBT12(M)** and **payroll12(M)**: sums over the 12 months before M (M-12 … M-1), using
  `prior_history` for months before the period.
- **Fator R(M)** = payroll12 / RBT12. ≥ 0.28 ⇒ Anexo III, else Anexo V.
- **Simples tax of month M** = revenue(M) × effective rate of the annex in force in M, half-even to the cent.
- **Fixed monthly cost of M** = payroll total of M + Σ expenses of M with `is_recurring = true`.
- **Runway at the end of M** = balance(M) ÷ mean fixed monthly cost of the last 3 months (M-2…M).
- **Cost per hour** of an employee in M = (gross + employer charges) ÷ monthly_hours.

## 4. Generator rules (default period 2025-01 … 2026-12, seed 42)

Randomness only through one `random.Random(seed)`; draw order is fixed. No numpy.

**Opening balance:** R$ 95.000,00 on the day before the first month.

**prior_history (2024):** revenue grows linearly from R$ 96.000 (Jan) to R$ 104.000 (Dec);
payroll R$ 24.000/month, R$ 43.000 in December (13th salary).

**Clients and contracts** (fees in R$/month; contracts open-ended unless an end is given):

| id | name | segment | since | contracts |
|---|---|---|---|---|
| C01 | Atlântica Logística S.A. | logistics | 2023-03-01 | social_media 13.500; performance_ads 11.000; consulting 10.500 |
| C02 | Verde Vale Orgânicos | food | 2024-01-01 | social_media 5.200; website 6.000 (2025-05…2025-07) |
| C03 | Clínica Sorriso Pleno | health | 2023-08-01 | social_media 4.800; maintenance 1.500 |
| C04 | Ferragens Nordeste | retail | 2024-05-01 | performance_ads 4.500 |
| C05 | Escola Caminhos do Saber | education | 2022-11-01 | social_media 5.500; maintenance 1.800 |
| C06 | Pousada Maré Alta | hospitality | 2024-02-01 | social_media 3.900 |
| C07 | Studio Pilates Equilíbrio | fitness | 2024-09-01 | social_media 2.800 |
| C08 | Moura & Lins Advocacia | legal | 2023-01-01 | consulting 6.000; maintenance 1.400; website 7.000 (2026-09…2026-11) |
| C09 | Café Grão Nobre | food | 2024-06-01 | social_media 3.600 |
| C10 | Imobiliária Horizonte | real_estate | 2023-10-01 | performance_ads 5.800; maintenance 1.600 |
| C11 | Moda Brisa | fashion | 2024-04-01 | social_media 4.200; performance_ads 3.800 (both end 2026-11) |
| C12 | Construtora Pedra Firme | construction | 2025-03-01 | consulting 7.000 (2025-03…2026-02) |
| C13 | Pet Shop Amigo Fiel | pets | 2025-06-01 | social_media 3.300 |
| C14 | Ótica Visão Clara | retail | 2025-09-01 | performance_ads 3.500 |
| C15 | Laboratório BioAnálise | health | 2026-02-01 | social_media 5.000; maintenance 1.500 |
| C16 | Academia Força Total | fitness | 2025-01-01 | social_media 3.000 (2025-01…2025-10) |
| C17 | Restaurante Sabor da Serra | food | 2025-03-01 | website 7.500 (2025-03…2025-05) |
| C18 | Hotel Vista Mar | hospitality | 2025-08-01 | website 9.000 (2025-08…2025-10) |
| C19 | Rota Certa Tecnologia | technology | 2026-04-01 | website 10.000 (2026-04…2026-06) |
| C20 | Cervejaria Lúpulo Sul | food | 2026-08-01 | website 8.000 (2026-08…2026-10) |

Contracts starting before the period start on the first period month. `billing_day` = rng 1–10.

- **Readjustment:** every January, open-ended contracts that started before that January get +5%
  (half-even to the cent). Website projects are never readjusted.
- **Seasonality:** `performance_ads` contracts are paused in January (no invoice). No website
  project starts in December or January.
- **Payment behaviour** (per invoice, rng): 70% pay `due − rng(0..5)` days, 25% `due + rng(1..15)`,
  5% `due + rng(16..40)`. A `paid_date` after the period end becomes NULL.

**Payroll** (2025 gross R$; +5% each January from the second year, half-even):
EMP01 designer 2.400 · EMP02 designer 2.700 · EMP03 developer 3.300 · EMP04 developer 3.700 ·
EMP05 social_media 2.000 · EMP06 social_media 2.100 · EMP07 account_manager 2.800 · EMP08 ads_analyst 2.400.
Partners PTN01, PTN02: pro-labore R$ 1.518 each.

**Hours allocation:** each CLT employee allocates 136 of the 160 hours (85%) to the clients active
that month whose services match the role, proportional to the weight Σ fee of the matching contracts;
integer hours via largest remainder (ties by client_id). Role → services: designer → social_media,
website; developer → website, maintenance; social_media → social_media; ads_analyst → performance_ads;
account_manager → all. **C07's weight is multiplied by 4** (over-servicing, scenario A1).
Employees with no matching client that month allocate nothing.

**Recurring expenses** (R$/month, day of month; +6% software and +4.5% rent every January from the
second year):

| category | subcategory | vendor | amount | day | allocated |
|---|---|---|---|---|---|
| rent | office_rent | Central Imóveis Comerciais | 6.800 | 5 | |
| utilities | electricity | Energia Sul Distribuidora | 650 ± 15% (rng, rounded to R$ 1) | 12 | |
| utilities | internet | NetFibra Telecom | 300 | 15 | |
| software | workspace | Workspace Suite | 420 | 2 | |
| software | design | DesignCloud | 1.350 | 3 | |
| software | project_management | ProjectBoard | 380 | 4 | |
| software | social_scheduling | SocialScheduler | 690 | 6 | |
| software | hosting | HostingPro | 520 | 8 | |
| software | analytics | AdsAnalytics | 450 | 9 | |
| accounting | bookkeeping | Contábil Alfa | 1.800 | 10 | |
| contractors | video_editing | Freela Video Lab | 2.400 | 25 | C07 |
| contractors | copywriting | Copy Criativa ME | 3.200 | 25 | C01 |
| contractors | motion_design | Motion Frame Studio | 2.000 | 25 | C01 |
| marketing | own_ads | Meta Ads | 1.200 | 3 | |
| bank_fees | account_fees | Banco Horizonte | 189 | 1 | |

**Variable expenses** (`is_recurring = false`):
- `contractors/web_development`, vendor "Dev Sprint ME", 30% of the project's monthly fee (whole
  reais) on day 25 of each month of every website project, allocated to the project's client.
  Amounts differ per project, so overlapping projects never look like duplicate payments.
- `office/supplies`: one per month, rng R$ 200–600 (whole reais), day rng 1–28, vendor from
  ["Papelaria Central", "Kalunga Express", "Mercado do Escritório"].
- `travel/client_visit`: rng 0–2 per month, R$ 300–1.500 (whole reais), day rng 1–28, vendor
  "Viagens Rápidas"; each one allocated to C01 with probability 0.5.
- `equipment/laptop`: R$ 8.500 on 2025-07-14, vendor "TecnoMaster Equipamentos".
- `taxes/das`: Simples tax of month M paid on day 20 of M+1, vendor "Receita Federal - DAS"
  (the last month's DAS falls outside the period).
- `profit_distribution/partners`: on the last day of the month, after everything else, if the
  balance exceeds 2 × fixed monthly cost of that month, withdraw the excess rounded **down** to a
  multiple of R$ 5.000, vendor "Sócios - distribuição de lucros".

## 5. Planted scenarios (ground truth)

Each scenario is applied by `data/scenarios.py` and recorded in `ground_truth.json` under its id.
Scenarios whose dates fall outside a non-default period are skipped and not recorded.

| id | Plant | Recorded facts |
|---|---|---|
| A1 | C07 over-serviced (weight ×4 in hours) + dedicated contractor (Freela Video Lab) | `client_id`, total revenue, total allocated cost, margin (cents) over the period; margin < 0 |
| A2 | `software/annual_license`, vendor "VectorPro Licenses", R$ 7.300 on 2026-05-18 | `category`, `month`, extra amount, month total, 6-month mean before |
| A3 | Partners' pro-labore raised to R$ 9.000 each from 2026-03 | first month whose annex differs from the previous month, `from_annex`, `to_annex`, Fator R before/after, tax of that month under both annexes |
| A4 | C11 invoices issued 2026-09, 2026-10, 2026-11 never paid | `client_id`, invoice ids, days overdue at period end, total overdue |
| A5 | C01 large retainer | `client_id`, revenue share over the period (> 0.30) |
| A6 | Equipment purchase R$ 70.000 on 2026-02-09 (vendor "TecnoMaster Equipamentos", `equipment/workstations`) + C01's 2026-02 invoices paid on 2026-03-20 | `month`, balance, fixed monthly cost mean, runway < 1 |
| A7 | Duplicate of Contábil Alfa R$ 1.800 dated 2025-09-12 (original 2025-09-10) | both `expense_id`s, vendor, amount |

The generator validates its own output and raises if an invariant fails: A1 margin < 0; A3 has
exactly one annex switch in the period and Fator R < 0.28 for every month before it; A5 share > 0.30
and every other client < 0.30; A6 runway < 1 only in the planted month; A7 is the only pair of
expenses with the same vendor and amount at most 3 days apart; balance identity holds every month.
