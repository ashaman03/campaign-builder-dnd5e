"""0.2.9: The owner's tuning decisions (cb-playtest-20261212/DECISIONS-0.2.9.md, items 1-10) and the round-3 playtest fixes.
Sample party only (Bram, Nessa, Cassian, Ivo)."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import BASE, CONTENT, SCRIPTS, TempRoot, init_party, run  # noqa: E402
import card_check  # noqa: E402
import difficulty  # noqa: E402
import interview  # noqa: E402
import plan_cards  # noqa: E402
import reply_check  # noqa: E402
import srd_data  # noqa: E402
from cb_common import read_json  # noqa: E402

M = lambda n, c, k=1: {"name": n, "cr": c, "count": k}  # noqa: E731


def state(root):
    return read_json(root / "shared" / "state.json")


def pc(root, cid):
    return next(x for x in state(root)["party"] if x["id"] == cid)


def camp(root):
    run("plan_cards.py", "install", "--source", CONTENT, root=root)
    interview.record(root, "standard", {"party": "Bram, Nessa, Cassian, Ivo (sample party)"})
    init_party(root)


def items(root, cid, name):
    c = pc(root, cid)
    return [i for i in (c.get("single_use_items") or []) + (c.get("equipment") or []) if name in json.dumps(i)]


def party(cur=(28, 21, 24, 17)):
    mx = (28, 21, 24, 17)
    return [{"name": n, "hp": {"cur": c, "max": m}, "conditions": []} for n, c, m in zip(("Bram", "Nessa", "Cassian", "Ivo"), cur, mx)]


class TuningTests(unittest.TestCase):  # decisions 1, 2, 10
    def test_tier_numbers(self):
        self.assertEqual(difficulty.TOTAL_CEILING["normal"], 1.4)
        self.assertEqual(difficulty.TOTAL_FLOOR["normal"], ("deadly", 1.0))
        self.assertEqual(difficulty.TOTAL_FLOOR["hard"], ("deadly", 1.6))
        self.assertEqual(difficulty.POWERUP_CEILING_ROOM, 0.20)
        self.assertEqual(difficulty.POWERUP_OFF_TIERS, {"easy"})

    def test_unverified_note_gone_and_new_monsters(self):  # decision 4
        src = (SCRIPTS / "srd_data.py").read_text()
        self.assertNotIn("UNVERIFIED", src)
        for n in ("Giant Rat", "Swarm of Rats", "Kobold", "Giant Wolf Spider", "Giant Spider", "Ettercap", "Specter"):
            self.assertIn(n, src, n)

    def test_sample_card_03_valid_under_new_floor(self):
        with TempRoot() as root:
            camp(root)
            self.assertEqual(plan_cards.validate(root, "03"), [])


class PowerUpRuleTests(unittest.TestCase):  # decisions 5, 6, 10
    def test_no_round_test(self):
        ok, f = difficulty.powerup_check(party())
        self.assertTrue(ok); self.assertNotIn("rounds", json.dumps(f))

    def test_healing_counts_against_smashing(self):
        ok, _ = difficulty.powerup_check(party(), {"healing": 40})  # 40/90 > 25%
        self.assertFalse(ok)
        ok, _ = difficulty.powerup_check(party(), {"healing": 10})
        self.assertTrue(ok)

    def test_options_skip_repeats_minions_and_reach(self):
        all_ = difficulty.powerup_options(None, 4900, fired=("temp_hp",))
        self.assertFalse(any(p["id"] == "temp_hp" for p in all_))
        many = difficulty.powerup_options(None, 4900, stage_creatures=difficulty.MINION_SKIP_AT)
        few = difficulty.powerup_options(None, 4900, stage_creatures=1)
        self.assertLess(len(many), len(few))
        reach = difficulty.powerup_options(None, 4900, boss_can_reach=False)
        self.assertLess(len(reach), len(few))

    def test_easy_has_no_powerup(self):
        with TempRoot() as root:
            run("plan_cards.py", "install", "--source", CONTENT, root=root)
            interview.record(root, "standard", {"party": "Bram, Nessa, Cassian, Ivo (sample party)", "difficulty_tier": "easy"})
            init_party(root)
            run("campaign.py", "boss-stage", "FIGHT_03_A", "1", "--card", "03", "--boss-hp", "136", root=root)
            r = run("campaign.py", "boss-stage", "FIGHT_03_A", "2", "--boss-hp", "100", "--rounds", "1", "--forced", "2", root=root)
            self.assertNotIn("POWER-UP:", r.stdout)
            self.assertEqual(state(root)["boss_fights"]["FIGHT_03_A"]["powerups"], [])

    def test_hp_floor_heal_logged_as_boost(self):  # decision 2 ("gaining hp can be a power up")
        with TempRoot() as root:
            camp(root)
            run("campaign.py", "boss-stage", "FIGHT_03_A", "1", "--card", "03", "--boss-hp", "136", root=root)
            # 0.2.12 (owner): the top-up heal fires only when the party is smashing the boss, so the party stays healthy here
            r = run("campaign.py", "boss-stage", "FIGHT_03_A", "2", "--boss-hp", "50", "--rounds", "1", root=root)
            bf = state(root)["boss_fights"]["FIGHT_03_A"]
            heals = [p for p in bf["powerups"] if p["id"] == "hp_floor"]
            self.assertEqual(len(heals), 1, r.stdout)
            self.assertGreater(bf["boss_hp"], 50)
            ceil_, base_, _ = plan_cards.fight_headroom(root, "03", "FIGHT_03_A")
            self.assertLessEqual(base_ + sum(p["xp"] for p in bf["powerups"]), ceil_ * 1.2)

    def test_bad_fight_and_stage_refused(self):
        with TempRoot() as root:
            camp(root)
            r = run("campaign.py", "boss-stage", "FIGHT_09_Z", "1", "--card", "03", "--boss-hp", "136", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)
            run("campaign.py", "boss-stage", "FIGHT_03_A", "1", "--card", "03", "--boss-hp", "136", root=root)
            r = run("campaign.py", "boss-stage", "FIGHT_03_A", "4", "--boss-hp", "10", "--rounds", "1", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)
            r = run("campaign.py", "boss-stage", "FIGHT_03_A", "2", "--boss-hp", "100", "--rounds", "0", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)

    def test_no_loot_upgrade_after_loss(self):
        with TempRoot() as root:
            camp(root)
            run("campaign.py", "boss-stage", "FIGHT_03_A", "1", "--card", "03", "--boss-hp", "136", root=root)
            run("campaign.py", "boss-stage", "FIGHT_03_A", "2", "--boss-hp", "100", "--rounds", "1", "--forced", "2", root=root)
            r = run("campaign.py", "boss-end", "FIGHT_03_A", "--outcome", "fled", root=root)
            self.assertNotIn("Loot upgrade: +", r.stdout)

    def test_guard_xp_counted(self):
        f = {"monsters": [M("Shambling Mound", "5")], "difficulty": "deadly", "boss": True,
             "stages": [{"trigger": "start", "monsters": [M("Shambling Mound", "5")]},
                        {"trigger": "Shambling Mound at or below half HP (68)", "monsters": [M("Awakened Tree", "2")], "carry": [{"name": "Shambling Mound", "count": 1}]}]}
        xp, hp_ = plan_cards.guard_xp(f, 5)
        self.assertGreater(xp, 0); self.assertEqual(hp_, difficulty.GUARD_HP_PER_LEVEL * 5)
        self.assertEqual(plan_cards.trigger_hp("Shambling Mound at or below half HP (68)"), 68)


class DeathAndItemTests(unittest.TestCase):
    def test_death_saves_and_crit_at_zero(self):
        with TempRoot() as root:
            init_party(root)
            run("campaign.py", "hp", "nessa", "-21", root=root)
            run("campaign.py", "hp", "nessa", "-3", "--crit", root=root)
            self.assertEqual(pc(root, "nessa")["death_saves"]["fail"], 2)
            run("campaign.py", "hp", "nessa", "4", root=root)
            self.assertEqual(pc(root, "nessa").get("death_saves", {}).get("fail", 0), 0)

    def test_wipe_choice_and_campaign_end_stop(self):
        with TempRoot() as root:
            init_party(root)
            r = run("campaign.py", "wipe-choice", "--choice", "captive", "--by", "we surrender", root=root, check=False)
            self.assertNotEqual(r.returncode, 0); self.assertIn("still standing", r.stdout + r.stderr)
            for cid, d in (("bram", 28), ("nessa", 21), ("cassian", 24), ("ivo", 17)):
                run("campaign.py", "hp", cid, f"-{d}", root=root)
            r = run("campaign.py", "wipe-choice", "--choice", "captive", "--by", "we surrender", root=root)
            self.assertIn("captive", r.stdout.lower())
        self.assertIn("stop", (BASE / "supplies/builder/CB-BUILDER-CAMPAIGN-END.md").read_text())

    def test_stabilize_needs_matching_roll(self):
        with TempRoot() as root:
            init_party(root)
            run("campaign.py", "hp", "nessa", "-21", root=root)
            run("dice.py", "roll", "1d20+2", "--label", "Bram attack", root=root)
            r = run("campaign.py", "stabilize", "nessa", "--roll", "R-0001", "--by", "Medicine DC 10", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)
            run("campaign.py", "stabilize", "nessa", "--by", "Spare the Dying", root=root)
            r = run("campaign.py", "stabilize", "nessa", "--by", "Spare the Dying", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)

    def test_item_qty_potions_and_remove(self):
        with TempRoot() as root:
            init_party(root)
            n0 = len(items(root, "bram", "Potion of Healing"))
            run("campaign.py", "item-add", "bram", "Potion of Healing", "--qty", "3", root=root)
            self.assertEqual(len(items(root, "bram", "Potion of Healing")), n0 + 3)
            self.assertTrue(all(i.get("charges") == 1 for i in items(root, "bram", "Potion of Healing")))
            run("campaign.py", "use-item", "bram", "Potion of Healing", root=root)
            run("campaign.py", "item-remove", "bram", "Potion of Healing", root=root)
            pots = items(root, "bram", "Potion of Healing")
            self.assertEqual(len([i for i in pots if not i.get("expended")]), n0 + 1, pots)
            run("campaign.py", "item-remove", "bram", "Potion of Healing", "--all", root=root)
            self.assertFalse(items(root, "bram", "Potion of Healing"))

    def test_hd_refused_at_full_hp(self):
        with TempRoot() as root:
            init_party(root)
            run("dice.py", "roll", "1d10+2", "--label", "hit dice", root=root)
            r = run("campaign.py", "hd", "bram", "--roll", "R-0001", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)


class TravelAndThreadTests(unittest.TestCase):
    def test_travel_refusals(self):
        with TempRoot() as root:
            camp(root)
            r = run("campaign.py", "travel-start", "Nowhere Keep", "--hours", "3", "--mode", "foot", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)
            run("campaign.py", "travel-start", "Nowhere Keep", "--hours", "3", "--mode", "foot", "--new-route", root=root)
            r = run("campaign.py", "travel-start", "Old Quarry", "--hours", "1", "--mode", "foot", "--new-route", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)  # a trip is already under way

    def test_thread_duplicate_refused(self):
        with TempRoot() as root:
            init_party(root)
            run("campaign.py", "thread-add", "T-90", "The bell tolls at noon", root=root)
            r = run("campaign.py", "thread-add", "T-90", "Again", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)


class TextCheckTests(unittest.TestCase):
    def test_count_ignores_dc_and_adds_split_counts(self):
        sealed = "## FIGHT_01_A\nfight: " + json.dumps({"monsters": [M("Kobold", "1/8", 4)], "difficulty": "easy"}) + "\n"
        self.assertEqual(card_check.count_problems("Four kobolds hold the gate (DC 12 to sneak past, AC 13).", sealed), [])
        self.assertEqual(card_check.count_problems("Two kobolds on the wall and two kobolds at the gate.", sealed), [])

    def test_clock_words(self):
        with TempRoot() as root:
            init_party(root)  # 16:00
            st = run("campaign.py", "status", root=root).stdout.strip()
            w = reply_check.clock_warnings(root, "Tomorrow at dawn you will march.\n" + st)
            self.assertFalse(any("dawn" in x for x in w), w)  # future tense
            w = reply_check.clock_warnings(root, "Before dawn the sky turns grey.\n" + st)
            self.assertTrue(w)

    def test_word_count_without_status(self):
        self.assertTrue(reply_check.word_warnings(" ".join(["word"] * 400), "play"))

    def test_kobold_pronoun_is_warning(self):
        import pronouns
        probs = pronouns.check("The kobold snarls; she raises her spear.", [])
        self.assertFalse(any(p.startswith("ERROR") for p in probs), probs)

    def test_crit_or_options_not_added(self):
        a = plan_cards.crit_max("2d6+3 slashing or 1d10+3 piercing")
        b = plan_cards.crit_max("2d6+3 slashing")
        self.assertEqual(a, b)


class LifecycleTests(unittest.TestCase):
    def test_kit_and_instructions_limits(self):
        self.assertLessEqual(len((BASE / "builder/INSTRUCTIONS.md").read_text()), 4000)
        kit = sum(p.stat().st_size for p in (BASE / "supplies/dm-all").glob("*.md"))
        self.assertLessEqual(kit, 16000)
        self.assertIn("v0.2.12", (BASE / "builder/INSTRUCTIONS.md").read_text())

    def test_boss_stages_kit_says_full_round(self):
        self.assertIn("at least one full round", (BASE / "supplies/dm-ondemand/CB-DM-BOSS-STAGES.md").read_text())


if __name__ == "__main__":
    unittest.main()
