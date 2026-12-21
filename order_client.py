"""MCP Python SDK 1.x。執行本檔可用真正的 stdio 連線測試工具。"""
import asyncio
from pathlib import Path
import sys
import json
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def get_order(order_id: str) -> dict:
    script = Path(__file__).resolve().with_name("order_server.py")
    params = StdioServerParameters(command=sys.executable, args=[str(script)])
    async with stdio_client(params) as streams:
        async with ClientSession(*streams) as session:
            await session.initialize()
            tools = await session.list_tools()
            if "get_order" not in [t.name for t in tools.tools]:
                raise RuntimeError("MCP 未提供 get_order")
            res = await session.call_tool("get_order", arguments={"order_id":order_id})
            if res.isError:
                raise RuntimeError("查詢失敗，請轉人工")
            if isinstance(getattr(res,"structuredContent",None),dict):
                return res.structuredContent
            return json.loads(res.content[0].text)

async def smoke_test():
    allowed = await asyncio.wait_for(get_order("A1001"), timeout=30)
    denied = await asyncio.wait_for(get_order("A1003"), timeout=30)
    assert allowed.get("day") == 3 and "owner" not in allowed, allowed
    assert "error" in denied and "day" not in denied, denied
    print("MCP OK", allowed, denied)

if __name__ == "__main__":
    asyncio.run(smoke_test())
