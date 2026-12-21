"""讀取同一批正式評估與示範軌跡，避免把保存的紀錄當成即時呼叫。"""
import json
import hashlib
from pathlib import Path
from faq import POLICY, CASES, evaluate

EVIDENCE = Path(__file__).resolve().parent / "docs" / "evidence"


def read_evidence(name):
    return json.loads((EVIDENCE / name).read_text(encoding="utf-8"))


def comparison(before, after):
    if before["version"] != "before" or after["version"] != "after":
        raise ValueError("兩份評估的版本不符。")
    expected = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in (CASES, POLICY)}
    if not (before["data_sha256"] == after["data_sha256"] == expected):
        raise ValueError("政策或題庫版本不一致，請重新執行評估。")
    if not (before["backend"] == after["backend"] == "chroma" and before["method"] == after["method"]):
        raise ValueError("請以相同的 Chroma 評估方法重測。")
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    for report in (before, after):
        rows = report["rows"]
        if not (len(cases) == len(rows) == report["total"] == 10):
            raise ValueError("題數不一致。")
        for row, case in zip(rows, cases):
            passed = row["source"] == case["source"] and all(w in row["answer"] for w in case["must"])
            if (row["id"],row["question"],row["expected_source"],row["pass"]) != (
                    case["id"],case["question"],case["source"],passed):
                raise ValueError("逐題內容或判分與題庫不一致。")
        if report["correct"] != sum(row["pass"] for row in rows):
            raise ValueError("通過題數與報告不一致。")
    return before, after


def saved_reports():
    return comparison(read_evidence("before.json"), read_evidence("after.json"))


def recheck(engine):
    return comparison(evaluate(engine, "before"), evaluate(engine, "after"))


def describe_step(step):
    tool = step["tool"]
    via = step.get("via", "")
    result = step["result"]
    if tool == "get_order":
        label = "查詢訂單"
        arg = step.get("order_id", "")
    elif tool == "search_policy":
        arg = step.get("topic", "原始問題")
        label = {"期限": "檢索退貨期限", "條件": "檢索商品條件"}.get(arg, "檢索商店政策")
    else:
        label, arg = "未執行工具", ""
    ok = (tool == "get_order" and result in ("已簽收", "配送中") or
          tool == "search_policy" and "-" in result and result[-2:].isdigit())
    return label, arg, via, ok
