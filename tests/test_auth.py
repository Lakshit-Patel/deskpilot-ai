import pytest
from fastmcp.exceptions import ToolError

from mcp_server.server import authenticate
from scripts.smoke import issue


def test_identity(monkeypatch):
    monkeypatch.setenv("MCP_SHARED_SECRET", "a" * 40)
    header = "Bearer " + issue(2)
    assert authenticate(header) == 2
    monkeypatch.setenv("MCP_SHARED_SECRET", "b" * 40)
    for invalid in ("", header, "Bearer broken", "Bearer " + issue(1, 400)):
        with pytest.raises(ToolError):
            authenticate(invalid)


@pytest.mark.parametrize("overrides", [
    {"iat": -120, "exp": -60},
    {"aud": "wrong-audience"},
    {"iss": "wrong-issuer"},
])
def test_invalid_claims(monkeypatch, overrides):
    import time
    import jwt

    secret = "a" * 40
    monkeypatch.setenv("MCP_SHARED_SECRET", secret)
    now = int(time.time())

    claims = {
        "sub": "1",
        "iat": now,
        "exp": now + 60,
        "aud": "deskpilot-mcp",
        "iss": "deskpilot",
    }

    for key, value in overrides.items():
        claims[key] = now + value if key in ("iat", "exp") else value

    token = jwt.encode(claims, secret, algorithm="HS256")

    with pytest.raises(ToolError):
        authenticate("Bearer " + token)
