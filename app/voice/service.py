import asyncio
import secrets
from time import monotonic

from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from python_multipart.exceptions import MultipartParseError
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from app.security.filters import redact, unsafe

from . import audio

MAX_AUDIO = 10 * 1024 * 1024
MAX_BODY = MAX_AUDIO + 16384
SPEECH_TTL = 600
TRANSCRIPTION_TIMEOUT = 45
decoding = asyncio.Semaphore(1)
speaking = asyncio.Semaphore(2)
answers: dict[str, tuple[str, float, str]] = {}


class MemoryParser(MultiPartParser):
    spool_max_size = MAX_BODY + 1

    def on_part_begin(self) -> None:
        super().on_part_begin()
        self.header_bytes = 0

    def limit_header(self, size: int) -> None:
        self.header_bytes += size
        if self.header_bytes > 8192:
            raise HTTPException(413, "Upload headers too large.")

    def on_header_field(self, data: bytes, start: int, end: int) -> None:
        self.limit_header(end - start)
        super().on_header_field(data, start, end)

    def on_header_value(self, data: bytes, start: int, end: int) -> None:
        self.limit_header(end - start)
        super().on_header_value(data, start, end)

    def on_end(self) -> None:
        self.complete = True

    complete = False


class SpeechRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    reference: str = Field(pattern=r"^[a-f0-9]{32}$", repr=False)


def remember(owner: str, answer: str) -> str | None:
    if not 1 <= len(answer) <= 1000:
        return None
    clean = redact(answer)
    if not 1 <= len(clean) <= 1000 or unsafe(clean):
        return None
    now = monotonic()
    if len(answers) >= 128:
        del answers[next(iter(answers))]
    reference = secrets.token_hex(16)
    answers[reference] = (owner, now + SPEECH_TTL, clean)
    # A single sweep avoids keeping an expiry callback for every evicted reply.
    if len(answers) == 1:
        asyncio.get_running_loop().call_later(SPEECH_TTL, sweep, answers)
    return reference


def sweep(cache: dict[str, tuple[str, float, str]]) -> None:
    now = monotonic()
    while cache:
        first = next(iter(cache))
        delay = cache[first][1] - now
        if delay > 0:
            asyncio.get_running_loop().call_later(delay, sweep, cache)
            return
        del cache[first]


async def speak(owner: str, request: Request) -> Response:
    if request.headers.get("content-type", "").split(";")[0].lower() != "application/json":
        raise HTTPException(415, "Expected JSON.")
    raw = bytearray()
    try:
        async with asyncio.timeout(5):
            async for chunk in request.stream():
                if len(raw) + len(chunk) > 1024:
                    raise HTTPException(413, "Request too large.")
                raw.extend(chunk)
        body = SpeechRequest.model_validate_json(raw)
    except ValidationError:
        raise HTTPException(422, "Invalid reference.") from None
    except TimeoutError:
        raise HTTPException(408, "Request timed out.") from None
    entry = answers.get(body.reference)
    if not entry or entry[0] != owner or entry[1] <= monotonic():
        raise HTTPException(404, "Playback unavailable.")
    if speaking.locked():
        raise HTTPException(429, "Voice busy.")
    async with speaking:
        try:
            data = await audio.synthesize(entry[2])
        except Exception:
            raise HTTPException(503, "Playback unavailable.") from None
    return Response(data, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


async def recording(request: Request) -> tuple[bytes, str]:
    if request.headers.get("content-type", "").split(";")[0].lower() != "multipart/form-data":
        raise HTTPException(415, "Expected multipart audio.")

    async def limited():
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > MAX_BODY:
                raise HTTPException(413, "Upload too large.")
            for start in range(0, len(chunk), 65536):
                yield chunk[start:start + 65536]
                await asyncio.sleep(0)

    try:
        async with asyncio.timeout(20):
            parser = MemoryParser(request.headers, limited(), max_files=1, max_fields=0)
            form = await parser.parse()
            try:
                upload = form.get("audio")
                if not parser.complete or not isinstance(upload, UploadFile) or not upload.size:
                    raise ValueError
                if upload.size > MAX_AUDIO:
                    raise HTTPException(413, "Upload too large.")
                return await upload.read(), (upload.content_type or "").split(";")[0].lower()
            finally:
                await form.close()
    except HTTPException:
        raise
    except TimeoutError:
        raise HTTPException(408, "Upload timed out.") from None
    except MultiPartException as exc:
        # Starlette closes uploads and chains the original parser failure.
        # The per-line cap can fire before our cumulative header callbacks.
        cause = exc.__cause__
        if isinstance(cause, MultipartParseError) and str(cause) == "Maximum header size exceeded":
            raise HTTPException(413, "Upload headers too large.") from None
        raise HTTPException(422, "Invalid upload.") from None
    except Exception:
        raise HTTPException(422, "Invalid upload.") from None


async def transcribe(request: Request) -> dict[str, str]:
    if decoding.locked():
        raise HTTPException(429, "Voice busy.")
    slot = decoding
    await slot.acquire()
    try:
        data, mime = await recording(request)
        worker = asyncio.get_running_loop().run_in_executor(None, audio.transcribe, data, mime)
    except BaseException:
        slot.release()
        raise

    def done(job: asyncio.Future) -> None:
        slot.release()
        if not job.cancelled():
            job.exception()  # Observe late failures without logging the input or traceback.

    worker.add_done_callback(done)
    try:
        text = await asyncio.wait_for(asyncio.shield(worker), TRANSCRIPTION_TIMEOUT)
    except TimeoutError:
        raise HTTPException(504, "Transcription timed out.") from None
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, "Transcription unavailable.") from None
    return {"transcript": text}
