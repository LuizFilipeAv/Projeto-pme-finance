# ADR 0002: Integer Cents for Money

## Context

Financial calculations in `pme-finance-mcp` must be deterministic, auditable, and
free from binary floating-point rounding artifacts. The project handles currency
values from synthetic SME data and exposes them through MCP tools.

## Decision

- All monetary values are represented as integer cents via `Cents = NewType("Cents", int)`.
- `float` is rejected at money boundaries; callers must use `Decimal`, `int`, or `str`.
- `Decimal` is used only at conversion, percentage, and display boundaries.
- Rounding at cent/percentage boundaries uses banker's rounding (`ROUND_HALF_EVEN`).
- BRL formatting is implemented with integer math (`divmod`), without locale modules.

## Consequences

- Arithmetic on money stays exact and easy to test with hand-computed cent values.
- Conversions are explicit and type-checked, reducing accidental float propagation.
- Display formatting is deterministic across environments.
- Callers must convert external decimal representations through `to_cents` before
  storage or computation.
