# ADR 0003: DuckDB as the Analytical Engine

## Status

Accepted, 2026-12-01

## Context

The analytics layer computes the income statement, cash flow, margin by client, receivables aging,
expense breakdowns and anomalies over 24 months of synthetic data for one company. The queries are
grouped aggregations, window calculations (a 3-month mean for runway, a 6-month reference window for
expense spikes) and date arithmetic.

The server must start with one command on a clean machine (`uvx pme-finance-mcp serve --demo`), so no
database service may need to be installed or running. The generator writes CSV files from a fixed
seed, and the analytics functions read them through a connection. The engine choice therefore also
determines how readable the calculations are in code review.

## Decision

- Use DuckDB as the embedded analytical engine. The loader creates tables from the generated CSV
  files, either in a single `.duckdb` file or in memory in demo mode.
- Analytics functions take a `duckdb.DuckDBPyConnection` and issue SQL, so a reviewer can compare a
  `SUM(amount_cents) ... GROUP BY` clause with the definition in `docs/analytics.md`.
- Money columns are `BIGINT` cents, so calculations never pass through floating-point values.
- The Python API is used directly. There is no ORM between the analytics functions and the data.

## Consequences

- Installation adds one wheel and no server process. Nothing is configured before the first run.
- Window functions and date truncation are written in SQL, which keeps the calculations short and
  checkable against the written definitions.
- Tests open an in-memory connection, load a small hand-written fixture and assert on the result.
- The SQL follows DuckDB's dialect. Moving to another engine means rewriting the queries, while the
  function contract (connection and parameters in, Pydantic model out) stays the same.
- The CSV files remain the source of the synthetic data, so they can be diffed and the determinism
  check (same seed, same file hashes) stays simple.
- DuckDB changes its API between releases. The version is pinned in `pyproject.toml` and upgraded on
  purpose.

## Alternatives considered

- SQLite: embedded and mature, with no server. Its row-oriented storage suits point lookups better
  than scans of a few columns, and its default build lacks a population standard deviation, which the
  anomaly rules need.
- pandas only: works in memory, but grouping and joins become chains of method calls that are harder
  to compare with a written definition. Money in float64 columns causes rounding errors.
- PostgreSQL: complete analytical SQL, but it needs a running server with credentials and networking,
  which conflicts with the single-command install and the demo mode.
