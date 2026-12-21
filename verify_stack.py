"""驗證 MCP、Chroma、Streamlit 人工確認與 SQLite，隔離測試資料。"""
import argparse
import asyncio
from contextlib import nullcontext
from functools import partial
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

import agent
from faq import Search, evaluate
from order_client import smoke_test
from returns import ReturnStore
from test_agent import choose_first


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def verify(live):
    with TemporaryDirectory(prefix="returndesk-") as folder:
        os.environ["RETURNDESK_DB"] = str(Path(folder) / "check.db")
        # Chroma 在 Windows 可能持有 SQLite 檔案至行程結束，使用獨立資料夾。
        os.environ["RETURNDESK_CHROMA"] = str(Path("runtime/verify-chroma").resolve())
        asyncio.run(smoke_test())
        engine = Search("chroma")
        before, after = [evaluate(engine, v) for v in ("before", "after")]
        require(before["data_sha256"] == after["data_sha256"], "兩批資料有異動")
        require(before["total"] == after["total"] == 10, "應為相同 10 題")
        require(after["correct"] == 10 and after["correct"] >= before["correct"], "FAQ 回歸")
        print(f"Chroma OK: {before['correct']}/10 -> {after['correct']}/10", flush=True)
        store = ReturnStore()
        # CI 僅替換模型決策。stdio 子程序、向量查詢和 SQLite 交易都實際執行。
        planner = nullcontext() if live else patch.object(
            agent, "run_agent", partial(agent.run_agent, planner=choose_first))
        with planner:
            app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=180).run()
            require(not app.exception, f"網頁啟動失敗 {app.exception}")
            app.button(key="A1001").click().run()
            require(not app.exception, f"查詢失敗 {app.exception}")
            result = app.session_state["messages"][-1]
            require(result.get("return_order") == "A1001", result["answer"])
            require({"已簽收", "RET-01", "RET-02"} <= {e["result"] for e in result["steps"]},
                    "未取得預期訂單與政策")
            def button(name):
                return next(btn for btn in app.button if btn.label == name)
            def fill_form():
                require(button("查看申請摘要").disabled, "需先確認商品狀態")
                app.selectbox[0].select("尺寸不合").run()
                app.checkbox[0].check().run()
                app.checkbox[1].check().run()
                button("查看申請摘要").click().run()
            fill_form()
            counts = [len(store.list_tickets())]
            button("取消申請").click().run()
            counts.append(len(store.list_tickets()))
            button("重新填寫申請").click().run()
            fill_form()
            token = app.session_state["draft"]["token"]
            button("確認送出").click().run()
            counts.append(len(store.list_tickets()))
            ticket = store.confirm(app.session_state["sid"], token, confirmed=True)
            counts.append(len(store.list_tickets()))
            require(counts == [0, 0, 1, 1], f"工單數量錯誤 {counts}")
            button("我的申請").click().run()
            require(any(ticket in item.value for item in app.markdown), "查無剛建立的工單")
            require(not app.exception, "網頁發生錯誤")
            report = {"planner":agent.MODEL if live else "test double",
                      "mcp":True, "chroma":[before["correct"],after["correct"]],
                      "streamlit":True, "ticket_counts":counts, "history":True}
            print(json.dumps(report, ensure_ascii=False))
            return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="用真實 Ollama 模型執行")
    verify(parser.parse_args().live)
