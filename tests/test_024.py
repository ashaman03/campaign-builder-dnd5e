"""Supplies 0.2.4: opening hook, combat mode (interview fight_pacing), fights per card from story_fight_ratio,
campaign ending (epilogue + keep going / new campaign)."""
import json
import shutil
import unittest
from pathlib import Path

from helpers import BASE, CONTENT, TempRoot, run  # noqa
import combat_mode  # noqa
import hook_check  # noqa
import interview  # noqa
import lifecycle  # noqa
import plan_cards  # noqa
import qa_run  # noqa


def make_campaign(root, ratio=None, pacing=None):
    run("plan_cards.py", "install", "--source", CONTENT, "--level", "5", root=root)
    ans = {"party": "Bram, Nessa, Cassian, Ivo (sample party)"}
    if ratio:
        ans["story_fight_ratio"] = ratio
    if pacing:
        ans["fight_pacing"] = pacing
    interview.record(root, "standard", ans)
    return root


class CombatModeTests(unittest.TestCase):
    def test_fight_pacing_is_the_one_combat_question_on_both_paths(self):
        b = interview.bank()
        ids = [q["id"] for q in b["questions"]]
        self.assertNotIn("combat_mode", ids)
        fp = [q for q in b["questions"] if q["id"] == "fight_pacing"][0]
        self.assertTrue(fp["standard"] and fp["custom"])
        for s in ("1) Play out combat every turn (higher token use)",
                  "2) Play out every turn for bosses; auto combat for other fights, based on the strategy you give",
                  "3) All combat is auto combat, based on the opening strategy"):
            self.assertIn(s, fp["text"])
        self.assertEqual(fp["default"], "2")

    def test_old_and_new_answers_map(self):
        self.assertEqual(combat_mode.mode_from_answer("one pass; boss fights turn-by-turn"), "2")
        self.assertEqual(combat_mode.mode_from_answer("1"), "1")
        self.assertEqual(combat_mode.mode_from_answer("option 3"), "3")
        self.assertEqual(combat_mode.mode_from_answer("turn-by-turn"), "1")

    def test_interview_records_setting_and_show_reads_interview(self):
        with TempRoot() as root:
            make_campaign(root, pacing="3")
            self.assertEqual(json.loads((root / "settings.json").read_text())["combat_mode"], "3")
        with TempRoot() as root:
            make_campaign(root)
            s = json.loads((root / "settings.json").read_text())
            s.pop("combat_mode")
            (root / "settings.json").write_text(json.dumps(s))
            iv = json.loads((root / "builder" / "interview.json").read_text())
            iv["answers"]["fight_pacing"] = {"value": "one pass; boss fights turn-by-turn", "source": "default"}
            (root / "builder" / "interview.json").write_text(json.dumps(iv))
            r = run("combat_mode.py", "show", root=root)
            self.assertIn("combat_mode 2", r.stdout)
            self.assertIn("interview fight_pacing", r.stdout)

    def test_boss_flag_and_how(self):
        self.assertEqual(combat_mode.how("1", False), "turn-by-turn")
        self.assertEqual(combat_mode.how("2", True), "turn-by-turn")
        self.assertEqual(combat_mode.how("2", False), "auto")
        self.assertEqual(combat_mode.how("3", True), "auto")
        with TempRoot() as root:
            make_campaign(root)
            self.assertIn("not a boss", run("combat_mode.py", "fight", "FIGHT_01_A", root=root).stdout)


