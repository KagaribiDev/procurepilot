import pytest
from fastmcp import Client

from conftest import MCP_URL


pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_mcp_tools_are_registered_and_read_tools_work() -> None:
    async with Client(MCP_URL) as client:
        tools = await client.list_tools()
        names = {tool.name for tool in tools}
        result = await client.call_tool("part_search", {"name": "火花塞"})

    expected = {
        "supplier_query",
        "part_query",
        "part_search",
        "part_by_supplier",
        "order_create",
        "order_update",
        "order_search_details",
        "inventory_warning",
    }
    assert expected <= names
    text = result.content[0].text
    assert "火花塞" in text
    assert "purchasePrice" in text
