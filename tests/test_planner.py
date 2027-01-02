import unittest
from datetime import datetime

from vpost import planner, slots


def jst(y, mo, d, h, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=slots.JST)


class P(unittest.TestCase):
    ch = {"id": "x"}

    def test_open_slots_order_and_window(self):
        out = planner.open_slots(self.ch, now=jst(2027, 1, 2, 22, 0), done=lambda k: False)
        self.assertEqual([k for _, k, _ in out], ["2027-01-03-am", "2027-01-03-pm"])   # 30時間先まで。夜20:00は翌日

    def test_done_slots_are_skipped(self):
        out = planner.open_slots(self.ch, now=jst(2027, 1, 2, 22, 0), done=lambda k: k.endswith("-am"))
        self.assertEqual([n for n, _, _ in out], ["pm"])

    def test_too_close_slot_is_skipped(self):
        out = planner.open_slots(self.ch, now=jst(2027, 1, 3, 6, 50), done=lambda k: False)   # 7:00 まで10分
        self.assertNotIn("2027-01-03-am", [k for _, k, _ in out])

    def test_custom_schedule(self):
        ch = {"id": "x", "schedule": {"short": "12:30", "long": "19:00"}}
        out = planner.open_slots(ch, now=jst(2027, 1, 2, 23, 0), done=lambda k: False)
        self.assertEqual([n for n, _, _ in out], ["short", "long"])

    def test_utc_z(self):
        self.assertEqual(planner.utc_z(jst(2027, 1, 3, 7, 0)), "2027-01-02T22:00:00.000Z")

    def test_build_meta_schedules_private_with_publish_at(self):
        from vpost import youtube
        m = youtube.build_meta({"title": "t", "text": "x"}, "public", [], "", publish_at="2027-01-02T22:00:00.000Z")
        self.assertEqual(m["status"]["privacyStatus"], "private")
        self.assertEqual(m["status"]["publishAt"], "2027-01-02T22:00:00.000Z")


if __name__ == "__main__":
    unittest.main()
