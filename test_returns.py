"""獨立暫存資料庫，測試結束不會留下示範工單。"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from returns import ReturnStore, eligible, TTL
from orders import lookup


class ReturnTests(TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.db = ReturnStore(Path(root.name) / "test.db")

    def prepare(self, sid="local", oid="A1001", unused=True, complete=True):
        return self.db.prepare(sid, oid, "尺寸不合", unused=unused, complete=complete)["token"]

    def test_cancel_invalidates_token(self):
        token = self.prepare()
        self.assertEqual(self.db.list_tickets(), [])
        self.db.cancel("local", token)
        with self.assertRaises(ValueError):
            self.db.confirm("local", token, confirmed=True)
        self.assertEqual(self.db.list_tickets(), [])

    def test_requires_confirmation_and_same_session(self):
        token = self.prepare()
        with self.assertRaises(ValueError):
            self.db.confirm("local", token)
        with self.assertRaises(ValueError):
            self.db.confirm("another", token, confirmed=True)
        self.assertEqual(self.db.list_tickets(), [])

    def test_duplicate_confirm_and_restart(self):
        token = self.prepare()
        with ThreadPoolExecutor(max_workers=2) as pool:
            ids = list(pool.map(lambda _: self.db.confirm("local", token, confirmed=True), [1,2]))
        second = self.prepare("other")
        self.assertEqual(ids[0], ids[1])
        self.assertEqual(self.db.confirm("other", second, confirmed=True), ids[0])
        rows = ReturnStore(self.db.path).list_tickets()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "待人工審核")
        self.assertEqual(rows[0]["ticket"], ids[0])

    def test_boundaries_and_exclusions(self):
        for day in [0,1,14,15]:
            self.assertEqual(eligible(dict(lookup("A1001"), day=day)), day in (1,14))
        for oid in ["A1002","A1003","A1004","A9999"]:
            with self.assertRaises(ValueError):
                self.prepare(oid=oid)
        for key in ["unused","complete"]:
            with self.assertRaises(ValueError):
                self.prepare(**{key:False})

    def test_revalidate_and_expire(self):
        token = self.prepare()
        with patch("returns.lookup", return_value={"error":"不可存取"}):
            with self.assertRaises(ValueError):
                self.db.confirm("local", token, confirmed=True)
        import time
        with patch("returns.time.time", return_value=time.time()+TTL+1):
            with self.assertRaises(ValueError):
                self.db.confirm("local", token, confirmed=True)
        self.assertEqual(self.db.list_tickets(), [])

    def test_replace_draft(self):
        old = self.prepare()
        self.prepare()
        with self.assertRaises(ValueError):
            self.db.confirm("local", old, confirmed=True)
