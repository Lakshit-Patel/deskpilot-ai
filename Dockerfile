FROM ghcr.io/astral-sh/uv:latest AS uv
FROM python:3.12-slim
COPY --from=uv /uv /bin/uv
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY mcp_server mcp_server
USER 10001
CMD ["/srv/.venv/bin/python", "-m", "mcp_server.server"]
