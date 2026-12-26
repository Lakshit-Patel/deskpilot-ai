import asyncio
import secrets
from time import monotonic

from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartParser
from starlette.concurrency import run_in_threadpool

from app.security.filters import redact, unsafe

from . import audio

MAX_AUDIO = 10 * 1024 * 1024
MAX_BODY = MAX_AUDIO + 16384
decoding = asyncio.Semaphore(1)
speaking = asyncio.Semaphore(2)
answers: dict[str, tuple[str, float, str]] = {}


class MemoryParser(MultiPartParser):
    spool_max_size = MAX_BODY + 1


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
    for key, (_, expiry, _) in list(answers.items()):
        if expiry <= now:
            del answers[key]
    if len(answers) >= 128:
        del answers[next(iter(answers))]
    reference = secrets.token_hex(16)
    answers[reference] = (owner, now + 120, clean)
    asyncio.get_running_loop().call_later(120, answers.pop, reference, None)
    return reference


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
            yield chunk

    try:
        async with asyncio.timeout(20):
            form = await MemoryParser(request.headers, limited(), max_files=1, max_fields=0).parse()
            try:
                upload = form.get("audio")
                if not isinstance(upload, UploadFile) or not upload.size:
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
    except Exception:
        raise HTTPException(422, "Invalid upload.") from None


async def transcribe(request: Request) -> dict[str, str]:
    if decoding.locked():
        raise HTTPException(429, "Voice busy.")
    async with decoding:
        data, mime = await recording(request)
        text = await run_in_threadpool(audio.transcribe, data, mime)
        return {"transcript": text}
