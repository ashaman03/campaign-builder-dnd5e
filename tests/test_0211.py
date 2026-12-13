"""0.2.11: N13, the owner (2026-12-12 3:09 PM AZ): "No double stack same bonus for bosses".
Sample party only (Bram, Nessa, Cassian, Ivo)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import BASE, CONTENT, TempRoot, init_party, run  # noqa: E402
import difficulty  # noqa: E402
import interview  # noqa: E402
from cb_common import read_json  # noqa: E402

TYPES = ["temp_hp", "ac_2", "resistance", "extra_action", "minion", "heal"]


def ids(**kw):
    return [p["id"] for p in difficulty.powerup_options(**kw)]


def camp(root, tier=None):
    run("plan_cards.py", "install", "--source", CONTENT, root=root)
    ans = {"party": "Bram, Nessa, Cassian, Ivo (sample party)"}
    if tier:
        ans["difficulty_tier"] = tier
    interview.record(root, "standard", ans)
    init_party(root)


def bf(root):
    return read_json(root / "shared" / "state.json")["boss_fights"]["FIGHT_03_A"]


class NoDoubleStackTests(unittest.TestCase):
    def test_every_type_once(self):
        for t in TYPES:
            self.assertNotIn(t, ids(fired=(t,)), t)
            self.assertEqual(len(ids(fired=(t,))), len(TYPES) - 1, t)
        self.assertEqual(ids(fired=tuple(TYPES)), [])

    def test_hp_floor_rules_out_heal_only(self):
        got = ids(fired=("hp_floor",))
        self.assertNotIn("heal", got)
        self.assertEqual(sorted(got), sorted(t for t in TYPES if t != "heal"))

    def _run_forced(self, root, stages):
        run("campaign.py", "boss-stage", "FIGHT_03_A", "1", "--card", "03", "--boss-hp", "136", root=root)
        outs = []
        for st, hp, forced in stages:
            args = ["boss-stage", "FIGHT_03_A", str(st), "--boss-hp", str(hp), "--rounds", "1"]
            if forced:
                args += ["--forced", str(forced)]
            outs.append(run("campaign.py", *args, root=root).stdout)
        return outs

    def test_cli_no_repeat_across_stages(self):
        with TempRoot() as root:
            camp(root)
            # stage 2 picks option 2 of the full table (ac_2); stage 3 forces option 2 of what is left, which must not be ac_2
            self._run_forced(root, [(2, 100, 2), (3, 60, 2)])
            picks = [p["id"] for p in bf(root)["powerups"] if p["id"] != "hp_floor"]
            self.assertGreaterEqual(len(picks), 1)
            self.assertEqual(len(picks), len(set(picks)), picks)

    def test_cli_no_heal_after_hp_floor(self):
        with TempRoot() as root:
            camp(root)
            run("campaign.py", "boss-stage", "FIGHT_03_A", "1", "--card", "03", "--boss-hp", "136", root=root)
            # 0.2.12 (owner): the top-up heal fires only when the party is smashing the boss, so the party stays healthy here
            # a smashing party: a thin boss gets the floor heal (0.2.12: only when smashing)
            run("campaign.py", "boss-stage", "FIGHT_03_A", "2", "--boss-hp", "50", "--rounds", "1", root=root)
            got = [p["id"] for p in bf(root)["powerups"]]
            self.assertIn("hp_floor", got, got)
            # heal the party so it is smashing, then force every option in turn: "heal" must never be offered
            opts = ids(fired=tuple(got))
            self.assertNotIn("heal", opts)
            run("campaign.py", "boss-stage", "FIGHT_03_A", "3", "--boss-hp", "40", "--rounds", "1", "--forced", str(len(opts)), root=root)
            picks = [p["id"] for p in bf(root)["powerups"] if p["id"] != "hp_floor"]
            self.assertNotIn("heal", picks)

    def test_hp_floor_may_fire_again(self):
        with TempRoot() as root:
            camp(root)
            run("campaign.py", "boss-stage", "FIGHT_03_A", "1", "--card", "03", "--boss-hp", "136", root=root)
            # 0.2.12 (owner): the top-up heal fires only when the party is smashing the boss, so the party stays healthy here
            run("campaign.py", "boss-stage", "FIGHT_03_A", "2", "--boss-hp", "50", "--rounds", "1", root=root)
            run("campaign.py", "boss-stage", "FIGHT_03_A", "3", "--boss-hp", "5", "--rounds", "1", root=root)
            self.assertEqual([p["id"] for p in bf(root)["powerups"]].count("hp_floor"), 2, bf(root)["powerups"])

    def test_note_when_no_unused_type_fits(self):
        import json
        with TempRoot() as root:
            camp(root)
            run("campaign.py", "boss-stage", "FIGHT_03_A", "1", "--card", "03", "--boss-hp", "136", root=root)
            sp = root / "shared" / "state.json"; st = json.loads(sp.read_text())
            st["boss_fights"]["FIGHT_03_A"]["powerups"] = [{"stage": 1, "id": t, "text": t, "roll": None, "xp": 0} for t in TYPES]
            sp.write_text(json.dumps(st))
            out = run("campaign.py", "boss-stage", "FIGHT_03_A", "2", "--boss-hp", "100", "--rounds", "1", root=root).stdout
            self.assertIn("every boost type it could use has already fired", out)
            self.assertIn("No power-up fires", out)
            self.assertEqual(len(bf(root)["powerups"]), len(TYPES))

    def test_supply_sentence(self):
        t = (BASE / "supplies/dm-ondemand/CB-DM-BOSS-STAGES.md").read_text()
        self.assertIn("No boost type is picked twice in one fight", t)
        self.assertNotIn("temp HP and resistance never twice", t)

    def test_limits_and_version(self):
        self.assertLessEqual(len((BASE / "builder/INSTRUCTIONS.md").read_text()), 4000)
        self.assertIn("v0.2.12", (BASE / "builder/INSTRUCTIONS.md").read_text())
        self.assertLessEqual(sum(p.stat().st_size for p in (BASE / "supplies/dm-all").glob("*.md")), 16000)


if __name__ == "__main__":
    unittest.main()
