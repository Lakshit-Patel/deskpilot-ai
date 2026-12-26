import asyncio
import os

import jwt
import psycopg
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.dependencies import get_http_headers
from psycopg.rows import dict_row
from starlette.responses import Response

server = FastMCP("DeskPilot")


def authenticate(header: str) -> int:
    secret = os.environ.get("MCP_SHARED_SECRET", "")
    if len(secret.strip()) < 32 or len(header) > 4096 or not header.startswith("Bearer "):
        raise ToolError("Authentication required")
    try:
        claims = jwt.decode(
            header[7:], secret, algorithms=["HS256"], audience="deskpilot-mcp",
            issuer="deskpilot", options={"require": ["sub", "iat", "exp"], "strict_aud": True},
        )
        employee = int(claims["sub"])
        if not (claims["sub"] == str(employee) and 0 < employee <= 2147483647 and
                type(claims["exp"]) is int and type(claims["iat"]) is int and
                0 < claims["exp"] - claims["iat"] <= 300):
            raise ValueError
        return employee
    except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError):
        raise ToolError("Invalid authentication") from None


def connect():
    return psycopg.connect(
        host="db", dbname="deskpilot", user="desk_reader",
        password=os.environ["APP_PASSWORD"], connect_timeout=3,
        options="-c statement_timeout=3000 -c lock_timeout=1500",
        row_factory=dict_row,
    )


def check_database() -> None:
    with connect() as connection:
        connection.execute(
            "SELECT b.days, a.tag, t.id, t.status FROM balances b "
            "JOIN assets a USING (employee_id) JOIN tickets t USING (employee_id) LIMIT 0"
        )


@server.custom_route("/ready", methods=["GET"])
async def ready(request) -> Response:
    try:
        await asyncio.to_thread(check_database)
    except (psycopg.Error, KeyError):
        return Response(status_code=503)
    return Response(status_code=204)


def query(statement: str, *values: object) -> list[dict]:
    headers = get_http_headers(include={"authorization"})
    employee = authenticate(headers.get("authorization", ""))
    try:
        with connect() as connection:
            return connection.execute(statement, (employee, *values)).fetchall()
    except psycopg.Error:
        raise ToolError("Request could not be completed") from None


@server.tool
def get_leave_balance() -> dict:
    """List your remaining leave days by category."""
    return {"balances": query(
        "SELECT category, days FROM balances WHERE employee_id = %s ORDER BY category"
    )}


@server.tool
def get_employee_assets() -> dict:
    """List your assigned equipment."""
    return {"assets": query(
        "SELECT tag, kind FROM assets WHERE employee_id = %s ORDER BY tag"
    )}


@server.tool
def get_ticket_status(ticket_id: int) -> dict:
    """Check one of your support tickets."""
    rows = query(
        "SELECT id, status FROM tickets WHERE employee_id = %s AND id = %s", ticket_id
    )
    if not rows:
        raise ToolError("Ticket unavailable")
    return rows[0]


@server.tool
def create_support_ticket(summary: str) -> dict:
    """Open a support ticket with a short issue description."""
    if not 1 <= len(summary.strip()) <= 200 or "\x00" in summary:
        raise ToolError("Invalid summary")
    return query(
        "INSERT INTO tickets(employee_id, summary) VALUES (%s, %s) RETURNING id, status",
        summary.strip(),
    )[0]


if __name__ == "__main__":
    server.run(transport="streamable-http", host="0.0.0.0", port=8001,
               path="/mcp", stateless_http=True, log_level="ERROR")
