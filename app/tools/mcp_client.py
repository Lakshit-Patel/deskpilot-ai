import asyncio
import os

from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport


class DeskPilotClient:
    def __init__(self, token: str | None):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        url = os.getenv("MCP_SERVER_URL", "http://127.0.0.1:8001/mcp")
        self._client = Client(StreamableHttpTransport(url, headers=headers), timeout=10)

    async def discover(self) -> set[str]:
        async with asyncio.timeout(15), self._client as session:
            return {tool.name for tool in await session.list_tools()}

    async def invoke(self, name: str, **arguments: object) -> dict:
        async with asyncio.timeout(15), self._client as session:
            result = await session.call_tool(name, arguments)
            if result.structured_content is None:
                raise RuntimeError("Missing tool output")
            return result.structured_content
