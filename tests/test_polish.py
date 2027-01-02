import json
import unittest

from vpost import daily


class T(unittest.TestCase):
    data = {"title": "t", "scenes": [{"text": "A。", "yomi": "えー"}, {"text": "B。", "yomi": "びー"}], "facts": ["f"]}

    def test_ok(self):
        out = daily.polish(self.data, call=lambda p, m: json.dumps(
            {"scenes": [{"text": "Aだよ。", "yomi": "えーだよ"}, {"text": "Bです。", "yomi": "びーです"}]}))
        self.assertEqual(out["scenes"][0]["text"], "Aだよ。")
        self.assertEqual(out["scenes"][1]["yomi"], "びーです")
        self.assertEqual(out["facts"], ["f"])

    def test_count_mismatch_keeps_original(self):
        out = daily.polish(self.data, call=lambda p, m: json.dumps({"scenes": [{"text": "x"}]}))
        self.assertEqual(out, self.data)

    def test_error_keeps_original(self):
        def boom(p, m):
            raise RuntimeError("x")
        self.assertEqual(daily.polish(self.data, call=boom), self.data)

    def test_secret_rejected(self):
        out = daily.polish(self.data, call=lambda p, m: json.dumps(
            {"scenes": [{"text": "a@b.com"}, {"text": "ok"}]}))
        self.assertEqual(out, self.data)


if __name__ == "__main__":
    unittest.main()
