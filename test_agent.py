"""離線測試只替換模型選擇與 I/O，另外保存的實機紀錄使用 Ollama、MCP 和 Chroma。"""
import unittest
from unittest.mock import AsyncMock, Mock

from agent import MAX_STEPS, run_agent
from faq import Search
from orders import lookup


def choose_first(question, tools, observations):
    fn = tools[0]["function"]
    args = {k: spec["enum"][0] for k, spec in fn["parameters"]["properties"].items()}
    return {"name": fn["name"], "arguments": args}


class AgentTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        preview = Search("preview")
        self.deps = dict(planner=choose_first, lookup=AsyncMock(side_effect=lookup),
                         search=lambda query: preview.answer(query, "after"))

    async def test_return(self):
        result = await run_agent("訂單 A1001 可以退貨嗎？", **self.deps)
        self.assertEqual(result["status"], "ok")
        self.assertIn("仍在 14 天", result["answer"])
        self.assertIn("未送出", result["answer"])
        self.assertEqual([s["result"] for s in result["steps"]], ["已簽收", "RET-01", "RET-02"])

    async def test_expired_and_in_transit(self):
        for code, expected in [("A1002", "已超過"), ("A1004", "尚未簽收")]:
            result = await run_agent(f"{code} 可以退貨嗎？", **self.deps)
            self.assertIn(expected, result["answer"])

    async def test_privacy(self):
        for code in ("A1003", "A9999"):
            result = await run_agent(f"請查詢訂單 {code}", **self.deps)
            self.assertEqual(result["status"], "denied")
            self.assertEqual(result["answer"], "查無可存取的訂單。")

    async def test_no_id_and_multiple_ids(self):
        for question in ("我要退貨", "A1001 和 A1002 進度"):
            result = await run_agent(question, **self.deps)
            self.assertEqual(result["status"], "clarify")
        self.deps["lookup"].assert_not_awaited()

    async def test_reject_unrequested_order_and_writes(self):
        for action in ({"name":"get_order", "arguments":{"order_id":"A1002"}},
                       {"name":"create_return", "arguments":{"order_id":"A1001"}}):
            planner = Mock(return_value=action)
            self.deps["planner"] = planner
            result = await run_agent("查訂單 A1001", **self.deps)
            self.assertEqual(result["status"], "limit")
            self.assertEqual(planner.call_count, MAX_STEPS)
            self.assertEqual(len(result["steps"]), 6)
            self.deps["lookup"].assert_not_awaited()

    async def test_policy_only(self):
        result = await run_agent("一般商品簽收後幾天內能申請退貨？", **self.deps)
        self.assertIn("[RET-01]", result["answer"])
        self.deps["lookup"].assert_not_awaited()

    async def test_no_evidence(self):
        self.deps["search"] = lambda _: {"source":None}
        result = await run_agent("訂單 A1001 能退嗎？", **self.deps)
        self.assertEqual(result["status"], "unresolved")
        self.assertNotIn("仍在 14 天", result["answer"])
