# Phase 6 · Local Docker Compose deployment

This is a loopback synthetic demonstration. Keep the existing project directory,
Compose project name and Docker context so Compose reuses the original pgdata.
Use current Docker Desktop with Linux containers, BuildKit and Compose v2
with service_healthy, --wait and --wait-timeout support. Commands below are
for Git Bash from the repository root. A host Python installation is optional
for serving the stack. Local verification scripts use Python 3.12 and uv
available as a Python module.

## Configuration

Keep your existing ignored .env. Only on a clean checkout:

```bash
test -f .env || cp -n .env.example .env
```

Edit .env privately. Never paste secrets into command arguments, screenshots,
issues or client variables. Keep your existing valid Gemini model names.
Use GOOGLE_API_KEY with access to GEMINI_MODEL and GEMINI_EMBEDDING_MODEL.
Keep the two existing DESK_ADMIN_PASSWORD and DESK_APP_PASSWORD values for
an initialized database. For a new database generate independent high-entropy
values for both. Set independent JWT_SECRET and MCP_SHARED_SECRET values
(at least 32 characters each, preferably 32 random bytes encoded as hex).
DATABASE_URL and the legacy POSTGRES_* variables are not used by the API.

Demo issuance is off by default. For local synthetic browser login and the
loopback smoke script explicitly set DESKPILOT_ENV=development,
ENABLE_DEMO_AUTH=1 and an unrelated DEMO_PASSWORD of at least 16 characters.
This password allows choosing any of E101–E105. Disable it after reviewing.
With demo auth disabled there is no built-in production identity provider.
Use the Phase 4 issuer contract for trusted API clients.

Compose reads .env for interpolation. Each service receives a specific list
of settings. Avoid printing expanded Compose configuration or inspecting
container environment variables in shared terminals. Operators with Docker
access can read runtime configuration. Keep all credentials out of VITE_
variables, images, build arguments and Git.

## Start, check and stop

```bash
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
curl -fsS http://127.0.0.1:8080/api/health
curl -fsS http://127.0.0.1:8080/api/ready
docker compose exec -T frontend nginx -t
```

Open http://127.0.0.1:8080 in a modern browser. Use localhost or loopback
for microphone access. The optional FRONTEND_PORT and BACKEND_PORT change
host ports only. Adjust curl examples if you change FRONTEND_PORT.
On a slow first build or calibration allow extra time:

```bash
docker compose up -d --build --wait --wait-timeout 900
docker compose logs --tail 60 backend mcp
```

For a temporary stop and resume:

```bash
docker compose stop
docker compose up -d --wait
```

To remove just the service containers and networks:

```bash
docker compose down
```

Keep all volumes. Never use the volume-removal flag or volume pruning for
troubleshooting. Back up the database before changing PostgreSQL versions or
credentials. An example logical backup outside the checkout:

```bash
docker compose exec -T db pg_dump -U desk_admin -d deskpilot -Fc > "$HOME/deskpilot-$(date +%Y%m%d-%H%M%S).dump"
```

Secure backups like database contents. Do not put them in Git.

## Runtime layout

| Service | Internal address | Default host binding | Readiness |
| --- | --- | --- | --- |
| db | db:5432 | 127.0.0.1:5433 | PostgreSQL TCP accepting connections |
| mcp | http://mcp:8001/mcp | 127.0.0.1:8001 | FastMCP discovery and a schema probe using desk_reader |
| backend | http://backend:8000 | 127.0.0.1:8000 | Successful policy bootstrap, local index and MCP database probe |
| frontend | http://frontend:8080 | 127.0.0.1:8080 | React root and proxied API readiness |

PostgreSQL, MCP and FastAPI share a private bridge. Nginx and FastAPI share a
second bridge. The browser uses relative /api/ requests. Nginx removes this
prefix, forwards the Authorization header, preserves multipart boundaries and
streams MP3 responses. It allows 11 MiB including multipart overhead. The API
retains the stricter 10 MiB file limit and 60-second decode cap. The upstream
read timeout is 90 seconds and automatic upstream retries are disabled, including
ticket confirmation. SPA routes fall back to index.html. No wildcard CORS is
required. A read timeout or lost connection can leave a write outcome uncertain.

