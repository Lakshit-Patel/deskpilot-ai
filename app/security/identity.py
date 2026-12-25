import os
import time
from contextvars import ContextVar

import jwt

EMPLOYEES = {"E101": 1, "E102": 2, "E103": 3, "E104": 4, "E105": 5}
employee: ContextVar[str] = ContextVar("verified_employee")


def key(name: str) -> str:
    value = os.getenv(name, "")
    if len(value.strip()) < 32 or value == os.getenv("MCP_SHARED_SECRET" if name == "JWT_SECRET" else "JWT_SECRET"):
        raise RuntimeError("Configure independent signing keys")
    return value


def sign(subject: str, audience: str, secret: str, lifetime: int) -> str:
    now = int(time.time())
    return jwt.encode(dict(sub=subject, iss="deskpilot", aud=audience, iat=now,
                           exp=now + lifetime), key(secret), algorithm="HS256")


def verify(header: str) -> str:
    if not header.startswith("Bearer ") or len(header) > 4096:
        raise ValueError
    claims = jwt.decode(
        header[7:], key("JWT_SECRET"), algorithms=["HS256"], issuer="deskpilot",
        audience="deskpilot-api", options={"require": ["sub", "iat", "exp"], "strict_aud": True},
    )
    if (claims["sub"] not in EMPLOYEES or type(claims["iat"]) is not int
            or type(claims["exp"]) is not int or not 0 < claims["exp"] - claims["iat"] <= 900):
        raise ValueError
    return claims["sub"]


def mcp_token() -> str:
    return sign(str(EMPLOYEES[employee.get()]), "deskpilot-mcp", "MCP_SHARED_SECRET", 90)
