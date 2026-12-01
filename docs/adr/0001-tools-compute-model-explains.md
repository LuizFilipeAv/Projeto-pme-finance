# ADR 0001: Tools Compute, the Model Explains

## Status

Accepted, 2026-12-01

## Context

`pme-finance-mcp` answers financial questions about a small business through an MCP client:
income statement, cash flow, margin by client, receivables aging, anomalies, the Simples Nacional
Fator R and what-if scenarios. A language model can call tools and write fluent answers, but it is
unreliable at arithmetic over long tables. It sums wrongly, rounds inconsistently and invents figures
when the data is missing from its context. A plausible wrong number is worse than none, so the project
needs a rule for where calculations happen and a way to measure it.

## Decision

- Every number returned to the user is computed by deterministic Python code in
  `src/pme_finance_mcp/analytics/` and `src/pme_finance_mcp/tax/`. Business arithmetic does not
  appear in the server adapters, the prompts or the evals harness.
- The model chooses tools and parameters, composes the answer from tool outputs and explains the
  result. It does not recalculate figures.
- Tools return money as integer cents (`Cents`), as a formatted BRL string, and with a `provenance`
  block (`tool`, `params`, `computed_at`, `data_version`).
- Analytics functions are pure: a DuckDB connection and validated parameters in, a Pydantic model
  out. They import nothing from MCP or from an LLM SDK.
- Groundedness is an eval metric. The provenance check extracts each monetary and percentage figure
  from the final answer and verifies that it appears in a tool output from the same conversation,
  within rounding tolerance. A figure with no source is counted as invented.

## Consequences

- The hallucination rate becomes a measured quantity. The eval report gives unsourced figures per
  model and per category, and the CI smoke subset fails on any invented number.
- Business logic is tested without a model. Unit and scenario tests check values such as the Fator R
  or the margin by client against hand-computed figures.
- More tools to maintain. A new question type needs a function, a schema, a test, a registration and
  a documented calculation, not only a prompt change.
- Tool descriptions become prompts. Wording such as "use when" and "do not use when" changes which
  tool the model picks, so description edits are checked against the golden set.
- Questions no tool covers cannot be answered by computation. The model must say so, and the refusal
  cases check that it does not improvise a figure.

## Alternatives considered

- Put the raw tables in the context and let the model compute. This is the baseline the evals compare
  against, kept for measurement only.
- Let the model write and run SQL. This moves arithmetic into generated queries that are harder to
  review and leaves terms such as "allocated cost" without one fixed definition.
