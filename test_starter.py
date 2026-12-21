import unittest
from faq import CASES, POLICY, Search, read, expand
from orders import lookup

class StarterTests(unittest.TestCase):
    def test_cases(self):
        docs = {d["id"]:d["body"] for d in read(POLICY)}
        rows = read(CASES)
        self.assertEqual(len(rows),10)
        self.assertEqual(len({r["id"] for r in rows}),10)
        for row in rows:
            self.assertTrue(all(t in docs[row["source"]] for t in row["must"]))

    def test_privacy(self):
        self.assertEqual(lookup("A1003"),lookup("X0000"))
        self.assertNotIn("owner",lookup("A1001"))
        self.assertEqual(lookup("A1001")["day"],3)

    def test_synonyms(self):
        self.assertEqual(expand("刷退", "before"),"刷退")
        self.assertIn("信用卡退款",expand("刷退","after"))
        self.assertEqual(Search("preview").answer("退刷", "after")["source"],"PAY-01")

    def test_unknown(self):
        self.assertIsNone(Search("preview").answer("XYZ", "after")["source"])

if __name__ == "__main__":
    unittest.main()
