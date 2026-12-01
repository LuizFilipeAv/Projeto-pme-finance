# ADR 0004: No Agent Framework in the Eval Harness

## Status

Accepted, 2026-12-01

## Context

The evals in `evals/run.py` connect a language model to the MCP server as a client, let the model
call tools, and measure the outcome: numeric correctness, provenance, tool selection, judge score,
tokens, cost and latency. The loop is short: send the question, run the requested tool calls through
the MCP client, append the results, and repeat until the model stops.

Agent frameworks such as LangGraph and the OpenAI Agents SDK provide this loop along with state
management, handoffs and tracing. The project must show what enters the model's context and what
each run costs, so the abstraction choice is part of the evidence.

## Decision

- The tool-use loop is written directly against a thin provider interface (`evals/llm/`: one `chat`
  call with messages and tool specs). Providers are plain HTTP adapters: Ollama (default, a local 4B
  model, free) and the Gemini free tier; Anthropic and OpenAI are optional and off by default, so the
  project runs at zero cost. Tools are discovered and invoked through the official `mcp` Python SDK
  client.
- Every message appended to the conversation is built explicitly, so the context at each step is the
  one the trace records.
- Token usage is read from each provider response. Real cost is zero; an "estimated cost if paid" is
  computed from a price table kept in the repository.
- Traces are written as JSONL, one record per question. The optional self-hosted Langfuse export
  would be an adapter over these records, not a dependency of the loop.

## Consequences

- The loop is short enough to read in one sitting, and a reviewer can follow a question from prompt
  to answer through its trace.
- The context is fully under the project's control. The baseline without tools and the tool-using run
  differ only in what is placed in the context, and that difference is visible in the code.
- Accounting is exact. Tokens and cost come from API responses, not from framework estimates.
- Retries and streaming are written by the project when needed, a cost accepted for a harness of this
  size.

A framework becomes worth its cost when the project needs one of these:

- several cooperating agents with different tools and roles, where routing and handoffs dominate;
- long-lived or resumable state, such as a run that spans hours and must survive a crash;
- durable execution with checkpoints, retries and a persisted step history;
- human-in-the-loop approval, where a run pauses for a person and resumes later.

None of these exists in the harness today. If one appears, this decision should be reopened.

## Alternatives considered

- LangGraph: checkpoints and explicit state graphs, valuable for the cases above, but it hides the
  message list this project must show.
- OpenAI Agents SDK: handoffs and built-in tracing for multi-agent flows. The project has one agent
  and compares models across providers, which a provider-specific SDK complicates.
