import unittest

from vpost import longform


class V(unittest.TestCase):
    allowed = "1985年に氷雪節がスタート。1月5日が開幕。 facts: 1985年 第1回"

    def test_timeline_ok(self):
        v = {"type": "timeline", "items": [["1985", "氷雪節が始まる"], ["2000", "世界的に有名に"]]}
        self.assertIsNone(longform.visual_chart(v, "t", self.allowed))   # 2000 は、文にも事実にもない数字

    def test_timeline_with_known_numbers(self):
        v = {"type": "timeline", "items": [["1985", "氷雪節が始まる"], ["1月5日", "開幕"]]}
        c = longform.visual_chart(v, "t", self.allowed + " 5日")
        self.assertEqual(c["type"], "timeline")
        self.assertEqual(len(c["items"]), 2)

    def test_stat_and_card(self):
        self.assertEqual(longform.visual_chart({"type": "stat", "value": "1985", "label": "開始の年"}, "t", self.allowed)["type"], "number")
        self.assertIsNone(longform.visual_chart({"type": "stat", "value": "9999", "label": "でたらめ"}, "t", self.allowed))
        self.assertEqual(longform.visual_chart({"type": "card", "value": "氷の城"}, "t", self.allowed)["type"], "card")

    def test_bad_input(self):
        self.assertIsNone(longform.visual_chart(None, "t", ""))
        self.assertIsNone(longform.visual_chart({"type": "list", "items": [["", "1つだけ"]]}, "t", ""))
        self.assertIsNone(longform.visual_chart({"type": "???"}, "t", ""))


if __name__ == "__main__":
    unittest.main()
