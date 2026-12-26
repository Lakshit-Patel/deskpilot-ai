FROM ghcr.io/astral-sh/uv:0.10.9 AS uv
FROM python:3.12-slim-bookworm AS shared
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy PATH="/srv/.venv/bin:${PATH}" HOME=/home/desk
WORKDIR /srv
RUN useradd --uid 10001 --create-home desk
COPY pyproject.toml uv.lock ./
# Resolve just the tool server's dependency tree against the application's pins.
RUN --mount=from=uv,source=/uv,target=/bin/uv \
    --mount=type=cache,target=/root/.cache/uv \
    uv export --frozen --no-dev --no-emit-project --no-hashes -o /tmp/constraints.txt \
    && uv venv .venv \
    && uv pip install -c /tmp/constraints.txt fastmcp 'psycopg[binary]' pyjwt \
    && rm /tmp/constraints.txt

FROM shared AS backend
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
RUN --mount=from=uv,source=/uv,target=/bin/uv \
    --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project --no-install-package streamlit
RUN install -d -o desk -g desk /state/chroma /state/whisper
COPY app app
COPY data/policies/*.md data/policies/
COPY data/questions.json data/
USER desk
CMD ["python", "-m", "app.bootstrap"]

FROM shared AS mcp
COPY mcp_server mcp_server
USER desk
CMD ["/srv/.venv/bin/python", "-m", "mcp_server.server"]