class HookTests(unittest.TestCase):
    def test_old_run_welcomes_fail_and_a_hook_passes(self):
        card = (CONTENT / "level5" / "cards" / "card_01.md").read_text()
        self.assertIn("## Party goal (player-safe)", card)
        names = ["Bram", "Nessa", "Cassian", "Ivo"]
        good = ("Late afternoon, and the Marrowdale road ends at the timber toll gate of Marlow Crossing. You are four travellers and you want "
                "to get through the gate before the warden shuts it, find a bed and a meal, and see if this town has paying work. Bram watches the "
                "warden and thinks the man looks jumpy. Nessa's eyes go to the hill, where half the grove stands bare, and she suspects more than a bad season.\n\n"
                "You can pay the posted toll, or lean on the warden to bring it down.\n\nYour call.\n\n"
                "Day 1 · afternoon · Marlow Crossing\nBram 44/44 · Nessa 33/33 · Cassian 38/38 · Ivo 27/27 · 120 gp\nParty: Bram, Nessa, Cassian, Ivo\n")
        self.assertEqual(hook_check.hook_problems(good, card, names), [])
        bare = "The road runs on to a timber gate.\n\nYour call.\n\nDay 1\n"
        probs = hook_check.hook_problems(bare, card, names)
        self.assertTrue(any("thought" in p for p in probs))
        self.assertTrue(any("first moves" in p for p in probs))

    def test_plan_cards_requires_party_goal(self):
        self.assertIn("Party goal (player-safe)", plan_cards.SECTIONS)


class FightMixTests(unittest.TestCase):
    def test_ratio_buckets_and_counts(self):
        self.assertEqual(plan_cards.ratio_bucket("fight-heavy (wants to smash straight into enemies)"), "fight-heavy")
        self.assertEqual(plan_cards.ratio_bucket("even split"), "balanced")
        self.assertEqual(plan_cards.ratio_bucket("story-heavy"), "story-heavy")
        card = (CONTENT / "cards" / "card_01.md").read_text()
        sealed = (CONTENT / "sealed" / "card_01.md").read_text()
        self.assertTrue(plan_cards.fight_mix_problems(card, sealed, "fight-heavy", 3, 4))
        self.assertFalse(plan_cards.fight_mix_problems(card, sealed, "balanced", 3, 4))
        self.assertFalse(plan_cards.fight_mix_problems(card, sealed, "story-heavy", 3, 4))

    def test_validate_uses_interview_ratio(self):
        with TempRoot() as root:
            make_campaign(root, ratio="fight-heavy")
            errs = plan_cards.validate(root, "01")
            self.assertTrue(any("fights per card" in e for e in errs), errs)
        with TempRoot() as root:
            make_campaign(root, ratio="even split")
            self.assertFalse(any("fights per card" in e for e in plan_cards.validate(root, "01")))


