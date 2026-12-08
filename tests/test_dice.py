import json
import unittest
from helpers import TempRoot, run
import dice


class DiceTests(unittest.TestCase):
    def test_parse_and_bounds(self):
        self.assertEqual(len(dice.parse("2d6+1d8+3")), 3)
        for bad in ("", "d", "0d6", "1d1", "101d6", "2d20kh3", "1d6+x"):
            with self.assertRaises(ValueError):
                dice.parse(bad)

    def test_double_dice(self):
        self.assertEqual(dice.double_dice("1d8+3"), "2d8+3")
        self.assertEqual(dice.double_dice("2d6+1d4-1"), "4d6+2d4-1")

    def test_ranges_and_keep(self):
        for _ in range(300):
            t, d, nat = dice.evaluate(dice.parse("2d20kh1+5"))
            self.assertTrue(6 <= t <= 25)
            self.assertEqual(max(d[0]["rolled"]), d[0]["kept"][0])

    def test_distribution_roughly_uniform(self):
        counts = [0] * 6
        for _ in range(6000):
            counts[dice.evaluate(dice.parse("1d6"))[0] - 1] += 1
        for c in counts:  # expected 1000 each; generous bounds keep the test stable
            self.assertTrue(820 < c < 1180, counts)

    def test_log_chain_tamper_detected(self):
        with TempRoot() as root:
            run("dice.py", "roll", "1d20+2", "--label", "a", root=root)
            run("dice.py", "roll", "1d6", "--label", "b", root=root)
            self.assertIn("OK 2", run("dice.py", "verify", root=root).stdout)
            log = root / "shared" / "rolllog.jsonl"
            lines = log.read_text().splitlines()
            e = json.loads(lines[0]); e["total"] += 1
            lines[0] = json.dumps(e, sort_keys=True)
            log.write_text("\n".join(lines) + "\n")
            r = run("dice.py", "verify", root=root, check=False)
            self.assertEqual(r.returncode, 1)

    def test_deleted_line_detected(self):
        with TempRoot() as root:
            for i in range(3):
                run("dice.py", "roll", "1d6", "--label", f"r{i}", root=root)
            log = root / "shared" / "rolllog.jsonl"
            lines = log.read_text().splitlines()
            log.write_text("\n".join([lines[0], lines[2]]) + "\n")
            self.assertEqual(run("dice.py", "verify", root=root, check=False).returncode, 1)

    def test_crit_and_single_damage_roll(self):
        with TempRoot() as root:
            run("dice.py", "paste", "1d20+5", "--results", "20", "--label", "attack", root=root)
            out = run("dice.py", "roll", "1d8+3", "--label", "dmg", "--for", "R-0001", root=root).stdout
            self.assertIn("2d8+3", out)
            self.assertIn("CRIT", out)
            r = run("dice.py", "roll", "1d8+3", "--label", "dmg", "--for", "R-0001", root=root, check=False)
            self.assertEqual(r.returncode, 2)  # the same damage piece cannot be re-rolled
            self.assertIn("re-roll", r.stderr)

    def test_paste_impossible_face_refused(self):
        with TempRoot() as root:
            r = run("dice.py", "paste", "1d6", "--results", "7", "--label", "x", root=root, check=False)
            self.assertEqual(r.returncode, 2)

    def test_label_required(self):
        with TempRoot() as root:
            with self.assertRaises(ValueError):
                dice.record(root, "1d6", "  ")


if __name__ == "__main__":
    unittest.main()
