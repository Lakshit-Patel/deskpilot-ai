import asyncio
import io
import os
import wave
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.testclient import TestClient

from app.agent import services
from app.main import app
from app.security.identity import sign
from app.voice import audio, service


def auth(code="E101"):
    token = sign(code, "deskpilot-api", "JWT_SECRET", 600)
    return {"Authorization": "Bearer " + token}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "a" * 48)
    monkeypatch.setenv("MCP_SHARED_SECRET", "b" * 48)
    monkeypatch.setattr(service, "answers", {})
    with TestClient(app, headers=auth()) as api:
        yield api


def wav(seconds=1, silent=False):
    with io.BytesIO() as buf:
        with wave.open(buf, "wb") as out:
            out.setparams((1, 2, 16000, 0, "NONE", ""))
            out.writeframes((b"\x00\x00" if silent else b"\x00\x18") * (16000 * seconds))
        return buf.getvalue()


def upload(client, data, mime="audio/wav"):
    return client.post("/voice/transcribe", files={"audio": ("clip", data, mime)})


@pytest.mark.parametrize("header", ["", "Bearer invalid"])
def test_auth(client, header):
    client.headers.clear()
    if header:
        client.headers.update({"Authorization": header})
    assert upload(client, b"bad").status_code == 401
    assert client.post("/voice/speak", json={"reference": "0"*32}).status_code == 401


def test_transcript_is_only_a_draft(client, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    whisper = Mock()
    whisper.transcribe.return_value = (iter([SimpleNamespace(text=" CONFIRM ")]), None)
    monkeypatch.setattr(audio, "model", lambda: whisper)
    chat = AsyncMock()
    monkeypatch.setattr("app.main.chat", chat)
    response = upload(client, wav())
    assert response.json() == {"transcript": "CONFIRM"}
    assert response.headers["cache-control"] == "no-store"
    assert whisper.transcribe.call_args.args[0].shape == (16000,)
    assert whisper.transcribe.call_args.kwargs["beam_size"] == 1
    assert whisper.transcribe.call_args.kwargs["vad_filter"]
    assert not list(tmp_path.iterdir())
    chat.assert_not_awaited()


def test_upload_limits(client, monkeypatch):
    model = Mock(side_effect=AssertionError)
    monkeypatch.setattr(audio, "model", model)
    assert upload(client, b"").status_code == 422
    assert upload(client, b"invalid", "audio/webm").status_code == 422
    assert upload(client, wav(), "audio/webm").status_code == 422
    assert upload(client, wav(), "text/plain").status_code == 415
    assert upload(client, wav(silent=True)).status_code == 422
    assert upload(client, wav(61)).status_code == 413
    assert upload(client, bytes(service.MAX_AUDIO+1)).status_code == 413
    assert upload(client, bytes(service.MAX_BODY+1)).status_code == 413
    model.assert_not_called()


def test_busy_and_body_limit(client, monkeypatch):
    monkeypatch.setattr(service, "decoding", asyncio.Semaphore(0))
    assert upload(client, wav()).status_code == 429
    assert client.post("/voice/speak", json={"text": "x"*2048}).status_code == 413


def test_voice_failure(client, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(audio, "model", Mock(side_effect=RuntimeError("private dependency failure")))
    response = upload(client, wav())
    assert response.status_code == 503 and "private" not in response.text
    assert not list(tmp_path.iterdir())


def test_playback(client, monkeypatch, tmp_path):
    import edge_tts

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(services, "classify", lambda _: "assets")
    monkeypatch.setattr(services, "execute", AsyncMock(return_value="Laptop user@example.com"))
    reply = client.post("/chat", json={"message": "My assets"}).json()
    assert reply["answer"] == "Laptop [redacted]"
    body = {"reference": reply["speech_ref"]}

    async def stream():
        yield {"type": "audio", "data": b"ID3test"}

    edge = Mock(return_value=SimpleNamespace(stream=stream))
    monkeypatch.setattr(edge_tts, "Communicate", edge)
    assert client.post("/voice/speak", headers=auth("E102"), json=body).status_code == 404
    assert client.post("/voice/speak", json={"reference": "0"*32}).status_code == 404
    assert client.post("/voice/speak", json={**body, "text": "untrusted"}).status_code == 422
    edge.assert_not_called()
    response = client.post("/voice/speak", json=body)
    assert response.headers["content-type"] == "audio/mpeg"
    assert response.content == b"ID3test"
    assert edge.call_args.args == (reply["answer"],)
    assert not list(tmp_path.iterdir())
    edge.side_effect = RuntimeError("private failure")
    failed = client.post("/voice/speak", json=body)
    assert failed.status_code == 503 and "private" not in failed.text
    monkeypatch.setattr(service, "monotonic", lambda: float("inf"))
    assert client.post("/voice/speak", json=body).status_code == 404
    assert edge.call_count == 2


def test_ticket_preview_is_silent(client):
    reply = client.post("/chat", json={"message": "Open ticket: Printer offline"}).json()
    assert reply["status"] == "confirmation_required"
    assert reply["confirmation"] and reply["speech_ref"] is None
    assert not service.answers


@pytest.mark.skipif(os.getenv("LIVE_VOICE") != "1", reason="Uses Edge network and cached Whisper")
def test_live_voice(client, monkeypatch):
    monkeypatch.setattr(services, "execute", AsyncMock(return_value="The blue computer is on the desk."))
    reply = client.post("/chat", json={"message": "My assets"}).json()
    speech = client.post("/voice/speak", json={"reference": reply["speech_ref"]})
    assert speech.status_code == 200
    result = upload(client, speech.content, "audio/mpeg")
    assert result.status_code == 200
    assert "computer" in result.json()["transcript"].lower()
