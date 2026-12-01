# syntax=docker/dockerfile:1
FROM ghcr.io/astral-sh/uv:0.13-python3.12-bookworm-slim AS build
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev

FROM python:3.12-slim-bookworm
RUN useradd --create-home --uid 1000 app
COPY --from=build --chown=app:app /app /app
USER app
ENV PATH="/app/.venv/bin:$PATH" XDG_CACHE_HOME=/home/app/.cache
# Pre-generate the demo dataset so `serve --demo` starts instantly.
RUN pme-finance-mcp generate --out /home/app/.cache/pme-finance-mcp/demo-seed42
ENTRYPOINT ["pme-finance-mcp"]
CMD ["serve", "--demo"]
