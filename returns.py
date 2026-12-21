"""示範商店的退貨流程。只有網頁確認事件能呼叫 confirm，模型沒有此工具。"""
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from orders import lookup

REASONS = ("尺寸不合", "款式不合適", "買錯商品", "不再需要")
WINDOW = 14
TTL = 15 * 60
CUSTOMER = "demo-01"


def eligible(order):
    return (order.get("status") == "已簽收" and order.get("product") == "一般商品"
            and type(order.get("day")) is int and 1 <= order["day"] <= WINDOW)


def verified_order(order_id):
    order = lookup(order_id)
    if order.get("order_id") != order_id or not eligible(order):
        raise ValueError("目前不符合自動受理條件，請向人工客服確認。")
    return order


class ReturnStore:
    def __init__(self, path=None):
        self.path = Path(path or os.getenv("RETURNDESK_DB") or
                         Path(__file__).parent / "runtime" / "returns.sqlite3")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS drafts(
                    token TEXT PRIMARY KEY, session TEXT NOT NULL, customer TEXT NOT NULL,
                    order_id TEXT NOT NULL, reason TEXT NOT NULL, created INTEGER NOT NULL,
                    state TEXT NOT NULL DEFAULT 'pending', ticket TEXT);
                CREATE TABLE IF NOT EXISTS tickets(
                    ticket TEXT PRIMARY KEY, customer TEXT NOT NULL, order_id TEXT NOT NULL,
                    reason TEXT NOT NULL, created INTEGER NOT NULL, token TEXT UNIQUE NOT NULL,
                    status TEXT NOT NULL DEFAULT '待人工審核', UNIQUE(customer, order_id));
            """)

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def list_tickets(self):
        with self.db() as db:
            return [dict(row) for row in db.execute(
                "SELECT ticket,order_id,reason,created,status FROM tickets "
                "WHERE customer=? ORDER BY created DESC", (CUSTOMER,))]

    def prepare(self, session, order_id, reason, *, unused, complete):
        if not session or reason not in REASONS or unused is not True or complete is not True:
            raise ValueError("請確認商品未使用且配件與包裝完整。瑕疵或缺件請轉人工處理。")
        order = verified_order(order_id)
        token = uuid4().hex
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("UPDATE drafts SET state='cancelled' WHERE session=? AND state='pending'",
                       (session,))
            db.execute("INSERT INTO drafts(token,session,customer,order_id,reason,created) "
                       "VALUES(?,?,?,?,?,?)", (token,session,CUSTOMER,order_id,reason,int(time.time())))
        return {"token":token,"order_id":order_id,"reason":reason,"day":order["day"]}

    def cancel(self, session, token):
        with self.db() as db:
            db.execute("UPDATE drafts SET state='cancelled' WHERE token=? AND session=? "
                       "AND customer=? AND state='pending'", (token,session,CUSTOMER))

    def confirm(self, session, token, *, confirmed=False):
        if confirmed is not True:
            raise ValueError("需由顧客按下確認送出。")
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            draft = db.execute("SELECT * FROM drafts WHERE token=? AND session=? AND customer=?",
                               (token,session,CUSTOMER)).fetchone()
            if not draft or draft["state"] == "cancelled":
                raise ValueError("草稿已取消或無法存取。")
            if draft["state"] == "submitted":
                return draft["ticket"]
            if int(time.time()) - draft["created"] >= TTL:
                raise ValueError("草稿已逾 15 分鐘，請重新查詢。")
            order_id = draft["order_id"]
            verified_order(order_id)
            existing = db.execute("SELECT ticket FROM tickets WHERE customer=? AND order_id=?",
                                  (CUSTOMER,order_id)).fetchone()
            if existing:
                ticket = existing["ticket"]
            else:
                ticket = "RT-" + uuid4().hex[:8].upper()
                db.execute("INSERT INTO tickets(ticket,customer,order_id,reason,created,token) "
                           "VALUES(?,?,?,?,?,?)", (ticket,CUSTOMER,order_id,draft["reason"],
                                                    int(time.time()),token))
            db.execute("UPDATE drafts SET state='submitted',ticket=? WHERE token=?", (ticket,token))
            return ticket
