"""Offline startup tests: no provider, server, Docker or shared Chroma directory."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import yaml

from app import bootstrap
from app.rag import cli


@pytest.fixture
def index(tmp_path, monkeypatch):
    policies = tmp_path / "policies"
    policies.mkdir()
    for name in ("HR-01.md", "HR-02.md"):
        (policies / name).write_bytes((cli.ROOT / name).read_bytes())
    questions = tmp_path / "questions.json"
    questions.write_bytes(cli.QUESTIONS.read_bytes())
    monkeypatch.setattr(cli, "ROOT", policies)
    monkeypatch.setattr(cli, "QUESTIONS", questions)
    monkeypatch.setattr(cli, "evaluate", Mock(return_value=0.43))
    api = SimpleNamespace(embedding="demo", embed=Mock(return_value=[[1.0, 0.0]] * 4))
    store = Mock()
    store.get.return_value = {"ids": [], "documents": [], "metadatas": []}

    def upsert(**batch):
        store.get.return_value = batch

    store.upsert.side_effect = upsert
    return store, tmp_path / "test.json", api


def test_restart_and_calibration_inputs(index):
    store, path, api = index
    version = bootstrap.initialize(*index, 3)
    assert bootstrap.initialize(*index, 3) == version
    assert api.embed.call_count == cli.evaluate.call_count == 1
    bootstrap.initialize(*index, 2)
    cli.QUESTIONS.write_text(cli.QUESTIONS.read_text(encoding="utf8") + " ", encoding="utf8")
    bootstrap.initialize(*index, 2)
    path.write_text("broken", encoding="utf8")
    bootstrap.initialize(*index, 2)
    assert cli.evaluate.call_count == 4
    assert api.embed.call_count == 1
    store.get.return_value["documents"][0] = "Tampered"
    with pytest.raises(bootstrap.StartupError, match="Indexed"):
        bootstrap.initialize(*index, 2)


def test_no_threshold_no_ready(index):
    store, path, api = index
    cli.evaluate.return_value = None
    with pytest.raises(bootstrap.StartupError, match="threshold"):
        bootstrap.initialize(*index, 3)
    assert not path.exists()
    cli.evaluate.return_value = 0.3
    bootstrap.initialize(*index, 3)
    assert api.embed.call_count == 1
    assert cli.evaluate.call_count == 2


def test_empty_source_does_not_delete_index(index):
    store, _, _ = index
    for policy in cli.ROOT.glob("*.md"):
        policy.unlink()
    with pytest.raises(bootstrap.StartupError, match="sections"):
        bootstrap.initialize(*index, 3)
    store.delete.assert_not_called()


def test_demo_is_opt_in(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "a"*48)
    monkeypatch.setenv("MCP_SHARED_SECRET", "b"*48)
    monkeypatch.setenv("ENABLE_DEMO_AUTH", "1")
    monkeypatch.setenv("DESKPILOT_ENV", "production")
    with pytest.raises(bootstrap.StartupError, match="development"):
        bootstrap.validate_settings()


def test_proxy_and_build_boundaries():
    compose = yaml.safe_load(Path("compose.yaml").read_text(encoding="utf8"))
    services = compose["services"]
    assert set(services) == {"db", "mcp", "backend", "frontend"}
    assert "pgdata:/var/lib/postgresql/data" in services["db"]["volumes"]
    assert set(services["backend"]["volumes"]) == {"chroma:/state/chroma", "whisper:/state/whisper"}
    for service in services.values():
        assert service["healthcheck"]["test"]
        assert all(port.startswith("127.0.0.1:") for port in service["ports"])
    for service, dependency in (("mcp", "db"), ("backend", "mcp"), ("frontend", "backend")):
        assert services[service]["depends_on"][dependency]["condition"] == "service_healthy"
    api = services["backend"]["environment"]
    assert api["MCP_SERVER_URL"] == "http://mcp:8001/mcp"
    assert not any("DESK_ADMIN_PASSWORD" in v or "DESK_APP_PASSWORD" in v for v in api.values())
    assert "JWT_SECRET" not in services["mcp"]["environment"]
    assert not services["frontend"].get("environment")
    assert not services["frontend"]["build"].get("args")
    nginx = Path("frontend/nginx.conf").read_text(encoding="utf8")
    assert "location /api/" in nginx and "proxy_pass http://deskpilot_api/;" in nginx
    assert "proxy_next_upstream off;" in nginx
    assert "client_max_body_size 11m;" in nginx
    assert "/index.html;" in nginx
    assert "npm ci" in Path("frontend/Dockerfile").read_text(encoding="utf8")
    assert "**/.env*" in Path(".dockerignore").read_text(encoding="utf8")
