# AGENTS.md — pme-finance-mcp

## Principles
- Tools compute, the model explains. No business math outside src/pme_finance_mcp/analytics and tax/.
- Money is integer cents (type Cents). Never float for money.
- analytics/ functions are pure: (connection, validated params) -> Pydantic model. No MCP/LLM imports there.
- Every tool output includes `provenance`.
- Synthetic data only. Never add real company data. Do not copy code from other projects.
- Portfolio project: simple, but well made.

## Zero-cost rules
- No required step may need a paid API key. Server, data, analytics, tests and the web site use no LLM; the mandatory PR CI (`ci.yml`) never uses an LLM.
- Evals go through `evals/llm/` providers: `ollama` (default, local), `gemini` (free tier, Flash-Lite),
  only free providers: ollama and gemini (free tier). No test, script or CI job may depend on a paid provider.
- Keys only from environment variables (`GEMINI_API_KEY`). With no key at all, everything runs on Ollama.
- Dev machine: 8 GB RAM, no GPU, Windows. Local models up to ~4B parameters, 4-bit, one loaded at a time;
  Ollama runs natively on Windows (not Docker). Generous timeouts. Every model call is cached by hash
  (question + provider + model + tools version) and never repeated.
- Local model: `qwen3:4b-instruct`. The plain `qwen3:4b` is thinking-only: Ollama ignores `think: false` and
  the reasoning leaks into the answer, so one call runs past 15 minutes on a 2-core CPU. `providers.yaml` sets
  `think` (sent in both modes) and `num_predict` (output cap); a call that exceeds `timeout_s` becomes an error trace.
- Tests use fake providers. Never call a real model from a test.

## LLMs and keys in CI
- The mandatory PR CI (`ci.yml`) never uses an LLM.
- The evals smoke on PRs is optional: it runs only with the `run-evals` label, only with the local Ollama
  on the runner, with no secret. It also runs on push to dev and by `workflow_dispatch`. Pushes to dev
  queue behind a running smoke; a newer run of the same PR cancels the older one.
- No workflow that runs on PRs may use `GEMINI_API_KEY` or any other LLM key. The Gemini judge will have
  its own workflow, `workflow_dispatch` only.
- `evals.yml` never uses `pull_request_target`. Any workflow that uses `GEMINI_API_KEY`: `workflow_dispatch`
  only, never `pull_request_target`, never prints the key or anything derived from it.
- Workflows are audited by `zizmor` (pinned, job `zizmor` in `ci.yml`): actions pinned by full commit SHA
  with a `# vX.Y.Z` comment, minimal `permissions:`, `persist-credentials: false` on checkout, no PR data
  inside `run:` (pass it through `env:`).
- `evals-gemini.yml` is the only workflow that uses `GEMINI_API_KEY`: `workflow_dispatch` only, the key is
  in step-level `env:` of the steps that call Gemini. `task=run` runs the golden set with Gemini and
  resumes across days through the answer cache (exit 3 = daily limit = partial, dispatch again the next
  day). `task=judge` scores the traces of `source_run_ids` (one run id, or two separated by a comma, for one
  combined report) with `evals.report --judge`; judge scores are
  cached too, so a judge stopped by the limit resumes on the next dispatch.

## Commands
- Install: uv sync --all-groups
- Lint/format: uv run ruff check . && uv run ruff format .
- Types: uv run mypy
- Tests: uv run pytest
- Generate demo data: uv run pme-finance-mcp generate --seed 42
- Tool catalog: uv run pme-finance-mcp catalog
- Site data: uv run pme-finance-mcp export-site
- Evals (free): `uv run python -m evals.run --provider ollama --subset smoke --mode both [--resume] [--no-report]`, then
  `uv run python -m evals.report --traces evals/traces/<run>.jsonl --judge` (the Gemini judge runs
  here, locally, with `GEMINI_API_KEY`; it is not part of `evals.run` or of CI).
  Quality gate: `uv run python -m evals.run --check-report evals/reports/<report>.json` (exit 4 if
  below `evals/thresholds.yaml`). CI: `.github/workflows/evals.yml` (`evals-smoke` with the
  `run-evals` PR label or on push to dev; `evals-full` by manual dispatch).
  Gemini run and judge in CI, manual only: `gh workflow run evals-gemini.yml -f task=run -f subset=full
  -f repeat=3 -f mode=both`, then `gh workflow run evals-gemini.yml -f task=judge -f source_run_ids=<run id>[,<run id>]`.
- Web: cd web && npm ci && npm run dev | npm run build | npm run lint | npm run typecheck

## Conventions
- Python 3.12, mypy --strict, Pydantic v2.
- English for code, docs and commits (Conventional Commits). The site's copy may be Portuguese (pt-BR).
- One card = one branch = one small PR. Inside a card, make small commits: one logical step per commit,
  each one passing its checks (e.g. scaffold, then a component, then its tests).
- Tests check hand-computed values, not just "no exception".
- Write files with editor tools: UTF-8, LF, no BOM.
- The full specification lives in docs/SPEC.md (Portuguese). Read the section of your card before starting.

## Frontend (web/)
- Vite + React + TypeScript (strict), static site for GitHub Pages, hash routing.
- Read PRODUCT.md and DESIGN.md before any UI work; they are the design contract (impeccable skill).
- Data comes only from JSON in web/public/data/ produced by `pme-finance-mcp export-site`. The site never
  computes business numbers and never shows invented figures: missing data gets an honest empty state.
- Accessible (WCAG AA contrast, keyboard focus, semantic HTML), responsive down to 360 px.

## Release
- Bump `version` in `pyproject.toml`, merge to main, then push the tag `vX.Y.Z` (same number). The
  `Release` workflow first runs the checks and fails if the tag differs from the package version;
  only then it builds and checks the wheel and publishes to PyPI (trusted publishing) and GHCR.
- The `docker` job of CI builds the image on every PR without pushing. Never publish by hand.

## Dependency audits
- Blocking on PRs and pushes (`ci.yml`), only what can be fixed now: `audit-python` (pip-audit on the
  runtime export of `uv.lock`, `uv export --frozen --no-dev`, no re-resolve) and `audit-npm`
  (`npm audit --omit=dev --audit-level=high` in `web/`).
- Full audit (`audit.yml`, weekly cron and `workflow_dispatch`): all uv groups plus `npm audit` with dev
  dependencies and any severity. It fails visibly; a CVE found only there (dev tool, unrelated to the
  current card) gets its own small PR, never a fix bundled into another card.
- Accepted exceptions: only through `--ignore-vuln ID` in the audit step, with a comment holding the
  reason and a review date. Today the list is empty. No silent ignores.
- Ruff `S` (bandit) rules are on. A `# noqa: S###` needs a short reason on the same line; tests ignore
  `S101` only.
- Dependabot (`.github/dependabot.yml`) opens weekly PRs (max 5 per ecosystem, minor and patch grouped)
  for uv, npm and GitHub Actions, always against `dev`. A bumped action must stay pinned by full SHA.
- `dev` is the default branch until the project ends (then it goes back to `main`), so `schedule` and
  Dependabot are active. The full audit also runs on pushes to `dev` that touch dependency files.

## Protected `dev`
- `dev` accepts changes only through a PR (no direct push, no force-push, no deletion), also for admins.
- Required checks: `checks`, `docker`, `gitleaks`, `zizmor`, `audit-python`, `audit-npm`. No review approval
  is required. QA merges with `gh pr merge --merge`. `main` blocks force-push and deletion.
