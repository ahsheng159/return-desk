"""示範頁使用已保存的真實證據，測試以獨立 SQLite 隔離。"""
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import AsyncMock, patch
import os

from streamlit.testing.v1 import AppTest
import agent
from faq import Search
from orders import lookup
from test_agent import choose_first
from presentation import comparison, saved_reports, describe_step
from returns import ReturnStore


class PresentationTests(TestCase):
    def test_evaluation_evidence(self):
        before, after = saved_reports()
        changed = [a["id"] for a, b in zip(before["rows"], after["rows"])
                   if a["pass"] != b["pass"]]
        self.assertEqual(changed, ["Q05"])
        self.assertEqual([before["correct"], after["correct"]], [9,10])
        before["data_sha256"]["cases.json"] = "unrelated"
        with self.assertRaises(ValueError):
            comparison(before, after)

    def test_denied_is_not_marked_successful(self):
        self.assertFalse(describe_step({"tool":"get_order", "result":"拒絕或查無資料"})[-1])
        self.assertFalse(describe_step({"tool":"未執行", "result":"未執行"})[-1])

    def test_extra_order_buttons_and_return_form(self):
        preview = Search("preview")
        offline = partial(agent.run_agent, planner=choose_first, lookup=AsyncMock(side_effect=lookup),
                          search=lambda q: preview.answer(q, "after"))
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {"RETURNDESK_DB":str(Path(tmp)/"test.db")}), \
                patch.object(agent, "run_agent", offline):
            app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=30).run()
            for oid, day in [("A1005", 1), ("A1006", 7), ("A1007", 14),
                             ("A1008", 15), ("A1009", 13), ("A1010", None)]:
                with self.subTest(order=oid):
                    button = app.button(key=oid)
                    status = f"簽收第 {day} 天" if day else "配送中"
                    self.assertIn(status, button.label)
                    button.click().run()
                    self.assertFalse(app.exception)
                    result = app.session_state["messages"][-1]
                    self.assertIn(oid, result["answer"])
                    self.assertIn(status, result["answer"])
                    in_window = day is not None and day <= 14
                    self.assertEqual(result.get("return_order"), oid if in_window else None)
                    self.assertEqual(bool(app.selectbox), in_window)
                    next(b for b in app.button if b.label == "新對話").click().run()
            self.assertEqual(ReturnStore().list_tickets(), [])

    def test_presentation_rounds_keep_normal_tickets_separate(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {"RETURNDESK_DB":str(Path(tmp)/"test.db")}):
            main = ReturnStore()
            token = main.prepare("baseline", "A1001", "尺寸不合", unused=True, complete=True)["token"]
            existing = main.confirm("baseline", token, confirmed=True)
            at = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=30).run()
            at.button(key="demo").click().run()
            self.assertFalse(at.exception)
            self.assertEqual(at.session_state["lab_round"], 1)
            demo_path = Path(at.session_state["lab"].name)
            demo_db = ReturnStore(demo_path/"round-1.db")
            self.assertEqual(demo_db.list_tickets(), [])
            token = demo_db.prepare("demo", "A1001", "尺寸不合", unused=True, complete=True)["token"]
            demo_db.confirm("demo", token, confirmed=True)
            at.button(key="tab_eval").click().run()
            self.assertFalse(at.exception)
            self.assertEqual(at.selectbox(key="compareq").value,"Q05")
            at.button(key="tab_history").click().run()
            self.assertTrue(any("待人工審核" in m.value for m in at.markdown))
            at.button(key="replay").click().run()
            self.assertEqual(at.session_state["lab_round"], 2)
            self.assertEqual(ReturnStore(demo_path/"round-2.db").list_tickets(), [])
            at.button(key="demo").click().run()
            self.assertIsNone(at.session_state["lab"])
            self.assertEqual(main.list_tickets()[0]["ticket"], existing)
            self.assertFalse(at.exception)
