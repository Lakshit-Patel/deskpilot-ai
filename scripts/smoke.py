import asyncio
import os
import time

import jwt
from dotenv import load_dotenv

from app.tools.mcp_client import DeskPilotClient


def issue(employee: int, age: int = 0) -> str:
    """Local fixture issuer only."""
    now = int(time.time()) - age
    return jwt.encode(
        dict(sub=str(employee), iat=now, exp=now + 120,
             iss="deskpilot", aud="deskpilot-mcp"),
        os.environ["MCP_SHARED_SECRET"], algorithm="HS256",
    )


async def main() -> None:
    load_dotenv()
    client = DeskPilotClient(issue(1))
    print(sorted(await client.discover()))
    print(await client.invoke("get_leave_balance"))
    print(await client.invoke("get_employee_assets"))
    print(await client.invoke("get_ticket_status", ticket_id=1))


if __name__ == "__main__":
    asyncio.run(main())