MCP connects to db:5432/deskpilot as desk_reader with the existing restricted
grants and bound employee IDs. FastAPI uses MCP_SERVER_URL=http://mcp:8001/mcp.
It has no direct SQL client credential. Only PostgreSQL receives the admin
password. MCP receives its app password and shared signing key. Only the API
receives Gemini access and API signing material. The static web server receives
no application secrets. Ports for direct API, MCP and SQL remain on loopback for
local development and existing tests. Keep untrusted callers away from MCP.

The Python builds share a slim Python 3.12 stage and a constraints-pinned MCP
environment. Only the API installs the large retrieval and speech stack from
uv.lock. Frontend dependencies use npm ci with package-lock.json and a multi-stage
Vite build. Only static dist assets and the reverse proxy configuration reach
the unprivileged Nginx image. Python runs as UID 10001. BuildKit caches accelerate
subsequent builds. Base tags and OS package mirrors can move. Bit-identical
image digests are not guaranteed.

One API process owns ticket previews and playback references. Do not add workers
or replicas. A restart drops pending previews, playback references and browser
requests. Existing signed API tokens can remain valid until expiration. The
backend and frontend have separate liveness and readiness signals. /health
only checks FastAPI. /ready in the Compose entry point verifies the open Chroma
collection, its fingerprint, calibration and MCP-to-database path. MCP's own
container check also lists tools. Health probes never generate text, embed
questions, download models, transcribe recordings, play speech or write tickets.
They do not guarantee external service availability. Compose waits for healthy
dependencies at startup. A subsequent unhealthy status does not restart a service.

## First start, storage and restarts

- **pgdata** retains PostgreSQL 16 fixtures and tickets. The original init SQL
  runs only for empty database storage. Do not rerun it against existing data.
  Changing .env does not change a password already stored by PostgreSQL.
- **chroma** mounts at /state/chroma. The backend image contains the approved
  Markdown policies and evaluation fixture. Before binding the API port the
  entry point rejects an empty corpus, syncs changed sections, deletes stale
  sections, verifies stored documents and metadata and checks the calibration.
  The embedding model determines the collection name. The content fingerprint,
  model, RAG_TOP_K, questions and saved threshold determine calibration reuse.
  New or changed sections use Gemini document embeddings. A changed or missing
  calibration runs the existing retrieval evaluation with Gemini query embeddings.
  First startup incurs API usage. Threshold and input stamp are replaced via
  temporary files. A retry can reuse completed document upserts. Unchanged
  restarts should show zero upserts and cached calibration. Local Chroma and the
  host CHROMA_PATH are separate. Protect both the corpus and index from writes.
- **whisper** mounts at /state/whisper as HF_HOME. The Windows cache is separate.
  First dictation downloads the selected WHISPER_MODEL from Hugging Face if
  absent and permitted. The model loads lazily in CPU INT8 mode. To download
  base or another named model ahead of a demo without starting inference:

```bash
docker compose exec -T backend python -c 'import os; from faster_whisper.utils import download_model; download_model(os.environ["WHISPER_MODEL"])'
```

This explicit command needs internet. After filling the cache, set
WHISPER_ALLOW_DOWNLOAD=0 privately and recreate the backend to require cached
files. The initial download can exceed the transcription deadline. Wait for the
worker to finish before trying again. TTS requires internet and sends the
selected sanitized answer to Microsoft Edge TTS. Use synthetic examples only.
Playback references are employee-scoped, capped at 128 for ten minutes. Review
transcripts before sending. Only the ticket Confirm button supplies a nonce.

## Verification from Git Bash

Use development demo opt-in for the loopback checks. The script reads the
existing password privately, signs in as two synthetic employees through
Nginx and prints check names and a synthetic ticket number only. It checks
the SPA, health, missing JWT, isolation, authenticated MCP balances/assets,
ticket ownership and injection refusal. --policy uses Gemini and checks a
real HR citation. --voice sends a synthetic laptop answer through Edge and
posts the MP3 to Whisper using multipart. --create-ticket deliberately
writes one synthetic ticket after checking preview and employee ownership
and checks replay rejection. Omit flags to avoid paid, audio or write checks.

