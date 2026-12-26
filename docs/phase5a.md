# DeskPilot AI web workspace

## Local demo

Use Git Bash at the repository root. Follow Phase 4 for server secrets,
database fixtures and Gemini access. Keep the existing root .env private.
For the local demo set DESKPILOT_ENV=development, ENABLE_DEMO_AUTH=1 and
an independent DEMO_PASSWORD of at least 16 characters on the server.
Anyone with that password can select any synthetic account. Bind both
processes to loopback. Never put credentials in VITE_ variables.

```bash
docker compose up -d --wait
uv run --locked python -m app.rag.cli ingest
uv run --locked python -m app.rag.cli evaluate
uv run --locked python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

In a second terminal with Node 24 and npm:

```bash
cd frontend
npm ci
npm run build
npm run lint
node --test tests/api.test.mjs
npm run dev -- --host 127.0.0.1
```

Open the Vite URL. For backend regression checks from the repository root:

```bash
uv run --locked python -m pytest -q
LIVE_RAG=1 LIVE_PHASE4=1 uv run --locked python -m pytest -q
```

Live checks use Gemini quota. Phase 2 tests insert synthetic tickets.

## Design and security

Vite strips /api from same-origin development requests to FastAPI on
127.0.0.1:8000. A future production proxy must do the same. Static dist
alone cannot serve the API. Health polls every 30 seconds and indicates API
liveness only. The client validates JSON shapes before rendering plain text.
Tailwind supplies layout utilities alongside component styles and Lucide icons.

React owns the bearer token and workspace in memory. Sign out before switching
employees. Unmounting aborts active work and discards history, drafts and
pending references. The demo timer matches the ten-minute token lifetime.
An authenticated 401 also ends the session. Sign-out cannot revoke an issued
JWT or undo work already received by FastAPI. Browser extensions, devtools,
clipboard history and compromised page scripts can expose private data.

History groups turns locally. Each request sends only its current message.
One chat request runs at a time. A new preview replaces the previous one.
Sending another message in the preview chat or pressing Cancel dismisses it
locally. The backend enforces ownership, expiry and single use. A timed-out
write can succeed even if the browser receives no reply. Check tickets before
trying again. No automatic write retries. Keep one API worker for previews.

## Manual checks

- Try an incorrect password then E101 with the demo password. Verify both themes,
  keyboard focus, mobile drawer, sign-out, reload and empty storage.
- Try all four suggestions. Check policy sources against the API, copy a reply,
  try Ticket #1, ask for E102's assets and try an unsupported policy.
- Use Shift+Enter, Enter and rapid clicks. Scroll up during a request. Switch
  chats and confirm the result stays with its originating question.
- Send Open ticket: Printer offline. Cancel and check that no confirmation
  request went out. Preview again and click Confirm once to create a real
  synthetic ticket. Verify exactly one CONFIRM request. Repeat with a preview
  older than two minutes to verify refusal.
- Sign out during a slow request and sign in as E102. Check for stale replies
  and previews. Test 401, 422, 503, invalid JSON and offline mode with a local
  test proxy. Verify the health badge updates on the next poll.
- See [Phase 5B](phase5b.md) for dictation, playback and external speech privacy.
