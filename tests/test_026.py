"""0.2.6: difficulty tier, tactics/winnable rule in every kit, rules profile for every campaign, B2-B8 fixes, safe titling."""
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import BASE, CONTENT, run  # noqa: E402
import card_check  # noqa: E402
import difficulty  # noqa: E402
import idea  # noqa: E402
import interview  # noqa: E402
import new_campaign  # noqa: E402
import plan_cards  # noqa: E402
import rescale  # noqa: E402
import rules_profile  # noqa: E402

TACTICS = ("Reward clever tactics only through normal rules and the story (advantage, cover, positioning, terrain, surprise); "
           "never modify or fudge dice rolls.")
WINNABLE = "Brutal fights stay brutal but must always be winnable; good strategy is clearly rewarded."
CARD = """---
card: 01
party_level: 3
---
# Card 01
"""


def sealed(fight, levers=True, winnable=True):
    s = "## FIGHT_01_A\nfight: " + json.dumps(fight) + "\nTactics: they rush.\n"
    if levers:
        s += "Clever-play levers: the bridge is a chokepoint.\n"
    if winnable:
        s += "Winnable path: cut the rope bridge.\n"
    return s


def V(*a):
    """fight-related validation errors only (the test card has no full front matter)."""
    return [e for e in plan_cards.validate_card(*a) if e.startswith("FIGHT_")]


def wolves(n, diff="hard", **kw):
    return {"monsters": [{"name": "Wolf", "cr": "1/4", "count": n}], "difficulty": diff, **kw}


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cb-026-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def camp(self, name, answers=None):
        n = self.tmp / name
        run("plan_cards.py", "install", "--source", CONTENT, "--level", "5", root=n)
        interview.record(n, "standard", {"party": "sample party", **(answers or {})})
        return n


class DifficultyTests(Tmp):
    def test_parse_and_synonyms(self):
        for a, w in (("1", "easy"), ("2", "normal"), ("3", "hard"), ("4", "brutal"), ("Brutal", "brutal"), ("make it punishing", "brutal"),
                     ("deadly please", "brutal"), ("casual", "easy"), ("a real challenge", "hard"), ("medium", "normal"),
                     ("not too brutal, just hard", "hard")):
            self.assertEqual(difficulty.parse_tier(a), w, a)
        for bad in ("whatever", "easy or hard", "", "lightning fast"):
            with self.assertRaises(ValueError):
                difficulty.parse_tier(bad)

    def test_question_on_both_paths_and_counts(self):
        b = interview.bank()
        q = next(x for x in b["questions"] if x["id"] == "difficulty_tier")
        self.assertTrue(q["standard"] and q["custom"])
        self.assertEqual((len(interview.selected(b, "standard")), len(interview.selected(b, "custom")),
                          len(interview.selected(b, "custom", True))), (15, 27, 37))
        ins = (BASE / "builder" / "INSTRUCTIONS.md").read_text()
        self.assertIn("Standard (15) or Custom (27)", ins)
        self.assertIn("Standard (15) or Custom (27)", (BASE / "supplies/builder/CB-BUILDER-INTERVIEW.md").read_text())

    def test_record_writes_tier_default_hard_and_refuses_garbage(self):
        n = self.camp("d1", {"difficulty_tier": "4"})
        self.assertEqual(json.loads((n / "settings.json").read_text())["difficulty_tier"], "brutal")
        n2 = self.camp("d2")
        self.assertEqual(json.loads((n2 / "settings.json").read_text())["difficulty_tier"], "hard")
        with self.assertRaises((ValueError, SystemExit)):
            interview.record(self.tmp / "d3", "standard", {"difficulty_tier": "whatever"})

    def test_xp_bands_per_tier_and_mismatch_refused(self):
        # level 3, party of 4: Easy 300, Medium 600, Hard 900, Deadly 1600 (x1.3 = 2080 ceiling)
        cases = {"easy": (wolves(4, "easy"), wolves(12, "hard")), "normal": (wolves(6, "medium"), wolves(2, "easy")),
                 "hard": (wolves(9, "hard"), wolves(4, "easy")), "brutal": (wolves(12, "deadly"), wolves(6, "medium"))}
        for tier, (good, bad) in cases.items():
            self.assertEqual(V(CARD, sealed(good), {"npcs": []}, 4, tier), [], tier)
            errs = V(CARD, sealed(bad), {"npcs": []}, 4, tier)
            self.assertTrue(any("does not fit difficulty" in e for e in errs), (tier, errs))

    def test_set_piece_bands(self):
        sp = wolves(12, "deadly", set_piece=True)
        self.assertEqual(V(CARD, sealed(sp), {"npcs": []}, 4, "hard"), [])
        self.assertTrue(V(CARD, sealed(wolves(9, "hard", set_piece=True)), {"npcs": []}, 4, "hard"))

    def test_brutal_stays_winnable_ceiling_message(self):
        errs = V(CARD, sealed(wolves(30, "deadly", set_piece=True)), {"npcs": []}, 4, "brutal")
        self.assertTrue(any("above the Deadly ceiling" in e and "1.3 x Deadly" in e and "winnable" in e for e in errs), errs)

    def test_levers_and_winnable_path_required(self):
        errs = V(CARD, sealed(wolves(9), levers=False, winnable=False), {"npcs": []}, 4, "hard")
        self.assertTrue(any("Clever-play levers" in e for e in errs) and any("Winnable path" in e for e in errs), errs)

    def test_legacy_campaign_without_tier_is_unchanged(self):
        self.assertEqual(V(CARD, sealed(wolves(9), levers=False, winnable=False), {"npcs": []}, 4, None), [])

    def test_dm_rules_follow_the_setting_not_hard_coded(self):
        t = (BASE / "supplies/dm-all/CB-DM-FIGHTS-ARE-REAL.md").read_text()
        self.assertNotIn("DMG Hard (Deadly for set pieces)", t)
        self.assertIn("difficulty setting", t)
        self.assertIn("{{DIFFICULTY}}", (BASE / "templates/dm_startup.md").read_text())


