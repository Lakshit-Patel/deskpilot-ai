# Phase 5C · Security and reliability review

Scope: local synthetic HR/IT demo, one API process. Reviewed the request
handlers, employee context, graph routes, retrieval and citations, MCP client
and server, database bootstrap grants, voice resources, browser session and
Vite output. Severity describes impact under the conditions listed. Findings
come from source review. They do not establish a successful external attack.

## Findings

| Severity | Finding | Change and verification |
| --- | --- | --- |
| High if misconfigured | A shared demo password could also be configured as a signing key. Anyone who knew it could then sign tokens. | Refuse demo issuance on exact reuse. Require independent random keys. Header ambiguity now gets 401. See test_phase5c.py. Rotate reused keys before use. |
| Medium | Double URL encoding could carry email addresses past redaction. Quoted credentials could leak words after the first space. Short Base64 instructions and residual percent escapes could evade screening. | Normalize and check decoded values, redact quoted values and additional identifier formats, screen decoded payloads before classification. Test with synthetic data. |
| Medium | The index calibration compared stored metadata hashes but did not rehash the retrieved body. A changed document with old metadata could reach the generator. Citation metadata had a separate path to the UI. | Recompute document hashes and check header, metadata shape, source path, sensitive text and injection patterns before grounding. Limit quote count and total output. Keep exact substring and citation ID checks. |
| Medium availability | An upload could have a huge multipart header or omit the final boundary. A slow native transcription had no response deadline. | Limit part headers to 8 KiB, require parser completion, yield during large uploads and return 504 after 45 seconds of processing. Keep the worker slot until the real job completes, including after cancellation. |
| Medium privacy | Pending mic permission, interrupted recording and late media events can outlive their originating view. Each reply also scheduled its own expiry callback even after cache eviction. | Scope cleanup to the active abort signal, stop late tracks, watch permission and recorder shutdown, release URLs and audio on replacement and unmount. Keep one speech cache sweep. Ask permission before first external playback in a workspace. |
| Low / defense in depth | MCP accepted noncanonical numeric strings and multi-audience tokens with a valid signature. | Require a canonical positive decimal subject, one exact audience, bounded header and trimmed key length. The API still signs the identity from verified employee context. |
| Low / reliability | Rapid repeats after a fast response could submit the same message again. | Retain the in-flight request lock and suppress identical text in the same chat within 700 milliseconds. Ticket confirmation remains a separate single-use action. |

## Controls retained and residual risk

- Demo access is explicitly enabled in development and uses a shared password
  for all five fixtures. It does not establish real employee identity. Do not
  expose it publicly. Keep signing secrets on the server and use separate
  random values for the demo password, database and each signing key.
- API and MCP use signed tokens with issuer, audience, time and subject checks.
  The agent accepts allowlisted intents. Employee identity comes from verified
  context. Fixed SQL statements bind employee IDs on balances, assets, ticket
  lookups and inserts. The reader role has column-restricted ticket privileges.
  No cross-employee SQL path was identified in this review. Database grants
  alone allow broader reads than the tools. Protect the DB and MCP credentials
  and keep the MCP endpoint private. A holder of a valid MCP token can call its
  tools directly. Never put it in browser state.
- The confirmation lock checks owner, expiry and nonce and deletes the saved
  preview before a write. Two concurrent consumes of one nonce have one winner.
  This protection is process-local. An uncertain network outcome or two
  separately confirmed previews can still cause duplicate tickets. Check ticket
  status before retrying. Dictation only edits text. The preview button alone
  supplies the confirmation reference in the UI.
- Listening sends a sanitized final answer to external Microsoft Edge TTS.
  References remain employee-scoped, reusable for up to ten minutes and
  limited to 128 per process with oldest-first eviction. Every lookup checks
  owner and expiry. Signing out removes local audio, while server expiry is
  independent of sign-out. Playback already buffered can outlive a reference.
- Audio stays in memory under the existing 10 MiB and 60-second limits.
  The multipart parser's spool threshold exceeds the total permitted body.
  Installed Starlette closes incomplete uploads on parse failure, and completed
  forms close in finally. Decode uses memory buffers. Missing dependencies
  return generic errors. Upload timeout and recognition timeout are separate.
  A permanently stalled native thread still occupies the one slot until a
  process restart. Apply perimeter limits and process supervision before public
  exposure. No new deployment work is included here.
- Hash comparison catches text drift. A writer controlling the index and
  calibration can replace both. Keep the corpus, ingestion and index trusted.
  Matching quotes may still omit context. Injection patterns and redaction
  miss novel encodings, multilingual variants, names and other sensitive data.
  Filters can also reject benign text. Review drafts before sending. Keep
  synthetic data only. No claims of complete prompt-injection or PII protection.
- No application bearer token persistence, raw HTML rendering or hardcoded
  signing key was identified in the reviewed client. A limited pattern scan of
  source and built assets found no matches for the tested key formats. This
  cannot detect all secrets. Do not enable payload logging, external tracing or
  secret-bearing Vite variables. Treat copies, developer tools and browser
  extensions as outside the memory-only session boundary.

## Regression coverage and verification

tests/test_phase5c.py covers conflicting headers, demo key reuse, MCP claim
ambiguity, encoded input, redaction, indexed evidence, competing confirmations,
speech TTL and eviction, worker backpressure, oversize headers and incomplete
multipart uploads. Existing tests cover cross-account tickets and speech,
expired references, malformed audio, dependency errors and confirmation replay.
frontend/tests/phase5c.test.mjs checks delayed permission, track release,
player replacement and object URL cleanup, playback expiry and double clicks.

Run from the repository root in Git Bash with the existing local demo environment
and cached Whisper model. Use a single API worker. Keep .env private.
The database suite writes synthetic tickets. Live tests use network providers
and Gemini quota. The frontend commands assume the locked modules are installed.

```bash
docker compose up -d --wait
python -m uv run --locked python -m pytest -q tests/test_phase5c.py
python -m uv run --locked python -m pytest -q
LIVE_RAG=1 LIVE_PHASE4=1 LIVE_VOICE=1 python -m uv run --locked python -m pytest -q
npm --prefix frontend run build
npm --prefix frontend run lint
node --test frontend/tests/*.test.mjs
git diff --check
```

For manual review, start the API in Git Bash:

```bash
python -m uv run --locked python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

In a second terminal:

```bash
npm --prefix frontend run dev -- --host 127.0.0.1
```

Open the Vite URL. Use both themes at 320px and desktop widths. Tab through
the composer, open policy sources, double-click a suggestion and verify one
request. Cancel before allowing microphone access, then grant permission.
Check the mic light goes out. Switch accounts during transcription. Check
that speech only fills the original editable draft and never authorizes a
ticket. Test denied permission, device removal, cancellation, logout and
session expiry. Check the external service notice before playback, switch
answers during loading, pause and resume, and verify an unavailable reference
leaves readable text and copy controls.

## Execution record

The review environment passed the TypeScript/Vite build, ESLint and eleven
Node tests. Backend pytest stopped before collection because the virtual
environment targeted a missing Python 3.12 installation. Python, uv and Docker
were absent from PATH. Backend regression results, live checks, physical
microphone behavior and the responsive visual walkthrough remain unverified
here. Earlier baseline results belong to the previous revision.
