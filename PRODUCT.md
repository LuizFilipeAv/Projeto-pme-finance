# PRODUCT.md — pme-finance-mcp site

## What it is
A small static site that presents **pme-finance-mcp**, an open-source MCP server where deterministic
code computes the finances of a small Brazilian company and an LLM only picks tools and explains.
It is the visual front door of an AI Engineer portfolio project.

## Who visits
1. **Hiring managers and engineers** (international, English) skimming a portfolio link for 2–3
   minutes. They need to grasp the thesis, see proof (eval numbers) and judge engineering taste.
2. **Developers** who might install the server. They need the tool catalog and a one-line install.

## What success looks like
Within 30 seconds a visitor can say: "LLMs get numbers wrong; this project moves the math into tested
tools, measures the difference with evals, and here is the result." Within 3 minutes they have seen
the demo company's finances, the eval report and the tools.

## Surfaces and modes
| Route | Surface | Mode |
|---|---|---|
| `#/` | Overview: thesis, how it works, headline eval result, install | Persuade (restrained) |
| `#/dashboard` | Finance dashboard of the fictitious company Ipê Studio Digital | Operate |
| `#/evals` | Eval report: baseline vs tools, local vs Gemini, categories, invented figures, traces | Read / Operate |
| `#/tools` | Catalog of the 9 tools, 3 resources, 2 prompts, with example output and provenance | Read |

## Truth rules
- Every number on the site comes from JSON produced by `pme-finance-mcp export-site` (analytics and
  the latest eval report). The site never computes or invents business figures.
- No eval report yet → an honest empty state explaining how to run the free evals. Never placeholder
  numbers.
- The company is fictitious and the data synthetic: say so once, plainly, on every data surface.
- Educational, not tax advice.

## Voice
Precise, calm, a little dry. Short sentences. Name things by what they do. No hype words
("revolutionary", "seamless", "AI-powered"). Portuguese finance terms appear with an English gloss on
first use (DRE — income statement; Fator R).
