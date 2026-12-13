"""Default timezone is UTC; a player-set zone still wins."""
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import BASE  # noqa: E402,F401
import cb_common  # noqa: E402


class TimezoneDefault(unittest.TestCase):
    def test_default_is_utc(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(cb_common.settings(d)["timezone"], "UTC")
            self.assertEqual(datetime.fromisoformat(cb_common.now_iso(d)).utcoffset().total_seconds(), 0)
            self.assertEqual(datetime.fromisoformat(cb_common.now_iso()).utcoffset().total_seconds(), 0)

    def test_player_zone_still_works(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "settings.json").write_text('{"timezone": "Asia/Tokyo"}')
            self.assertEqual(cb_common.settings(d)["timezone"], "Asia/Tokyo")
            self.assertTrue(cb_common.now_iso(d).endswith("+09:00"))
            self.assertTrue(cb_common.now_iso(tz="Asia/Tokyo").endswith("+09:00"))


if __name__ == "__main__":
    unittest.main()

