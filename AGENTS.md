# AGENTS.md — pme-finance-mcp

## Principles
- Tools compute, the model explains. No business math outside src/pme_finance_mcp/analytics and tax/.
- Money is integer cents (type Cents). Never float for money.
- analytics/ functions are pure: (connection, validated params) -> Pydantic model. No MCP/LLM imports there.
- Every tool output includes `provenance`.
- Synthetic data only. Never add real company data. Do not copy code from other projects.

## Commands
- Install: uv sync
- Lint/format: uv run ruff check . && uv run ruff format .
- Types: uv run mypy
- Tests: uv run pytest
- Generate demo data: uv run pme-finance-mcp generate --seed 42
- Evals (costs money): uv run evals/run.py --subset smoke

## Conventions
- Python 3.12, mypy --strict, Pydantic v2.
- English for code, docs and commits (Conventional Commits).
- One card = one branch = one small PR.
- Tests check hand-computed values, not just "no exception".
- The full specification lives in docs/SPEC.md (Portuguese). Read the section of your card before starting.
