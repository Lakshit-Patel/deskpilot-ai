import asyncio
from urllib.request import urlopen

from fastmcp import Client


async def check() -> None:
    async with asyncio.timeout(8), Client("http://127.0.0.1:8001/mcp") as client:
        if len(await client.list_tools()) < 4:
            raise RuntimeError("Missing tools")


if __name__ == "__main__":
    with urlopen("http://127.0.0.1:8001/ready", timeout=5) as response:
        if response.status != 204:
            raise SystemExit("Database probe failed")
    asyncio.run(check())
