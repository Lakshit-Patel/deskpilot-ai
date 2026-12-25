# Phase 4 local API

Use Git Bash at the repository root with the locked virtual environment.
Keep the Phase 2 database and MCP configuration and Phase 3 calibrated index.
Configure JWT_SECRET and MCP_SHARED_SECRET as separate independent random
keys of at least 32 bytes. Keep signing keys on the server. Use the existing
Gemini model and embeddings. For a loopback synthetic demo only, set
DESKPILOT_ENV=development, ENABLE_DEMO_AUTH=1 and an independent random
DEMO_PASSWORD of at least 16 characters privately in .env. Never expose the
demo endpoint publicly. Anyone with the demo password can select any fixture.

```bash
docker compose up -d --wait
uv run --locked python -m app.rag.cli ingest
uv run --locked python -m app.rag.cli evaluate
uv run --locked python -m pytest -q tests/test_phase4.py
uv run --locked python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

In another Git Bash terminal:

```bash
uv run --locked python -m scripts.chat_smoke
LIVE_PHASE4=1 uv run --locked python -m pytest -q tests/test_phase4.py
LIVE_RAG=1 LIVE_PHASE4=1 uv run --locked python -m pytest -q
```

The smoke script previews a ticket. The existing Phase 2 suite creates a ticket.
Live runs use Gemini quota. Health reports process liveness only.

## Trust boundaries

POST /demo/token accepts employee_code E101 through E105 and demo_password.
POST /chat requires Authorization Bearer with HS256, issuer deskpilot, audience
deskpilot-api, sub equal to a mapped employee code, iat and exp within a
15-minute lifetime. Demo lifetime is ten minutes. Outside development use a
trusted issuer matching this contract. E101 through E105 map to database
employees 1 through 5 respectively. Only verified context selects the numeric
subject for a 90-second deskpilot-mcp token. The protocol client passes it in
HTTP headers. MCP validates it and restricts SQL by employee. Use TLS outside
loopback and keep the MCP URL under operator control.

Send JSON {"message":"My leave balance"} to /chat. Responses include answer,
route, status, citations and optional confirmation. Invalid input returns 422,
authentication failures 401, dependency errors 503 and conversational refusals
200. Render text and citations as plain text. Future voice transcripts must use
the same authenticated /chat endpoint.

The compiled graph validates normalized text and checks abuse patterns before
routing. Direct commands and ticket numbers use deterministic routing. Gemini
classifies ambiguous requests into an enum with no argument fields. Only
filtered Chroma excerpts enter the answer generator. Exact quote and citation
checks precede redaction. MCP results never enter Gemini. No graph checkpointer
is configured. Keep request body logging, debug logs and external tracing off.

To create a ticket send {"message":"Open ticket: Printer offline"}. Display
the sanitized preview and require a separate deliberate confirmation action.
Send {"message":"CONFIRM","confirmation":"<returned value>"} only after approval.
The server consumes the employee-bound random reference once within 120 seconds.
One pending preview per employee is stored in process memory. Run one worker.
Replacement, restart or expiry invalidates a preview. A lost response after a
write requires checking ticket status before retry. There is no distributed
idempotency. The deployment trusts clients to capture human approval and
restricts direct MCP access to trusted callers. Phase 2 MCP tokens still grant
direct tool access to their holder.

Pattern detection and redaction can miss novel encodings, names or secrets and
can reject benign text. Keep policies synthetic and free of private data.
Review external Gemini data handling before production. Models can misclassify
requests or select misleading quotes. No model or document can supply a tool
name, identity, confirmation reference or write payload. Add production identity
management, perimeter request size and rate limits, and monitoring before
exposing the service beyond local development.
