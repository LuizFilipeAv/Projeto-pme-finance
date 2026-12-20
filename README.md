# pme-finance-mcp

An MCP server that gives any MCP client deterministic tools to analyze the finances of a small
Brazilian company. **Tools compute, the model explains.**

![The site: home page, then the Evals screen with the real results](docs/assets/site-tour.gif)

*The static site, from the home page to the Evals screen.*

> The company in this repository (Ipê Studio Digital) is fictitious and all data is synthetic.
> This is an educational project, not tax advice.

## Results

Same questions, same model, two modes: raw data in the context (baseline) and deterministic MCP tools.

| Model | Mode | Accuracy | Invented figures | Judge mean (1-5) | Cost per question |
|---|---|---|---|---|---|
| Local (Ollama qwen3:4b-instruct) | Without tools | 14.44% | 69.44% | 3.11 | $0 (est. $0.000764 if paid) |
| Local (Ollama qwen3:4b-instruct) | With tools | 78.33% | 4.92% | 3.72 | $0 (est. $0.001119 if paid) |
| Gemini 3.5 Flash-Lite (free tier) | Without tools | 31.11% | 59.93% | 4.50 | $0 (est. $0.008742 if paid) |
| Gemini 3.5 Flash-Lite (free tier) | With tools | 95.00% | 5.62% | 4.67 | $0 (est. $0.001070 if paid) |