class TacticsTextTests(Tmp):
    def test_exact_text_in_combat_mode_fights_cards_step_and_instructions(self):
        for rel in ("supplies/dm-ondemand/CB-DM-COMBAT-MODE.md", "supplies/dm-all/CB-DM-FIGHTS-ARE-REAL.md",
                    "supplies/builder/CB-BUILDER-PLAN-AND-CARDS.md", "builder/INSTRUCTIONS.md"):
            t = (BASE / rel).read_text()
            self.assertIn(TACTICS, t, rel)
            self.assertIn(WINNABLE, t, rel)

    def test_every_built_kit_carries_both_lines_and_the_profile(self):
        import spawn_dm
        n = self.camp("k1", {"difficulty_tier": "brutal"})
        run("campaign.py", "init", "--party", CONTENT / "party.json", "--campaign-id", "k1", "--region", "Marrowdale",
            "--place", "Marlow Crossing", "--day", "1", "--hour", "16", root=n)
        run("lifecycle.py", "init", "--campaign-id", "k1", "--cards", "3", root=n)
        run("supplies.py", "pin", root=n)
        dest = self.tmp / "dmk"
        spawn_dm.build_folder(n, "01", dest)
        kit = "\n".join(p.read_text() for p in dest.rglob("*.md"))
        self.assertIn(TACTICS, kit)
        self.assertIn(WINNABLE, kit)
        self.assertIn("CB-DM-RULES-PROFILE", kit)
        self.assertIn("Difficulty: brutal", kit)

    def test_dm_all_and_kit_under_cap(self):
        total = sum(p.stat().st_size for p in (BASE / "supplies" / "dm-all").glob("*.md"))
        self.assertLessEqual(total, 16000)
        n = self.camp("k2")
        size, _ = card_check.kit_bytes(n, "01")
        self.assertLessEqual(size, 16000)
        self.assertTrue((n / "shared" / "rules_profile.md").exists())


class RulesProfileTests(Tmp):
    def test_fresh_campaign_gets_a_profile_with_difficulty(self):
        n = self.camp("r1", {"difficulty_tier": "easy"})
        prof = json.loads((n / "shared" / "rules_profile.json").read_text())
        self.assertTrue(any(r["topic"] == "difficulty" for r in prof["rules"]))
        self.assertIn("easy", (n / "shared" / "rules_profile.md").read_text().lower())

    def test_render_never_drops_a_rule(self):
        prof = {"rules": [{"text": f"rule {i} " + "x" * 300, "topic": f"t{i}", "provenance": [{"where": "interview"}]} for i in range(8)]}
        md = rules_profile.render_md(prof, 1400)
        self.assertLessEqual(len(md.encode()), 1400)
        self.assertEqual(sum(1 for l in md.splitlines() if l.startswith("- ")), 8)
        for i in range(8):
            self.assertIn(f"rule {i} ", md)


class RulesProfileLoopTests(unittest.TestCase):
    def test_render_terminates_on_long_protected_rules(self):
        # regression found in the 0.2.6 re-test: a protected rule just over the minimum made render_md loop forever
        prof = {"rules": [{"text": "x " * 300, "topic": "hard_lines", "provenance": [{"where": "hard_lines"}]},
                          {"text": "y" * 62, "topic": "address", "provenance": [{"where": "address"}]},
                          {"text": "z " * 300, "topic": "tone", "provenance": [{"where": "tone"}]}]}
        md = rules_profile.render_md(prof, 600)
        self.assertLessEqual(len(md.encode()), 600)
        self.assertEqual(sum(1 for l in md.splitlines() if l.startswith("- ")), 3)
        with self.assertRaises(SystemExit):
            rules_profile.render_md({"rules": [{"text": "y" * 62, "topic": "hard_lines", "provenance": [{"where": "i"}]}] * 40}, 500)


