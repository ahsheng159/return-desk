"""ReturnDesk 唯讀客服。由 Ollama 提議工具，後端驗證後才執行。"""
import argparse
import asyncio
import json
import os
import re
import time
from functools import lru_cache
from pathlib import Path
from urllib import request, error

from faq import Search
from order_client import get_order
from returns import eligible, WINDOW

MODEL = "qwen2.5:3b"
MAX_STEPS = 6
ID = re.compile(r"(?<![A-Z0-9])A[0-9]{4}(?![A-Z0-9])", re.I)
RULES = {"期限": ("一般商品退貨期限", "RET-01"),
         "條件": ("一般商品退貨條件", "RET-02")}


def schema(name, description, key, choices):
    return {"type": "function", "function": {
        "name": name, "description": description, "parameters": {
            "type": "object", "properties": {key: {"type": "string", "enum": choices}},
            "required": [key], "additionalProperties": False}}}


def decide(question, tools, observations):
    """回傳一個工具請求。不得把未驗證的模型文字直接當作查詢結果。"""
    host = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
    body = {
        "model": MODEL, "stream": False, "tools": tools,
        "options": {"temperature": 0, "num_predict": 128},
        "messages": [
            {"role": "system", "content": (
                "你是電商客服。只呼叫一個可用工具，不需要寫回答。"
                "有訂單號碼時優先 get_order。已查訂單後，依缺少的資訊查政策。"
                "參數值必須來自工具指定的選項。不要捏造訂單，不得執行寫入。")},
            {"role": "user", "content": question},
        ],
    }
    if len(tools) == 1 and tools[0]["function"]["name"] == "search_policy":
        task = tools[0]["function"]["description"]
        body["messages"][1]["content"] = (
            f"顧客提問：{question}\n已知資料：{json.dumps(observations, ensure_ascii=False)}\n"
            f"目前還缺本店政策。請呼叫 search_policy，{task}不要回答其他內容。")
    req = request.Request(host + "/api/chat", data=json.dumps(body).encode(),
                          headers={"Content-Type": "application/json"})
    with request.urlopen(req, timeout=60) as response:
        reply = json.load(response)
    calls = reply.get("message", {}).get("tool_calls") or []
    if not calls or reply.get("done_reason") == "length":
        return {}
    return calls[0].get("function", {})


@lru_cache(maxsize=1)
def knowledge():
    return Search("chroma")


def search_policy(query):
    return knowledge().answer(query, "after")


def summarize(order, policies, personal_return):
    lines = []
    if order:
        day = order["day"]
        status = f"簽收第 {day} 天" if day is not None else order["status"]
        lines.append(f"訂單 {order['order_id']} 目前為{status}。")
        if personal_return:
            if order["status"] != "已簽收" or day is None:
                lines.append("商品尚未簽收，請於簽收後再確認退貨資格。")
            elif eligible(order):
                lines.append(f"仍在 {WINDOW} 天申請期限內。請確認商品未使用，且配件與包裝完整。")
            else:
                lines.append("已超過本店 14 天申請期限，請聯絡人工客服。")
            lines.append("本次查詢未送出退貨申請。")
    lines.extend(f"[{r['source']}] {r['answer']}" for r in policies.values())
    return "\n".join(lines)