Setup: 42 synthetic questions x 3 repeats per mode, with deterministic numeric checks. Runs on 18-19 Dec 2026: [Ollama](https://github.com/LuizFilipeAv/Projeto-pme-finance/actions/runs/50358814151), [Gemini](https://github.com/LuizFilipeAv/Projeto-pme-finance/actions/runs/50525439482). Real cost was $0; the "if paid" figures are estimates in USD and were not charged.

Tools raise accuracy by about 64 points on both models and cut invented figures from 60-69% to about 5-6%.

Judge: Gemini Flash-Lite scored all 500 answers from 1 to 5. It measures clarity and does not detect invented numbers, so the deterministic accuracy and invented-figure columns are what prove the tools work. Calibration against 10 human labels: 100% within 1 point, quadratic kappa 0.765 (60% exact matches).

Limits: synthetic data, our own question set, and a judge calibrated on only 10 human labels.

## Why it exists

Language models write fluent answers and get arithmetic wrong. They sum long tables badly, round
inconsistently and sometimes invent a figure that looks plausible. Here the math lives in tested,
deterministic code. The model only chooses which tool to call and explains the result.
See [ADR 0001](docs/adr/0001-tools-compute-model-explains.md).

## Install

> **Not published yet:** PyPI and GHCR releases are pending.
> Until then, run from a clone.

```bash
git clone https://github.com/LuizFilipeAv/Projeto-pme-finance.git
cd Projeto-pme-finance
uv sync
uv run pme-finance-mcp serve --demo
```

To use it from an MCP client, point the client at `uv run` in the clone:

```bash
# Claude Code
claude mcp add pme-finance -- uv run \
  --directory /path/to/Projeto-pme-finance pme-finance-mcp serve --demo
```

```json
{
  "mcpServers": {
    "pme-finance": {
      "command": "uv",
      "args": [
        "run", "--directory", "/path/to/Projeto-pme-finance",
        "pme-finance-mcp", "serve", "--demo"
      ]
    }
  }
}
```

The JSON goes in `claude_desktop_config.json` for Claude Desktop. Other clients
use the same `command` and `args`.

`--demo` generates the synthetic data (fixed seed) on the first run. Any MCP
client works, for example Claude Desktop, Claude Code or Cursor.

### After the first release

```bash
# Claude Code
claude mcp add pme-finance -- uvx pme-finance-mcp serve --demo

# Claude Desktop: in claude_desktop_config.json use
#   "command": "uvx", "args": ["pme-finance-mcp", "serve", "--demo"]

# Docker
docker run -i ghcr.io/luizfilipeav/pme-finance-mcp serve --demo
```

## Tools

The server exposes 9 tools, 3 resources and 2 prompts: income statement (DRE), cash flow, margin by
client, receivables aging, expense breakdown, anomaly detection, Simples Nacional Fator R and
what-if scenarios. Every tool output carries `provenance`, and money is returned in integer cents.
Full catalog and calculation rules: [docs/tools.md](docs/tools.md).

## Architecture

```mermaid
flowchart LR
    client["MCP client<br/>Claude Desktop, Claude Code,<br/>Cursor"]
    subgraph server["pme-finance-mcp (MCP Python SDK)"]
        adapters["server/<br/>9 tools, 3 resources, 2 prompts"]
        analytics["analytics/<br/>pure functions, all the math"]
        db[("DuckDB<br/>synthetic data")]
        adapters --> analytics --> db
    end
    client -- "stdio / HTTP" --> adapters
    adapters -- "structured JSON + provenance" --> client

    subgraph evals["evals/ (free providers only)"]
        harness["Eval harness<br/>Ollama local, Gemini free tier"]
        reports["Reports<br/>evals/reports/"]
        harness --> reports
    end
    harness -- "calls the tools as an MCP client" --> adapters
    reports -- "export-site" --> site["Static site<br/>GitHub Pages"]
```

The model sits in the client. It never does the math: it calls a tool and explains the JSON it gets back.

Decisions:

- [ADR 0001: Tools compute, the model explains](docs/adr/0001-tools-compute-model-explains.md)
- [ADR 0002: Integer cents for money](docs/adr/0002-integer-cents.md)
- [ADR 0003: DuckDB as the analytical engine](docs/adr/0003-duckdb.md)
- [ADR 0004: No agent framework in the eval harness](docs/adr/0004-no-agent-framework.md)

## Run the evals

The evals cost nothing. They use only a local model through [Ollama](https://ollama.com) and the
Gemini free tier. No paid API key is needed for any step, and no test or CI job calls a real model.

```bash
uv sync --all-groups
ollama pull qwen3:4b-instruct
uv run python -m evals.run --provider ollama --subset smoke           # add --resume to continue a run
GEMINI_API_KEY=... uv run python -m evals.run --provider gemini       # optional, free tier
```

- Keys come only from environment variables. With no key, everything runs on Ollama.
- Every model call is cached by hash, so a repeated question is never sent twice.
- The report is written by the harness and shown on the site under `#/evals`.

## Site

A static site shows the demo company dashboard, the eval report and the tool catalog:
[luizfilipeav.github.io/Projeto-pme-finance](https://luizfilipeav.github.io/Projeto-pme-finance/).
Its data comes only from JSON exported by `uv run pme-finance-mcp export-site`
(see [docs/site-data.md](docs/site-data.md)).

## More

- [Live site](https://luizfilipeav.github.io/Projeto-pme-finance/)
- [Combined eval report](evals/reports/2026-12-19-gemini-gemini-3.5-flash-lite-ollama-qwen3-4b-instruct.md)
- [Specification](docs/SPEC.md)
- [Architecture decisions](docs/adr/)
- [Product notes](PRODUCT.md) and [design notes](DESIGN.md)

## Limitations

- The data is synthetic and the company is fictitious.
- The Simples Nacional rules are simplified from public legislation.
- Not tax or accounting advice.

## Development

```bash
uv sync --all-groups
uv run ruff check . && uv run ruff format .
uv run mypy
uv run pytest
```

### Secret scanning (gitleaks)

A pre-commit hook blocks any commit whose staged changes contain a secret, and CI scans the
whole git history on every pull request. Enable the hook once per clone:

```bash
uv run pre-commit install
```

The hook is the official `gitleaks` pre-commit repo, pinned in `.pre-commit-config.yaml`;
pre-commit builds it on first use, so nothing else has to be installed. To run the scanner by
hand, install the `gitleaks` binary:

```bash
winget install gitleaks.gitleaks   # Windows (or: scoop install gitleaks)
brew install gitleaks              # macOS
# Linux: download the release binary from https://github.com/gitleaks/gitleaks/releases
gitleaks git --redact --verbose    # scan the history of this repository
```

If a finding is a real false positive, allow it in `.gitleaks.toml` with a comment saying why.

Repository: <https://github.com/LuizFilipeAv/Projeto-pme-finance>
