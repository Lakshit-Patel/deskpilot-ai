import asyncio
import os
from functools import lru_cache
from io import BytesIO

from fastapi import HTTPException

RATE = 16000
LIMIT = RATE * 60
FORMATS = {
    "audio/webm": ("webm", {"opus"}),
    "audio/ogg": ("ogg", {"opus", "vorbis"}),
    "audio/mp4": ("mov", {"aac", "opus"}),
    "audio/wav": ("wav", {"pcm_s16le"}),
    "audio/mpeg": ("mp3", {"mp3", "mp3float"}),
}


def decode(data: bytes, mime: str):
    """Force a single demuxer and count real samples before Whisper sees them."""
    import av
    import numpy as np

    if mime not in FORMATS:
        raise HTTPException(415, "Unsupported recording format.")
    container, codecs = FORMATS[mime]
    output = np.empty(LIMIT, dtype=np.float32)
    used = 0
    try:
        with av.open(BytesIO(data), format=container, options={
            "protocol_whitelist": "pipe", "probesize": "1048576",
            "analyzeduration": "1000000", "max_streams": "2",
        }) as source:
            if len(source.streams) != 1 or len(source.streams.audio) != 1:
                raise ValueError
            stream = source.streams.audio[0]
            codec = stream.codec_context
            if codec.name not in codecs or not 1 <= codec.channels <= 2:
                raise ValueError
            codec.thread_count = 1
            converter = av.audio.resampler.AudioResampler(format="flt", layout="mono", rate=RATE)
            samples = 0
            rate = codec.sample_rate
            for index, frame in enumerate(source.decode(audio=0)):
                if (index >= 12000 or not 8000 <= frame.sample_rate <= 96000
                        or frame.sample_rate != rate or len(frame.layout.channels) > 2):
                    raise ValueError
                samples += frame.samples
                if samples > frame.sample_rate * 60:
                    raise HTTPException(413, "Recording exceeds 60 seconds.")
                frame.pts = None
                for block in converter.resample(frame):
                    end = used + block.samples
                    if end > LIMIT:
                        raise HTTPException(413, "Recording exceeds 60 seconds.")
                    output[used:end] = block.to_ndarray().ravel()
                    used = end
            if not samples:
                raise ValueError
            for block in converter.resample(None):
                end = used + block.samples
                if end > LIMIT:
                    raise HTTPException(413, "Recording exceeds 60 seconds.")
                output[used:end] = block.to_ndarray().ravel()
                used = end
        if not used or not np.isfinite(output[:used]).all():
            raise ValueError
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "Invalid audio.") from None
    return output[:used]


@lru_cache(maxsize=1)
def model():
    from faster_whisper import WhisperModel

    return WhisperModel(os.getenv("WHISPER_MODEL", "base"), device="cpu",
                        compute_type="int8", cpu_threads=2,
                        local_files_only=os.getenv("WHISPER_ALLOW_DOWNLOAD", "0") != "1")


def transcribe(data: bytes, mime: str) -> str:
    try:
        import numpy as np

        audio = decode(data, mime)
        if np.max(np.abs(audio)) < 0.0001:
            raise HTTPException(422, "No speech detected.")
        segments, _ = model().transcribe(
            audio, beam_size=1, vad_filter=True, condition_on_previous_text=False,
            temperature=0.0, max_new_tokens=256,
        )
        text = " ".join(s.text.strip() for s in segments).strip()
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, "Transcription unavailable.") from None
    if not text:
        raise HTTPException(422, "No speech detected.")
    if len(text) > 4000:
        raise HTTPException(422, "Transcript too long. Record a shorter message.")
    return text


async def synthesize(text: str) -> bytes:
    from edge_tts import Communicate

    audio = bytearray()
    async with asyncio.timeout(20):
        speaker = Communicate(text, voice=os.getenv("TTS_VOICE", "en-US-AriaNeural"),
                              connect_timeout=5, receive_timeout=10)
        async for chunk in speaker.stream():
            if chunk["type"] == "audio":
                if len(audio) + len(chunk["data"]) > 2_000_000:
                    raise ValueError
                audio.extend(chunk["data"])
    if not audio:
        raise ValueError
    return bytes(audio)
