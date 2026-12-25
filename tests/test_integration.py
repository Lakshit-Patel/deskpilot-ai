import pytest
from dotenv import load_dotenv
from fastmcp.exceptions import ToolError

from app.tools.mcp_client import DeskPilotClient
from scripts.smoke import issue

pytestmark = pytest.mark.asyncio
load_dotenv()


async def test_queries():
    for employee in range(1, 6):
        client = DeskPilotClient(issue(employee))
        assert "get_leave_balance" in await client.discover()
        assert await client.invoke("get_leave_balance") == {
            "balances": [{"category": "annual", "days": 10 + employee}]
        }
        assert await client.invoke("get_employee_assets") == {
            "assets": [{"tag": f"LT-{employee}", "kind": "laptop"}]
        }
        ticket = await client.invoke("get_ticket_status", ticket_id=employee)
        assert ticket["id"] == employee


async def test_denials():
    for token in (None, "invalid", issue(1, 500)):
        with pytest.raises(ToolError):
            await DeskPilotClient(token).invoke("get_employee_assets")
    client = DeskPilotClient(issue(1))
    for value in (2, "2 OR 1=1"):
        with pytest.raises(ToolError):
            await client.invoke("get_ticket_status", ticket_id=value)


async def test_creation():
    owner = DeskPilotClient(issue(2))
    ticket = await owner.invoke("create_support_ticket", summary="'); DROP TABLE tickets; --")
    assert ticket["status"] == "open"
    assert await owner.invoke("get_ticket_status", ticket_id=ticket["id"]) == ticket
    with pytest.raises(ToolError):
        await DeskPilotClient(issue(1)).invoke("get_ticket_status", ticket_id=ticket["id"])
