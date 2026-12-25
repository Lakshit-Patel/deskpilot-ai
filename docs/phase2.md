# Phase 2 local development

Install Docker Compose v2, uv and Python 3.12. From the repository root,
add DESK_ADMIN_PASSWORD, DESK_APP_PASSWORD and MCP_SHARED_SECRET to your
ignored .env using three independent random values (e.g. 32 random bytes each
encoded as hex). The legacy DATABASE_URL and POSTGRES_* settings are unused.
Use 127.0.0.1 for MCP_SERVER_URL. Keep secrets outside prompts and tool arguments.

```
uv sync --locked
docker compose up --build -d --wait
uv run --locked python -m scripts.smoke
uv run --locked python -m pytest -q
docker compose down
```

Postgres initializes only on first volume creation. Use a fresh Compose project
for clean fixtures. Tests insert tickets. The host database port is 5433.
Discovery is public. Each tool verifies a bearer JWT from HTTP Authorization.
The smoke issuer impersonates synthetic IDs 1–5 for development. A trusted
backend must bind sub to the logged-in employee and supply DeskPilotClient(token)
with a deskpilot-issued HS256 token for deskpilot-mcp lasting at most five minutes.
Use TLS beyond local development. The service role can read across employees,
so MCP enforces ownership. A repeated creation produces another ticket.
