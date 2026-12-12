# pme-finance-mcp

An MCP server that gives any MCP client deterministic tools to analyze the finances of a small
Brazilian company. **Tools compute, the model explains.**

<!-- TODO(T5.x): add a GIF or short video of an MCP client answering with these tools. Do not link a file that does not exist yet. -->
*Demo GIF/video: coming soon.*

> The company in this repository (Ipê Studio Digital) is fictitious and all data is synthetic.
> This is an educational project, not tax advice.

## Results

Results pending the first eval run.

Same questions, same model, two modes: raw data in the context (baseline) and deterministic MCP tools.

| Model | Mode | Accuracy | Invented figures | Cost per question |
|---|---|---|---|---|
| Local (Ollama) | Without tools | | | |
| Local (Ollama) | With tools | | | |
| Gemini Flash-Lite (free tier) | Without tools | | | |
| Gemini Flash-Lite (free tier) | With tools | | | |

Empty cells mean no run has been recorded yet. Nothing here is estimated.

## Why it exists

Language models write fluent answers and get arithmetic wrong. They sum long tables badly, round
inconsistently and sometimes invent a figure that looks plausible. Here the math lives in tested,
deterministic code. The model only chooses which tool to call and explains the result.
See [ADR 0001](docs/adr/0001-tools-compute-model-explains.md).