async def run_agent(question, *, planner=decide, lookup=get_order, search=search_policy,
                    progress=None):
    """一次任務最多 6 次決策。工具傳回的事實決定回覆，沒有任何寫入工具。"""
    trace, observations, policies = [], [], {}
    order = None
    personal_return = False
    def finish(answer, status):
        response = {"model": MODEL, "status": status, "steps": trace, "answer": answer}
        if status == "ok" and order and personal_return and eligible(order):
            response["return_order"] = order["order_id"]
        return response

    question = question.strip()
    ids = set(ID.findall(question.upper()))
    if not question or len(question) > 500 or len(ids) > 1:
        return finish("請簡短描述一個問題，每次最多查一筆訂單。", "clarify")
    order_id = next(iter(ids), None)
    if not order_id and re.search(r"查.*訂單|我的訂單|我要退貨|我想退貨|幫我退貨|我的包裹", question):
        return finish("請提供要查詢的訂單編號，例如 A1001。", "clarify")
    personal_return = bool(order_id and re.search("退貨|退回|能退|可以退|可退|退掉", question)
                           and not re.search("運費|瑕疵|進度|退款|發票|取消", question))
    if personal_return:
        topics = list(RULES)
    elif order_id and not re.search("政策|退貨|退款|退刷|運費|發票|取消|修改|更改|瑕疵", question):
        topics = []
    else:
        topics = ["原始問題"]

    for step in range(1, MAX_STEPS+1):
        tools = []
        if order_id and not order:
            tools.append(schema("get_order", "用顧客的訂單編號查詢配送與簽收天數。",
                                "order_id", [order_id]))
        pending = [t for t in topics if t not in policies]
        if pending:
            # 查詢文字由後端綁定，避免小模型改寫顧客原意或捏造政策 ID。
            topic = pending[0]
            tools.append({"type": "function", "function": {
                "name": "search_policy",
                "description": f"查詢{RULES[topic][0] if topic in RULES else '顧客原問題適用的政策'}，不接受參數。",
                "parameters": {"type": "object", "properties": {}, "required": []}}})
        start = time.monotonic()
        event = {"step": step, "tool": "未執行"}
        try:
            action = await asyncio.to_thread(planner, question, tools, observations)
            name, args = action.get("name"), action.get("arguments")
            if (name == "get_order" and order_id and not order
                    and args == {"order_id": order_id}):
                event.update(tool="get_order", via="MCP", order_id=order_id)
                result = await asyncio.wait_for(lookup(order_id), timeout=30)
                if "error" in result or result.get("order_id") != order_id:
                    event["result"] = "拒絕或查無資料"
                    return finish("查無可存取的訂單。", "denied")
                order = result
                event["result"] = order["status"]
                event["returned"] = {k: order[k] for k in ("status", "day", "product") if k in order}
                observations.append({"訂單狀態": order["status"], "簽收天數": order["day"]})
            elif name == "search_policy" and pending and args == {}:
                query, expected = RULES.get(topic, (question, None))
                event.update(tool="search_policy", via="Chroma", topic=topic)
                result = await asyncio.to_thread(search, query)
                if not result.get("source") or (expected and result["source"] != expected):
                    event["result"] = "無適用條款"
                    return finish("找不到適用條款，請聯絡人工客服。", "unresolved")
                policies[topic] = result
                event["result"] = result["source"]
                event["returned"] = {"source": result["source"], "text": result["answer"]}
                observations.append({"已查政策": topic, "來源": result["source"]})
            else:
                event["result"] = "工具或參數不符合白名單，未執行"
                observations.append("請只選一個尚未使用的工具，參數必須符合 enum 選項。")
                continue
            if (not order_id or order) and all(t in policies for t in topics):
                return finish(summarize(order, policies, personal_return), "ok")
        except (error.URLError, TimeoutError, ConnectionError, OSError) as exc:
            event["result"] = type(exc).__name__
            if event["tool"] == "未執行":
                return finish("無法取得模型回覆，請確認 Ollama 已啟動且已下載 qwen2.5:3b。", "error")
            return finish("查詢工具逾時或連線失敗，請稍後再試。", "error")
        except Exception as exc:
            event["result"] = type(exc).__name__
            return finish("工具執行失敗，無法確認結果，請聯絡人工客服。", "error")
        finally:
            event["seconds"] = round(time.monotonic()-start, 2)
            trace.append(event)
            if progress:
                progress(event)
    return finish("已達 6 步上限，停止查詢，請聯絡人工客服。", "limit")


def show_step(event):
    print(f"[{event['step']}/{MAX_STEPS}] {event['tool']} {event.get('via','')} "
          f"→ {event['result']}（{event['seconds']} 秒）", flush=True)


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", nargs="?")
    parser.add_argument("--trace", type=Path, help="選填，將示範訂單的執行結果存為 JSON")
    args = parser.parse_args()
    question = args.question or input("請輸入客服問題：")
    result = await run_agent(question, progress=show_step)
    print("\n客服回覆\n" + result["answer"])
    if args.trace:
        args.trace.parent.mkdir(parents=True, exist_ok=True)
        with args.trace.open("x", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print("已儲存紀錄", args.trace)


if __name__ == "__main__":
    asyncio.run(main())
