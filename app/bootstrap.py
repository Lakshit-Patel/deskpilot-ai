"""Single-process Compose entry point. Do all writes before accepting requests."""
import json
import math
import os
from pathlib import Path
from urllib.parse import urljoin
from urllib.request import urlopen

import uvicorn
from fastapi import HTTPException

from app.main import app
from app.rag import cli
from app.rag.gemini import Gemini, setting
from app.rag.index import chunks, digest, sync
from app.security.identity import key


class StartupError(RuntimeError):
    """Operator-safe diagnosis without SDK payloads, URLs or exception details."""


def atomic_write(path: Path, text: str) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(text, encoding="utf8")
    temporary.replace(path)


def initialize(store, calibration: Path, api: Gemini, k: int) -> str:
    """Reuse Phase 3 metadata and threshold format, including for host-side queries."""
    if not 1 <= k <= 50:
        raise StartupError("RAG_TOP_K must be between 1 and 50.")
    desired = chunks(cli.ROOT)
    if not desired:
        raise StartupError("No sections in data/policies. Check the build context.")
    changes = sync(store, cli.ROOT, api.embed)
    print("Policy upserts:", changes)
    rows = store.get(include=["documents", "metadatas"])
    actual = dict(zip(rows["ids"], zip(rows["documents"], rows["metadatas"], strict=True), strict=True))
    expected = {c.metadata["chunk_id"]: (c.text, c.metadata) for c in desired}
    if actual != expected:
        raise StartupError("Indexed documents differ from policy files. Check CHROMA_PATH and index integrity.")
    version = cli.fingerprint(store)
    inputs = digest(json.dumps([version, api.embedding, k, cli.QUESTIONS.read_text(encoding="utf8")]))
    stamp = calibration.with_suffix(".inputs")
    if not changes and calibration.exists() and stamp.exists():
        try:
            raw = calibration.read_text(encoding="utf8")
            saved, limit = json.loads(raw)
            if (saved == version and type(limit) in (int, float) and math.isfinite(limit)
                    and -1 <= limit <= 2 and stamp.read_text(encoding="utf8") == digest(inputs + raw)):
                print("Reusing calibrated policy index.")
                return version
        except (ValueError, TypeError, OverflowError):
            pass  # An interrupted or corrupt calibration needs a fresh evaluation.
    print("Calibrating retrieval against data/questions.json.")
    limit = cli.evaluate(store, api, k)
    if limit is None or not math.isfinite(limit) or not -1 <= limit <= 2:
        raise StartupError("No usable policy threshold. Inspect policy examples, embedding model and RAG_TOP_K.")
    raw = json.dumps([version, limit])
    atomic_write(calibration, raw)
    atomic_write(stamp, digest(inputs + raw))
    print("Saved calibrated policy index.")
    return version


def validate_settings() -> None:
    try:
        key("JWT_SECRET")
        key("MCP_SHARED_SECRET")
    except RuntimeError:
        raise StartupError("JWT_SECRET and MCP_SHARED_SECRET must be independent and at least 32 characters.") from None
    if os.getenv("ENABLE_DEMO_AUTH") == "1":
        if os.getenv("DESKPILOT_ENV") != "development":
            raise StartupError("Demo login requires DESKPILOT_ENV=development or disable ENABLE_DEMO_AUTH.")
        password = os.getenv("DEMO_PASSWORD", "").strip()
        if len(password) < 16 or password in (key("JWT_SECRET"), key("MCP_SHARED_SECRET")):
            raise StartupError("Configure a separate DEMO_PASSWORD of at least 16 characters.")


def serve() -> None:
    validate_settings()
    try:
        top_k = int(setting("RAG_TOP_K"))
    except ValueError:
        raise StartupError("RAG_TOP_K must be an integer between 1 and 50.") from None
    print("Checking Gemini configuration and opening CHROMA_PATH.")
    api = Gemini()
    store, calibration = cli.open_index(api)
    try:
        version = initialize(store, calibration, api, top_k)
    finally:
        api.client.close()
    calibrated = calibration.read_bytes()
    probe = urljoin(setting("MCP_SERVER_URL"), "/ready")

    @app.get("/ready", include_in_schema=False)
    def ready():
        try:
            if calibration.read_bytes() != calibrated or not store.count() or cli.fingerprint(store) != version:
                raise ValueError
            with urlopen(probe, timeout=4) as response:
                if response.status != 204:
                    raise ValueError
        except Exception:
            raise HTTPException(503, "Policy index or tool service unavailable.") from None
        return {"status": "ready"}

    print("Policy startup complete. Starting one API worker.")
    uvicorn.run(app, host="0.0.0.0", port=8000, workers=1, access_log=False)


if __name__ == "__main__":
    try:
        serve()
    except StartupError as error:
        raise SystemExit(str(error)) from None
    except Exception:
        raise SystemExit("Startup failed. Inspect the last policy step, Chroma permissions, "
                         "Gemini model access, quota and network connectivity.") from None
