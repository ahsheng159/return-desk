"""本機 Ollama 快速測試。只檢查模型的工具請求，不會真的查單或寫入資料。"""
import argparse
import json
import re
import time
from urllib import error, request


ORDER_TOOL = {
    "type": "function",
    "function": {
        "name": "get_order",
        "description": "查詢顧客提供的訂單編號目前的配送狀態。",
        "parameters": {
            "type": "object",
            "properties": {"order_id": {"type": "string", "description": "訂單編號"}},
            "required": ["order_id"],
        },
    },
}


def chat(model, system, question, use_tool=False):
    body = {
        "model": model,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": question}],
        "stream": False,
        "options": {"num_predict": 96 if use_tool else 64, "temperature": 0},
    }
    if model.startswith("qwen3:"):
        body["think"] = False
    if use_tool:
        body["tools"] = [ORDER_TOOL]
    req = request.Request("http://127.0.0.1:11434/api/chat",
                          data=json.dumps(body).encode("utf-8"),
                          headers={"Content-Type": "application/json"})
    start = time.monotonic()
    with request.urlopen(req, timeout=60) as response:
        result = json.load(response)
    print(f"耗時 {time.monotonic()-start:.1f} 秒，停止原因 {result.get('done_reason', '未知')}")
    return result


def check(model):
    print(f"1/2 測試 {model} 的客服短答，首次載入可能較慢。", flush=True)
    reply = chat(model, "你是示範商店客服。一般商品簽收後 14 天內可申請退貨。"
                 "只按本店規定，用繁體中文一句話回答，不超過 40 字。",
                 "一般商品簽收第 3 天，還在退貨申請期限內嗎？")
    answer = reply["message"].get("content", "").strip()
    if reply.get("done_reason") == "length":
        print("短答未通過，模型用完 64 個 token。")
    elif not answer or len(answer) > 40 or re.search(r"首先|用户|用戶問|<think>|分析", answer):
        print("短答未通過，模型未提供符合格式的短答。")
    else:
        print("客服回答：", answer)
        print("請核對語意是否為「第 3 天仍在 14 天期限內」。")

    print("2/2 測試是否會要求查單，這一步不會執行工具。", flush=True)
    result = chat(model, "查詢配送狀態時必須使用提供的工具，不得猜測狀態。",
                  "請查詢訂單 A1001 的配送狀態。", use_tool=True)
    calls = result["message"].get("tool_calls") or []
    fn = calls[0].get("function", {}) if len(calls) == 1 else {}
    if (result.get("done_reason") != "length" and fn.get("name") == "get_order"
            and fn.get("arguments") == {"order_id": "A1001"}):
        print("工具選擇通過：get_order(order_id='A1001')")
    else:
        print("工具選擇未通過，沒有收到正確且完整的查單請求。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="qwen2.5:3b", choices=["qwen2.5:3b", "qwen3:4b"])
    args = parser.parse_args()
    try:
        check(args.model)
    except error.HTTPError as exc:
        if exc.code == 404:
            raise SystemExit(f"找不到模型，請先執行 ollama pull {args.model}") from None
        raise SystemExit(f"Ollama 回傳 HTTP {exc.code}，{exc.read().decode('utf-8', 'replace')[:200]}") from None
    except (TimeoutError, error.URLError, ConnectionError):
        raise SystemExit("連線失敗或等候超過 60 秒，請確認 Ollama 已開啟。") from None
