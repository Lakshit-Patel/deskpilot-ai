# Phase 5B · Voice in the chat workspace

## Local setup in Git Bash

Use the existing Phase 4 demo configuration and calibrated Phase 3 index.
Start in the repository root. Keep the local .env private. The existing
WHISPER_MODEL default is base and TTS_VOICE defaults to en-US-AriaNeural.
Both are server settings. Restart the server after changing either.

The first transcription loads the model from the current Windows user's
Hugging Face cache or a configured local model directory. The request handler
uses local_files_only=True. Run under the account that cached the model,
with the same HF_HOME, or point WHISPER_MODEL at the existing converted
CTranslate2 model directory including tokenizer files. A missing cache returns
503. For a different machine, this optional one-time download requires internet:

```bash
uv run --locked python -c 'from faster_whisper import WhisperModel; WhisperModel("base", device="cpu", compute_type="int8", cpu_threads=2)'
```

Use one FastAPI worker for employee-bound references and ticket confirmations.
Run these commands in the first terminal:

```bash
docker compose up -d --wait
uv run --locked python -m pytest -q tests/test_phase5b.py
uv run --locked python -m pytest -q
LIVE_VOICE=1 uv run --locked python -m pytest -q tests/test_phase5b.py -k live_voice
LIVE_RAG=1 LIVE_PHASE4=1 LIVE_VOICE=1 uv run --locked python -m pytest -q
uv run --locked python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

The opt-in voice test sends a synthetic sentence through Edge and checks for
a recognizable word in the Whisper transcript. Live backend tests can create
synthetic tickets and consume Gemini quota. In a second Git Bash terminal
with Node 24 and the Phase 5A dependencies installed:

```bash
cd frontend
npm run build
npm run lint
node --test tests/*.test.mjs
npm run dev -- --host 127.0.0.1
```

## Data flow and limits

Both endpoints use the existing Authorization Bearer API JWT. The Vite proxy
strips /api. Keep access logging, request capture and tracing of content off.
Do not log authorization, references, transcript text or audio.

- POST /voice/transcribe accepts multipart/form-data with one file named
  audio. Result is JSON {"transcript":"..."}. There is no chat call or
  confirmation reference. Dictation appends to the editable draft. Send or
  Enter explicitly submits the reviewed text to /chat. The existing identity,
  redaction, LangGraph checks, employee-scoped MCP and preview rules apply.
  A spoken CONFIRM cannot attach a reference. Only the ticket Confirm button
  submits that reference. Keep the draft within 1,000 characters.
- Maximum file size is 10 MiB (10,485,760 bytes) plus 16 KiB multipart
  overhead. Upload time is capped at 20 seconds. The in-memory multipart
  spool threshold exceeds the entire allowed request. PyAV forces a demuxer,
  checks for one mono or stereo audio stream and counts decoded samples.
  It accepts audio/webm Opus, audio/ogg Opus or Vorbis, audio/mp4 AAC or
  Opus, audio/wav signed 16-bit little-endian PCM and audio/mpeg MP3.
  The decoder limits frames to 12,000, sample rates to 8–96 kHz and audio
  to 60 seconds or 960,000 mono float samples at 16 kHz. Container overhead
  or codec padding may cause a recording near the limit to be rejected.
- One upload and transcription slot per process. Decode and lazy cached
  Faster Whisper inference run in a worker thread on CPU INT8 with two CPU
  threads, beam size 1, VAD and a token limit per chunk. Concurrent work gets
  429. Client cancellation stops waiting but an already running native call
  can finish. Native inference has no hard process kill deadline. Transcripts
  can contain mistakes or sensitive words. Review before sending.
- Successful /chat answers may include speech_ref. Only final answers up to
  1,000 characters are eligible. The server reapplies redaction and screening
  and keeps only sanitized text, employee code and expiry under a random
  128-bit key. Phase 5C retains at most 128 entries for 600 seconds.
  References allow repeat listening by the same employee until expiry or
  eviction. Restart invalidates them. Sign-out clears client state. The
  server TTL remains independent of sign-out.
- POST /voice/speak accepts only JSON {"reference":"<32 lowercase hex digits>"}
  up to 1 KiB. It returns audio/mpeg with no-store. Two concurrent generations
  per process, 20 seconds total synthesis, 2,000,000 bytes maximum output.
  The browser plays an in-memory blob and revokes its URL when released.
  No application recording or MP3 files are written.
- 401 ends the session. 404 covers missing, expired and other-owner references.
  408 indicates upload timeout, 413 a limit violation, 415 unsupported media,
  422 invalid input or no speech, 429 busy and 503 unavailable voice services.
  Typed chat and the displayed answer remain available on voice failure.

## Privacy and manual checks

**Listen sends the sanitized answer to Microsoft's external Edge TTS service
over the internet.** Even filtered answers may include workplace information.
Avoid playback for sensitive content. External processing, service availability,
retention and network policies are outside DeskPilot's control. Review local
privacy requirements before enabling use. The app sends no chat history,
MCP tokens, raw tool payloads, citations or system prompts to Edge. Microphone
audio goes to local FastAPI. Browser and OS permissions and buffering still
apply. Use a trusted localhost origin or HTTPS and headphones in shared spaces.

1. In a supported browser allow microphone access. Record a question, stop,
   edit the transcript and check that only Send creates a chat turn. Verify
   Shift+Enter, Cancel, blocked permission, silence and the automatic stop
   just before 60 seconds. Check that the microphone indicator turns off.
2. Dictate a synthetic ticket request and send. Speak CONFIRM and verify the
   draft never executes a write. Use the separate button on a new preview
   only when intending to create a fixture ticket.
3. Listen, pause, resume and stop. Select another answer while audio is
   loading or playing. Wait over ten minutes to test expiry with a fresh token
   for the same account, or use the Phase 5C clock-controlled tests.
   Test offline Edge access. Verify the visible answer remains readable.
4. Switch chats, sign out or expire the session during permission, recording,
   upload and playback. Sign in as a different employee. Check that no
   recording, draft, playback or pending result follows the session.
5. Repeat in Chromium, Firefox and Safari where available. MediaRecorder
   codecs and autoplay policy vary. A browser can deny delayed audio playback.
   The workspace requires a secure context for microphone access.