```bash
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
docker compose exec -T frontend nginx -t
python -m uv run --locked python -m scripts.verify_compose
python -m uv run --locked python -m scripts.verify_compose --policy --voice --create-ticket
```

Note the new ticket number. Replace 123 in this example with that number.
Keep the same repository path and Compose project across both runs.

```bash
ticket=123
docker compose down
docker compose up -d --wait
docker compose logs --tail 35 backend
python -m uv run --locked python -m scripts.verify_compose --ticket "$ticket" --policy --voice
```

Expect the ticket to remain visible only to its owner and the policy startup
log to indicate cache reuse. For an offline Whisper cache check, run the
following in Git Bash after a successful voice run. It opens a separate
short-lived Python process inside the existing container.

```bash
docker compose exec -T backend python -c 'import os; os.environ["WHISPER_ALLOW_DOWNLOAD"]="0"; from app.voice.audio import model; model(); print("Cached model loaded")'
python -m uv run --locked python -m pytest -q tests/test_phase6.py
python -m uv run --locked python -m pytest -q
LIVE_RAG=1 LIVE_PHASE4=1 LIVE_VOICE=1 python -m uv run --locked python -m pytest -q
npm --prefix frontend run build
npm --prefix frontend run lint
node --test frontend/tests/*.test.mjs
```

The existing database tests write synthetic tickets. Live tests use provider
quota and host caches. Use the earlier Phase 3 and 5B setup for the host
index and model. For a browser check, sign in, open a cited policy, review
Sources, dictate and edit a draft, play an eligible reply, and verify that
Cancel makes no ticket write. Reopening a ticket after a lost confirmation
may duplicate a successful write. Check the ticket first.

## Development and troubleshooting

Use docker compose up -d --build --wait db mcp for the original Python, pytest
and Vite workflow. Configure the same root .env. Run FastAPI on host port 8000
and Vite on 5173 per Phase 5A. Stop the Compose API first or choose another
BACKEND_PORT. Host MCP_SERVER_URL remains the loopback address. Rebuild after
policy or fixture edits. Do not open the Compose Chroma volume with a second
writer. Run the Phase 3 CLI against a separate host folder.

- Start with docker compose ps -a and docker compose logs --tail 60 backend mcp.
  Use config --quiet because expanded configuration can expose secrets.
- For signing failures check independent random JWT_SECRET and MCP_SHARED_SECRET
  values of at least 32 characters. For a missing demo endpoint check both
  opt-in flags and the separate password. Recreate affected services after edits.
- If postgres is ready but the tool probe fails, compare original app-role
  credentials, grants and the mounted schema. An existing database needs an
  intentional role migration for credential rotation. Retain its volume.
- For policy startup errors check the last logged step, model access, Google
  quota, questions, calibration examples, disk space and volume ownership.
  A failed threshold or unavailable first-time embeddings keeps readiness off.
  Fix the cause and repeat the startup command. A warm index does not validate
  remote Gemini availability. A later provider outage can leave readiness green
  while affected requests return a safe error.
- For 502/503 check upstream health, DNS, proxy settings and external access.
  For 413 keep recordings below the API limit. For absent audio check the
  model cache, bandwidth and Edge availability. Use localhost for microphone
  permissions. Check occupied loopback ports before starting.
- On an 8 GB machine start with roughly 4–5 GB assigned to Docker Desktop,
  two CPUs, several GB of free disk space and the base model. These are sizing
  estimates, not measured peaks. Avoid running duplicate host models or live
  suites during a demo. One API worker, two CPU threads and the existing
  voice concurrency limits reduce pressure.

This is a local demonstration with synthetic records. Anyone with the demo
password can choose any fixture. Keep all ports on loopback. Before public
use require real identity management, TLS, rate limits, network isolation,
secret management and tested backups. This phase does not deploy publicly.
