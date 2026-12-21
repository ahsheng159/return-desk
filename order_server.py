from mcp.server.fastmcp import FastMCP
from orders import lookup

server = FastMCP("ReturnDesk")

@server.tool()
def get_order(order_id: str) -> dict:
    """限查目前示範顧客的訂單。day 為簽收第幾天，未簽收為空。"""
    return lookup(order_id)

if __name__ == "__main__":
    server.run(transport="stdio")
