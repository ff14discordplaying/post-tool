import unittest
from datetime import datetime

from vpost import health, slots, youtube


class H(unittest.TestCase):
    def test_token_problem_is_reported_without_secrets(self):
        def access(c):
            if c == "suuji":
                raise youtube.YouTubeError("suuji は YouTube にサインインしていません。SECRET-TOKEN-XYZ")
        out = health.check_tokens(["meigen", "suuji"], access=access)
        self.assertEqual(len(out), 1)
        self.assertIn("suuji", out[0])
        self.assertIn("yt-auth suuji", out[0])
        self.assertNotIn("SECRET-TOKEN-XYZ", out[0])   # 公開の場所に出るので、元の文は載せない

    def test_claude_problem(self):
        def boom(p, m):
            raise RuntimeError("401 Invalid bearer token")
        out = health.check_claude(call=boom)
        self.assertEqual(len(out), 1)
        self.assertNotIn("401", out[0])
        self.assertEqual(health.check_claude(call=lambda p, m: "{}"), [])

    def test_near_open_slot_is_flagged(self):
        ch = {"id": "x", "schedule": {"am": "07:00"}}
        now = datetime(2027, 1, 3, 3, 0, tzinfo=slots.JST)   # 7:00 まで4時間
        out = health.check_slots(["x"], now=now, load=lambda c: ch)
        self.assertEqual(len(out), 1)
        self.assertIn("2027-01-03-am", out[0])

    def test_failures_and_render(self):
        self.assertEqual(health.check_failures(1), [])
        self.assertEqual(len(health.check_failures(5)), 1)
        self.assertTrue(health.render(["a"]).startswith("- "))
        self.assertFalse(health.render([]).startswith("- "))


if __name__ == "__main__":
    unittest.main()
