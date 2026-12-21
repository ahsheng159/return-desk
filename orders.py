"""單一登入身分的教學資料。正式系統要改由已驗證的工作階段取得身分。"""
import json
from pathlib import Path

def lookup(order_id: str) -> dict:
    orders = json.loads((Path(__file__).parent/"data/orders.json").read_text(encoding="utf-8"))
    for row in orders:
        if row["owner"] == "demo-01" and row["order_id"] == order_id:
            return {k:row[k] for k in ("order_id", "status", "day", "product")}
    return {"error":"查無可存取的訂單"}
