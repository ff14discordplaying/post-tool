import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from vpost import config, slots


class S(unittest.TestCase):
    def test_mark_and_done(self):
        with mock.patch.object(config, "STATE_DIR", Path(tempfile.mkdtemp()) / "_channels"):
            key = slots.key_for("pm", date(2027, 1, 2))
            self.assertEqual(key, "2027-01-02-pm")
            self.assertFalse(slots.is_done("x", key))
            slots.mark("x", key, "vid1")
            self.assertTrue(slots.is_done("x", key))
            self.assertFalse(slots.is_done("x", slots.key_for("", date(2027, 1, 2))))   # 朝は別の枠
            self.assertEqual(slots.key_for("", date(2027, 1, 2)), "2027-01-02-am")

    def test_old_records_are_dropped(self):
        with mock.patch.object(config, "STATE_DIR", Path(tempfile.mkdtemp()) / "_channels"):
            for i in range(130):
                slots.mark("x", f"2027-01-01-{i:03d}", "v")
            self.assertLessEqual(len(slots.load("x")), 120)

    def test_jst_is_nine_hours_ahead(self):
        self.assertEqual(slots.jst_now().utcoffset().total_seconds(), 9 * 3600)


if __name__ == "__main__":
    unittest.main()