class CampaignEndTests(unittest.TestCase):
    def _ended(self, root):
        make_campaign(root)
        run("lifecycle.py", "init", "--campaign-id", "t", "--cards", "3", root=root)
        lc = json.loads((root / "builder" / "lifecycle.json").read_text())
        lc["journal"] = [{"step": "VALIDATED", "card": "03", "at": "x"}]
        (root / "builder" / "lifecycle.json").write_text(json.dumps(lc))

    def test_refused_before_the_ending(self):
        with TempRoot() as root:
            make_campaign(root)
            run("lifecycle.py", "init", "--campaign-id", "t", "--cards", "3", root=root)
            r = run("lifecycle.py", "campaign-end", "--choice", "extend", "--reason", "x", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)

    def test_extend_adds_cards_and_keeps_files(self):
        with TempRoot() as root:
            self._ended(root)
            before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
            r = run("lifecycle.py", "campaign-end", "--choice", "extend", "--add", "2", "--reason", "keep going", root=root)
            self.assertIn("cards_total 3 -> 5", r.stdout)
            lc = json.loads((root / "builder" / "lifecycle.json").read_text())
            self.assertEqual(lc["cards_total"], 5)
            self.assertEqual(lc["journal"][-1]["step"], "EXTENDED")
            run("lifecycle.py", "step", "REVISING", "--card", "04", root=root)
            for p, b in before.items():
                if p.name != "lifecycle.json":
                    self.assertEqual(p.read_bytes(), b, p)

    def test_new_campaign_never_touches_the_old_one(self):
        with TempRoot() as root:
            self._ended(root)
            before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
            r = run("lifecycle.py", "campaign-end", "--choice", "new", "--reason", "new one", root=root)
            new = root.parent / "t-2"  # default new id = <old campaign id>-2
            self.assertTrue((new / "builder" / "previous_campaign.json").exists())
            self.assertFalse((new / "builder" / "lifecycle.json").exists())
            for p, b in before.items():
                if p.name != "lifecycle.json":
                    self.assertEqual(p.read_bytes(), b, p)
            old = json.loads(before[root / "builder" / "lifecycle.json"])["journal"]
            now = json.loads((root / "builder" / "lifecycle.json").read_text())["journal"]
            self.assertEqual(now[:len(old)], old)  # journal only appended (VALIDATED -> FINALE)
            r2 = run("lifecycle.py", "campaign-end", "--choice", "new", "--reason", "again", root=root, check=False)
            self.assertNotEqual(r2.returncode, 0)

    def test_epilogue_check(self):
        status = "\n\nDay 9 · dusk · Shrine\nBram 30/44 · Nessa 33/33 · Cassian 38/38 · Ivo 0/27 · 220 gp\nParty: Bram, Nessa, Cassian, Ivo\n"
        body = "The campaign is over. " + ("The grove breathes again and the road is quiet. " * 22) + \
            "\n\nWhat now?\n(1) Keep going: more story built on this campaign.\n(2) Start a new campaign, from the interview."
        self.assertEqual(qa_run.campaign_end_problems(body + status), [])
        short = "That's the end of this chapter.\n\nYour call."
        probs = qa_run.campaign_end_problems(short)
        self.assertTrue(any("campaign is over" in p for p in probs))
        self.assertTrue(any("(1) keep going" in p for p in probs))


class KitTests(unittest.TestCase):
    def test_dm_all_under_cap_and_ondemand_listed(self):
        m = json.loads((BASE / "supplies" / "manifest.json").read_text())
        total = sum((BASE / i["path"]).stat().st_size for i in m["items"] if i["audience"] == "dm-all")
        self.assertLess(total, 16000)
        od = {i["id"] for i in m["items"] if i["audience"] == "dm-ondemand"}
        self.assertEqual(od, {"CB-DM-COMBAT-MODE", "CB-DM-CAMPAIGN-END", "CB-DM-LORE-LOOKUP", "CB-DM-HANDOFF", "CB-DM-DOWNTIME-AND-ECONOMY", "CB-DM-RULINGS-LOG", "CB-DM-BOSS-STAGES", "CB-DM-LEVEL-UP", "CB-DM-DEATH-AND-RETCON"})


if __name__ == "__main__":
    unittest.main()


class Card02FixTests(unittest.TestCase):
    def test_dead_not_revived_status_and_massive_damage(self):
        from helpers import run as r  # noqa
        with TempRoot() as root:
            import helpers
            if hasattr(helpers, "init_party"):
                helpers.init_party(root)
            else:
                run("campaign.py", "init", "--party", CONTENT / "party.json", "--campaign-id", "t", root=root)
            out = run("campaign.py", "hp", "ivo", "-100", root=root).stdout
            self.assertIn("DEAD", out)
            run("campaign.py", "rest", "long", root=root)
            st = run("campaign.py", "status", root=root).stdout
            self.assertIn("(dead)", st)
            self.assertNotRegex(st, r"Ivo [1-9]\d*/")

    def test_auto_crit_doubles_damage_and_is_logged(self):
        with TempRoot() as root:
            run("dice.py", "roll", "1d20+5", "--label", "Bram attack vs wolf", "--auto-crit", root=root)
            out = run("dice.py", "roll", "1d8+3", "--label", "Bram damage", "--for", "R-0001", root=root).stdout
            self.assertIn("2d8+3", out)
            log = [json.loads(l) for l in (root / "shared" / "rolllog.jsonl").read_text().splitlines()]
            self.assertTrue(log[0]["auto_crit"])
            self.assertIn("OK", run("dice.py", "verify", root=root).stdout)