class RatioTests(unittest.TestCase):
    def test_natural_wording(self):
        for a, w in (("1", "story-heavy"), ("2", "balanced"), ("3", "fight-heavy"), ("story mode", "story-heavy"),
                     ("half and half", "balanced"), ("lots of fights", "fight-heavy"), ("combat heavy", "fight-heavy"),
                     ("few fights please", "story-heavy"), ("not too fight heavy, more story", "story-heavy"), ("an even split", "balanced")):
            self.assertEqual(plan_cards.ratio_bucket(a), w, a)
        self.assertIsNone(plan_cards.ratio_bucket("whatever"))

    def test_unreadable_ratio_is_refused_at_record(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises((ValueError, SystemExit)) as cm:
                interview.record(Path(d) / "x", "standard", {"party": "sample party", "story_fight_ratio": "whatever"})
            self.assertIn("Ask again", str(cm.exception))


class CardCheckModeTests(unittest.TestCase):
    def test_negation(self):
        self.assertEqual(card_check.parse_mode("I don't want a full test, just quick"), "quick")
        self.assertEqual(card_check.parse_mode("skip it"), "none")
        self.assertEqual(card_check.parse_mode("full"), "full")
        with self.assertRaises(ValueError):
            card_check.parse_mode("full or quick")


class IdeaTests(unittest.TestCase):
    def test_story_fact_is_sealed(self):
        r = idea.parse("Same world as fin, a new party, 80 to 100 years later. The grey heart had a twin.", "/nonexistent")
        self.assertIn("The grey heart had a twin.", r["sealed_sentences"])
        self.assertNotIn("twin", r["premise_player_safe"])
        self.assertIn("confirm_secrets", r["ask"])

    def test_setup_sentences_stay_safe(self):
        r = idea.parse("Keep my same party but start them over at level 1 in a new land. I'd like more fights.", "/nonexistent")
        self.assertEqual(r["sealed_sentences"], [])
        self.assertNotIn("confirm_secrets", r["ask"])


class RescaleTests(unittest.TestCase):
    def test_band_position_uses_each_band(self):
        for diff, n in (("easy", 4), ("medium", 6), ("hard", 9), ("deadly", 12)):
            _, pos = rescale.band_position(wolves(n, diff), 3, 4)
            self.assertTrue(0 <= pos <= 1, (diff, pos))

    def test_set_piece_mark_survives(self):
        out = rescale.rescale_fight({"monsters": [{"name": "Dire Wolf", "cr": "1", "count": 4}, {"name": "Wolf", "cr": "1/4", "count": 2}],
                                     "difficulty": "deadly", "set_piece": True}, 3, 5, 4)
        f = out[0] if isinstance(out, tuple) else out
        f = f.get("fight", f) if isinstance(f, dict) else f
        self.assertTrue(f.get("set_piece"), out)


class NamingTests(unittest.TestCase):
    def test_prefix_and_caps(self):
        self.assertEqual(new_campaign.NAME_PREFIX, "Campaign Builder for D&D 5e - ")
        self.assertEqual(new_campaign.build_name("The Salt Road"), "Campaign Builder for D&D 5e - The Salt Road")
        long = new_campaign.build_name("A very long campaign title that keeps on going and going forever")
        self.assertLessEqual(len(long) - len(new_campaign.NAME_PREFIX), 40)
        self.assertLessEqual(len(long), 70)

    def test_titles_without_letters_rejected_and_accents_kept(self):
        self.assertEqual(new_campaign.clean_title("!!! ***"), "")
        self.assertEqual(new_campaign.clean_title("Éowyn's Rest"), "Éowyn's Rest")
        r = run("lifecycle.py", "name", "--title", "!!!", check=False, root=Path(tempfile.mkdtemp()) / "c")
        self.assertNotEqual(r.returncode, 0)

    def test_slugs_use_dnd_not_ampersand(self):
        self.assertEqual(new_campaign.slug("Ash & Iron"), "ash-and-iron")
        self.assertNotIn("&", new_campaign.slug("D&D Night"))

    def test_fan_tool_note(self):
        self.assertIn("not affiliated with", (BASE / "README.md").read_text())
        self.assertIn("not affiliated with Wizards of the Coast", (BASE / "builder/DESCRIPTION.txt").read_text())
        # 0.2.7 (playtest easy B15): tools/ is build-only; an installed home has no install_home.py, so check it only where it exists
        if (BASE / "tools/install_home.py").is_file():
            self.assertIn("not affiliated with Wizards of the Coast", (BASE / "tools/install_home.py").read_text())


class VersionTests(unittest.TestCase):
    def test_version_026(self):
        self.assertEqual(json.loads((BASE / "supplies/manifest.json").read_text())["supplies_version"], "0.2.12")  # bumped in 0.2.9
        self.assertRegex((BASE / "builder/INSTRUCTIONS.md").read_text(), r"v0\.2\.([6-9]|1[012])")
        self.assertLess(len((BASE / "builder/INSTRUCTIONS.md").read_text()), 4000)


if __name__ == "__main__":
    unittest.main()
