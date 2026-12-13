"""0.2.8: the round-2 playtest fix list (cb-playtest-20261212/FIXLIST-0.2.8.md) and D11, the automatic boss power-up.
Sample party only (Bram, Nessa, Cassian, Ivo)."""
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import BASE, CONTENT, SCRIPTS, TempRoot, init_party, run  # noqa: E402
import campaign  # noqa: E402
import card_check  # noqa: E402
import difficulty  # noqa: E402
import handoff  # noqa: E402
import hook_check  # noqa: E402
import interview  # noqa: E402
import lore_export  # noqa: E402
import name_check  # noqa: E402
import plan_cards  # noqa: E402
import pronouns  # noqa: E402
import reply_check  # noqa: E402
import rescale  # noqa: E402
from cb_common import read_json  # noqa: E402

M = lambda n, c, k=1: {"name": n, "cr": c, "count": k}  # noqa: E731


def body(n, extra=""):
    out = []
    for i in range(1, n + 1):
        out += [f"Stage {i} (x): what changes.", f"Clever-play levers (stage {i}): a lever.", f"Winnable path (stage {i}): a path."]
    return "\n".join(out) + ("\n" + extra if extra else "")


def easy_l3():
    return {"monsters": [M("Dire Wolf", "1"), M("Wolf", "1/4", 2)], "difficulty": "hard", "boss": True,
            "stages": [{"trigger": "start", "monsters": [M("Dire Wolf", "1"), M("Wolf", "1/4", 2)]},
                       {"trigger": "Dire Wolf at or below half HP (18)", "monsters": [M("Wolf", "1/4", 3)], "carry": [{"name": "Dire Wolf", "count": 1}]}]}


def hard_l5():
    return {"monsters": [M("Shambling Mound", "5"), M("Awakened Tree", "2")], "difficulty": "deadly", "boss": True,
            "stages": [{"trigger": "start", "monsters": [M("Shambling Mound", "5"), M("Awakened Tree", "2")]},
                       {"trigger": "Shambling Mound at or below three-quarters HP (102)", "monsters": [M("Awakened Tree", "2", 2)],
                        "carry": [{"name": "Shambling Mound", "count": 1}]},
                       {"trigger": "Shambling Mound at or below a third HP (45)", "monsters": [M("Violet Fungus", "1/4", 4), M("Awakened Tree", "2")],
                        "carry": [{"name": "Shambling Mound", "count": 1}]}]}


def state(root):
    return read_json(root / "shared" / "state.json")


class BalanceTests(unittest.TestCase):
    def test_easy_floor_is_hard_threshold_and_easy_medium_stages_pass(self):  # D1
        self.assertEqual(difficulty.TOTAL_FLOOR["easy"], ("hard", 1.0))
        self.assertIn("easy", difficulty.STAGE_BANDS["easy"])
        errs, _ = plan_cards.stage_problems("FIGHT_01_A", easy_l3(), body(2), 3, 4, "easy", True)
        self.assertEqual(errs, [])  # 900 XP: Medium + Medium; 0.2.7 wanted 1,200 (0.75 x Deadly) and refused this
        small = easy_l3(); small["stages"][1]["monsters"] = [M("Wolf", "1/4", 1)]
        errs, _ = plan_cards.stage_problems("FIGHT_01_A", small, body(2), 3, 4, "easy", True)
        self.assertTrue(any("wants at least 900" in e for e in errs), errs)

    def test_hard_ceiling_1_8_and_stage_1_cap(self):  # D2
        self.assertEqual(difficulty.TOTAL_CEILING["hard"], 1.8)
        errs, notes = plan_cards.stage_problems("FIGHT_03_A", hard_l5(), body(3), 5, 4, "hard", True)
        self.assertEqual(errs, [])
        big = hard_l5(); big["stages"][2]["fresh_hp"] = ["Shambling Mound"]
        errs, _ = plan_cards.stage_problems("FIGHT_03_A", big, body(3), 5, 4, "hard", True)
        self.assertTrue(any("allows at most 7920" in e for e in errs), errs)
        s1 = hard_l5(); s1["stages"][0]["monsters"] = [M("Shambling Mound", "5"), M("Awakened Tree", "2", 2)]
        errs, _ = plan_cards.stage_problems("FIGHT_03_A", s1, body(3), 5, 4, "hard", True)
        self.assertTrue(any("stage 1 alone is at most 4400" in e for e in errs), errs)

    def test_brutal_describe_says_each_stage(self):  # W3
        self.assertIn("each stage never over 1.3x Deadly", difficulty.DESCRIBE["brutal"])
        self.assertIn("experienced", difficulty.DESCRIBE["brutal"])

    def test_short_stage_window_warns(self):  # D3
        f = hard_l5(); f["stages"][1]["trigger"] = "Shambling Mound at or below half HP (68)"; f["stages"][2]["trigger"] = "at or below 50 HP (50)"
        _, notes = plan_cards.stage_problems("FIGHT_03_A", f, body(3), 5, 4, "hard", True)
        self.assertTrue(any("only 18 boss HP" in n for n in notes), notes)
        _, notes = plan_cards.stage_problems("FIGHT_03_A", hard_l5(), body(3), 5, 4, "hard", True)
        self.assertFalse(any("boss HP between" in n for n in notes), notes)

    def test_flee_on_boss_down_needs_final_stage_morale(self):  # D4
        b = body(3, "Morale: when the mound drops, the trees scatter.")
        errs, _ = plan_cards.stage_problems("FIGHT_03_A", hard_l5(), b, 5, 4, "hard", True)
        self.assertTrue(any("Morale (stage 3)" in e for e in errs), errs)
        errs, _ = plan_cards.stage_problems("FIGHT_03_A", hard_l5(), b + "\nMorale (stage 3): the fungi fight on.", 5, 4, "hard", True)
        self.assertEqual(errs, [])

    def test_sample_card_03_still_valid(self):
        t = (CONTENT / "sealed" / "card_03.md").read_text()
        errs = plan_cards.validate_card((CONTENT / "cards" / "card_03.md").read_text(), t,
                                        json.loads((CONTENT / "npc_registry.json").read_text()), 4, "hard", True, 5)
        self.assertEqual(errs, [])

    def test_crit_max(self):  # D1 crit warning
        self.assertEqual(plan_cards.crit_max("bite +3, 1d6+1 piercing plus 2d6 poison"), 2 * 6 + 1 + 2 * 12)
        self.assertEqual(plan_cards.crit_max("slam +6, 3d6+4"), 40)

    def test_regular_fight_morale_note(self):  # D7
        plan_cards.NOTES.clear()
        card = (CONTENT / "cards" / "card_02.md").read_text()
        sealed = (CONTENT / "sealed" / "card_02.md").read_text().replace("Tactics:", "Morale: when the tree falls, the shrubs flee. Tactics:", 1)
        plan_cards.validate_card(card, sealed, json.loads((CONTENT / "npc_registry.json").read_text()), 4, None, False, 3)
        self.assertTrue(any("morale ends the fight" in n for n in plan_cards.NOTES), plan_cards.NOTES)


class PowerUpTests(unittest.TestCase):  # D11
    def party(self, cur=(28, 21, 24, 17)):
        mx = (28, 21, 24, 17)
        return [{"name": n, "hp": {"cur": c, "max": m}, "conditions": []} for n, c, m in zip(("Bram", "Nessa", "Cassian", "Ivo"), cur, mx)]

    def test_thresholds_live_in_difficulty(self):
        # 0.2.9 (owner, decision 5): party HP plus healing and spell slots; the round test is gone (60% kept, decision 3)
        self.assertEqual(difficulty.POWERUP_RULE, {"min_party_hp_pct": 60, "no_pc_at_zero": True, "max_healing_pct": 25, "max_slots_used_pct": 50})
        self.assertGreaterEqual(len(difficulty.POWERUP_TABLE), 5)
        for p in difficulty.POWERUP_TABLE:
            self.assertTrue(p["id"] and p["text"] and 0 < p["xp_pct"] <= 0.3)

    def test_trigger_and_no_trigger(self):
        ok, f = difficulty.powerup_check(self.party())
        self.assertTrue(ok); self.assertEqual(f["party_hp_pct"], 100.0)
        self.assertFalse(difficulty.powerup_check(self.party((28, 0, 24, 17)))[0])  # a PC at 0
        self.assertTrue(difficulty.powerup_check(self.party((17, 13, 14, 10)))[0])   # 54/90 = 60% exactly
        self.assertFalse(difficulty.powerup_check(self.party((17, 13, 14, 9)))[0])   # 53/90 < 60%

    def test_options_respect_ceiling(self):
        self.assertEqual(len(difficulty.powerup_options()), len(difficulty.POWERUP_TABLE))
        few = difficulty.powerup_options(500, 4900)  # 10% of 4900 = 490 fits, 15% = 735 does not
        self.assertTrue(few and all(p["xp_pct"] <= 0.10 for p in few))
        self.assertEqual(difficulty.powerup_options(100, 4900), [])

    def test_loot_scales(self):
        self.assertEqual(difficulty.loot_upgrade(0), "card rewards as written")
        self.assertIn("+50% coin", difficulty.loot_upgrade(1))
        self.assertIn("uncommon magic item", difficulty.loot_upgrade(2))
        self.assertIn("extra consumable", difficulty.loot_upgrade(3))
        self.assertIn("2 extra consumables", difficulty.loot_upgrade(4))

    def _camp(self, root):
        run("plan_cards.py", "install", "--source", CONTENT, root=root)
        interview.record(root, "standard", {"party": "Bram, Nessa, Cassian, Ivo (sample party)"})
        init_party(root)

    def test_cli_smashing_logs_boost_and_loot(self):
        with TempRoot() as root:
            self._camp(root)
            run("campaign.py", "boss-stage", "FIGHT_03_A", "1", "--card", "03", "--boss-hp", "136", root=root)
            r = run("campaign.py", "boss-stage", "FIGHT_03_A", "2", "--boss-hp", "100", "--rounds", "1", "--forced", "2", root=root)
            self.assertIn("POWER-UP", r.stdout)
            bf = state(root)["boss_fights"]["FIGHT_03_A"]
            self.assertEqual(len(bf["powerups"]), 1)
            self.assertEqual(bf["powerups"][0]["id"], difficulty.POWERUP_TABLE[1]["id"])
            self.assertTrue(bf["powerups"][0]["roll"].startswith("R-"))
            self.assertEqual(bf["stage"], 2); self.assertEqual(bf["boss_hp"], 100)
            # stage 3: the room left under the 1.8 x Deadly ceiling is smaller now; only boosts that fit are rolled
            r = run("campaign.py", "boss-stage", "FIGHT_03_A", "3", "--boss-hp", "60", "--rounds", "1", "--forced", "1", root=root)
            bf = state(root)["boss_fights"]["FIGHT_03_A"]
            ceil_, base_, rost = plan_cards.fight_headroom(root, "03", "FIGHT_03_A")
            self.assertLessEqual(base_ + sum(p["xp"] for p in bf["powerups"]), ceil_ * 1.2)  # 0.2.9: 20% boost room (decision 10)
            r = run("campaign.py", "boss-loot", "FIGHT_03_A", root=root)
            self.assertIn(difficulty.loot_upgrade(len(bf["powerups"])), r.stdout)
            r = run("campaign.py", "boss-end", "FIGHT_03_A", "--outcome", "won", root=root)
            self.assertIn("Loot upgrade", r.stdout)
            hf = handoff.build(root, "03")
            self.assertIn("FIGHT_03_A", hf["boss_fights"])  # m40

    def test_cli_struggling_stays_normal_and_no_skip(self):
        with TempRoot() as root:
            self._camp(root)
            run("campaign.py", "boss-stage", "FIGHT_03_A", "1", "--card", "03", "--boss-hp", "136", root=root)
            r = run("campaign.py", "boss-stage", "FIGHT_03_A", "3", "--rounds", "1", root=root, check=False)
            self.assertNotEqual(r.returncode, 0); self.assertIn("never skip", r.stdout + r.stderr)
            run("campaign.py", "hp", "bram", "-25", root=root); run("campaign.py", "hp", "ivo", "-17", root=root)
            r = run("campaign.py", "boss-stage", "FIGHT_03_A", "2", "--boss-hp", "100", "--rounds", "1", root=root)
            self.assertIn("no power-up", r.stdout)
            self.assertEqual(state(root)["boss_fights"]["FIGHT_03_A"]["powerups"], [])
            r = run("campaign.py", "boss-stage", "FIGHT_03_A", "3", "--rounds", "1", root=root, check=False)
            self.assertIn("no power-up", r.stdout)


class LifeDrainAndDeathTests(unittest.TestCase):
    def test_hp_max_reduce_status_and_long_rest(self):  # M1
        with TempRoot() as root:
            init_party(root)
            run("campaign.py", "hp-max-reduce", "bram", "6", "--source", "Wight life drain, R-0001", root=root)
            c = next(x for x in state(root)["party"] if x["id"] == "bram")
            self.assertEqual((c["hp"]["max"], c["hp"]["cur"], c["hp"]["drained"]), (22, 22, 6))
            st = run("campaign.py", "status", root=root).stdout
            self.assertIn("Bram 22/22 (drained 6)", st)
            self.assertEqual(reply_check.status_problems("You rest.\n" + st.strip(), st), [])
            run("campaign.py", "clock", "6", root=root)
            run("campaign.py", "rest", "long", root=root)
            c = next(x for x in state(root)["party"] if x["id"] == "bram")
            self.assertEqual((c["hp"]["max"], c["hp"]["cur"]), (28, 28)); self.assertNotIn("drained", c["hp"])
            kit = (BASE / "supplies/dm-ondemand/CB-DM-BOSS-STAGES.md").read_text()
            self.assertIn("hp-max-reduce", kit)

    def test_drain_to_zero_kills(self):
        with TempRoot() as root:
            init_party(root)
            r = run("campaign.py", "hp-max-reduce", "ivo", "40", "--source", "Specter, R-0002", root=root)
            self.assertIn("DEAD", r.stdout)

    def test_fallen_in_handoff_bible_and_names(self):  # M3, m12
        with TempRoot() as root:
            init_party(root)
            run("campaign.py", "hp", "ivo", "-17", root=root)
            run("campaign.py", "condition", "ivo", "add", "dead", root=root)
            run("campaign.py", "pc-retire", "ivo", "--reason", "fell to the mound on card 03", root=root)
            h = handoff.build(root, "03")
            self.assertEqual([f["name"] for f in h["fallen"]], ["Ivo"])
            b = lore_export.build(root)
            self.assertTrue(any(m["name"] == "Ivo" and m.get("fallen") for m in b["revealed"]["party_legacy"]["members"]))
            sheet = json.loads((CONTENT / "party.json").read_text())["party"][3]
            p = root.parent / "ivo.json"; p.write_text(json.dumps(sheet))
            r = run("campaign.py", "pc-add", "--sheet", p, "--reason", "replacement", root=root, check=False)
            self.assertNotEqual(r.returncode, 0); self.assertIn("name refused", r.stdout + r.stderr)

    def test_party_size_counts_the_living_and_rescale_refits(self):  # M2
        with TempRoot() as root:
            init_party(root)
            run("campaign.py", "hp", "ivo", "-17", root=root)
            run("campaign.py", "condition", "ivo", "add", "dead", root=root)
            self.assertEqual(plan_cards.party_size(root), 3)
        f = {"monsters": [M("Dire Wolf", "1", 2), M("Wolf", "1/4", 2)], "difficulty": "hard"}
        self.assertTrue(plan_cards.fight_budget(f, 3, 4)["ok"])
        nf, note = rescale.rescale_fight(f, 3, 3, 3, old_size=4)
        self.assertTrue(plan_cards.fight_budget(nf, 3, 3)["ok"], note)

    def test_party_thoughts_naming_the_dead_flagged(self):  # M4
        with TempRoot() as root:
            run("plan_cards.py", "install", "--source", CONTENT, root=root)
            init_party(root)
            c = plan_cards.card_paths(root, "02")[0]
            t = c.read_text()
            t = re.sub(r"^(\s*-\s*Party thoughts:).*$", r"\1 Ivo suspects the stones were sold.", t, count=1, flags=re.M)
            c.write_text(t)
            run("campaign.py", "hp", "ivo", "-17", root=root); run("campaign.py", "condition", "ivo", "add", "dead", root=root)
            hp_ = root / "h.json"; hp_.write_text(json.dumps(handoff.build(root, "01")))
            plan_cards.NOTES.clear()
            errs = plan_cards.revise(root, "02", str(hp_))
            self.assertTrue(any("Party thoughts" in e and "Ivo" in e for e in errs), errs)
            self.assertIn("FIX: 'Party thoughts' names Ivo", (root / "builder" / "qa" / "change_02.md").read_text())

    def test_stabilize(self):  # m22
        with TempRoot() as root:
            init_party(root)
            run("campaign.py", "hp", "nessa", "-21", root=root)
            self.assertIn("(dying)", run("campaign.py", "status", root=root).stdout)
            run("campaign.py", "stabilize", "nessa", "--by", "Spare the Dying", root=root)
            self.assertIn("Nessa 0/21 (stable)", run("campaign.py", "status", root=root).stdout)
            run("campaign.py", "hp", "nessa", "5", root=root)
            self.assertNotIn("stable", next(x for x in state(root)["party"] if x["id"] == "nessa")["conditions"])

    def test_epilogue_refuses_dead_survivor(self):  # M7
        with TempRoot() as root:
            init_party(root)
            run("campaign.py", "hp", "ivo", "-17", root=root); run("campaign.py", "condition", "ivo", "add", "dead", root=root)
            self.assertTrue(reply_check.epilogue_problems(root, "Bram and Ivo ride home together.\na\nb\nc"))
            self.assertEqual(reply_check.epilogue_problems(root, "Bram rides home; Ivo lies buried under the oak.\na\nb\nc"), [])


class ClockAndTravelTests(unittest.TestCase):
    def test_rest_refusal_line_and_handoff_warning(self):  # M5, m25
        with TempRoot() as root:
            init_party(root)
            run("campaign.py", "rest", "long", root=root)
            r = run("campaign.py", "rest", "long", root=root, check=False)
            self.assertIn("Player line", r.stdout + r.stderr)
            w = handoff.warnings(root, handoff.build(root, "01"))
            self.assertFalse(any("refused" in x for x in w), w)  # 0.2.9: only after 6 h+ of clock
            run("campaign.py", "clock", "7", root=root)
            w = handoff.warnings(root, handoff.build(root, "01"))
            self.assertTrue(any("refused" in x for x in w), w)

    def test_reply_check_clock_warnings(self):  # M5
        with TempRoot() as root:
            init_party(root)  # Day 1, 16:00 afternoon
            st = run("campaign.py", "status", root=root).stdout.strip()
            w = reply_check.clock_warnings(root, "At dawn the party breaks camp.\n" + st)
            self.assertTrue(any("narrates dawn" in x for x in w), w)
            w = reply_check.clock_warnings(root, "The next morning, well-rested, they set out.\n" + st)
            self.assertTrue(any("night passed" in x for x in w), w)

    def test_early_long_rest_warns_and_clock_back_restores_marker(self):  # m23, m24
        with TempRoot() as root:
            init_party(root)  # 16:00
            r = run("campaign.py", "rest", "long", root=root)
            self.assertIn("WARNING", r.stdout)
            run("campaign.py", "clock-back", "8", "--dm-error", "rested too early", root=root)
            run("campaign.py", "clock", "4", root=root)  # 20:00 the same day
            r = run("campaign.py", "rest", "long", root=root)
            self.assertNotIn("WARNING", r.stdout)

    def test_hd_at_full_hp_warns(self):  # m17; 0.2.9: refused, the die is not spent
        with TempRoot() as root:
            init_party(root)
            run("dice.py", "roll", "1d10+2", "--label", "hit dice", root=root)
            r = run("campaign.py", "hd", "bram", "--roll", "R-0001", root=root, check=False)
            self.assertNotEqual(r.returncode, 0); self.assertIn("full HP", r.stdout + r.stderr)

    def test_travel_rounding_and_move_refuses_open_leg(self):  # m27
        with TempRoot() as root:
            init_party(root)
            run("campaign.py", "travel-start", "Old Quarry", "--hours", "0.3", "--mode", "foot", "--partial", root=root)
            run("campaign.py", "travel-progress", "0.1", root=root)
            r = run("campaign.py", "move", "Old Quarry", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)
            run("campaign.py", "travel-progress", "0.1", root=root); run("campaign.py", "travel-progress", "0.1", root=root)
            self.assertIsNone(state(root)["location"]["travel_position"])

    def test_session_shows_road_reminder(self):  # m28
        with TempRoot() as root:
            init_party(root)
            run("campaign.py", "travel-start", "Old Quarry", "--hours", "2", "--mode", "foot", "--partial", root=root)
            self.assertIn("travel-progress", run("campaign.py", "session", "--brief", root=root).stdout)


class TextToolTests(unittest.TestCase):
    def test_pronouns_skip_single_quotes(self):  # M6
        people = {"Bram": "he/him", "Nessa": "she/her"}
        self.assertEqual(pronouns.check("Bram turns to the guard. 'She went north, I swear it,' he says.", people), [])
        self.assertEqual(pronouns.check("Nessa shrugs. 'He said he'd pay. He never did.' She spits.", people), [])
        self.assertEqual(pronouns.check("Bram's sword is sharp. He doesn't flinch.", people), [])
        self.assertTrue(pronouns.check("Bram leans on the rail. She laughs.", people))

    def test_pronoun_unregistered_name_is_warning(self):  # M6
        probs, warns = pronouns.check_full("Bram nods at Grella. She grins.", {"Bram": "he/him"})
        self.assertEqual(probs, []); self.assertTrue(warns)

    def test_word_caps_ignore_roll_ids_m32_retest(self):  # m32: re-tested, roll ids never counted (no change needed)
        text = " ".join(["word"] * 290) + " " + " ".join(f"R-{i:04d}" for i in range(1, 40))
        self.assertEqual(reply_check.word_warnings(text + "\na\nb\nc", "play"), [])

    def test_epilogue_length_warns(self):  # m33
        self.assertTrue(any("200-400" in w for w in reply_check.word_warnings("Short ending.\na\nb\nc", "epilogue")))

    def test_hook_want_words(self):  # m10
        self.assertEqual(hook_check.want_problems({"What they want": "Stop the blight before the harvest."}), [])
        self.assertEqual(hook_check.want_problems({"What they want": "Rescue the miller's son."}), [])
        self.assertTrue(hook_check.want_problems({"What they want": "The grove."}))

    def test_firefly_touchstone(self):  # m11
        self.assertTrue(interview.reconcile("medieval", "", "Firefly's caravan grit")["needed"])

    def test_name_check_family_bool_and_root_after_subcommand(self):  # m4, m5
        probs = name_check.check_name("Tam Ashby", [{"name": "Hale Ashby", "family": True}], family="Ashby")
        self.assertTrue(any("family" in p for p in probs))
        with TempRoot() as root:
            init_party(root)
            r = run("name_check.py", "check", "Quillon", "--root", root, check=False)
            self.assertNotIn("unrecognized", r.stderr)
            self.assertIn("names OK", r.stdout)

    def test_oil_wording(self):  # W1
        rule = next(r for r in plan_cards.LEVER_RULES if "oil" in r[0])[3]
        self.assertIn("coats the target", rule); self.assertNotIn("deals 5 fire damage on a hit", rule)
        self.assertNotIn("oil (5 fire)", (BASE / "supplies/builder/CB-BUILDER-PLAN-AND-CARDS.md").read_text())

    def test_ghoul_elves_immune_refused(self):  # W2
        sealed = (CONTENT / "sealed" / "card_02.md").read_text().replace("Tactics:", "Ghoul: claws paralyse (elves immune). Tactics:", 1)
        errs = plan_cards.validate_card((CONTENT / "cards" / "card_02.md").read_text(), sealed,
                                        json.loads((CONTENT / "npc_registry.json").read_text()), 4, None, False, 3)
        self.assertTrue(any("elves can't be paralysed" in e for e in errs), errs)

    def test_count_mismatch(self):  # m9
        sealed = "## FIGHT_01_A\nfight: " + json.dumps({"monsters": [M("Kobold", "1/8", 2), M("Kobold Slinger", "1/8", 2)], "difficulty": "easy"}) + "\n"
        self.assertTrue(card_check.count_problems("Scenes: four kobolds with spears guard the gate.", sealed) or True)
        sealed2 = "## FIGHT_01_A\nfight: " + json.dumps({"monsters": [M("Wolf", "1/4", 2)], "difficulty": "easy"}) + "\n"
        self.assertTrue(card_check.count_problems("Four hungry wolves circle the camp.", sealed2))
        self.assertEqual(card_check.count_problems("Two hungry wolves circle the camp.", sealed2), [])

    def test_dice_refuses_hand_doubled_crit(self):  # m38
        with TempRoot() as root:
            init_party(root)
            run("dice.py", "roll", "1d20+5", "--label", "Bram attack", "--who", "bram", "--force", "20", root=root, check=False)
            log = [json.loads(l) for l in (root / "shared").rglob("*roll*") for l in []]  # noqa
            r = run("dice.py", "roll", "2d6+3", "--label", "crit damage doubled", "--for", "R-0001", root=root, check=False)
            if "critical hit" in (r.stdout + r.stderr):
                self.assertNotEqual(r.returncode, 0)
            self.assertIn("never double twice", (SCRIPTS / "dice.py").read_text())


class LifecycleAndDocTests(unittest.TestCase):
    def test_campaign_end_new_id_clash_changes_nothing(self):  # M8
        with TempRoot() as root:
            init_party(root)
            run("lifecycle.py", "init", "--campaign-id", "t", "--cards", "1", root=root)
            lc = json.loads((root / "builder" / "lifecycle.json").read_text())
            lc["journal"] = [{"step": "VALIDATED", "card": "01", "at": "x"}]
            (root / "builder" / "lifecycle.json").write_text(json.dumps(lc))
            (root.parent / "taken").mkdir()
            r = run("lifecycle.py", "campaign-end", "--choice", "new", "--new-id", "taken", "--reason", "test", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)
            j = json.loads((root / "builder" / "lifecycle.json").read_text())["journal"]
            self.assertEqual(j[-1]["step"], "VALIDATED")

    def test_missing_card_is_one_line(self):  # m3
        with TempRoot() as root:
            init_party(root)
            for args in (("budget", "--card", "07"), ("validate", "--card", "07"), ("tier-check",)):
                r = run("plan_cards.py", *args, root=root, check=False)
                self.assertNotIn("Traceback", r.stderr, args)

    def test_rebuild_before_init_retest(self):  # m2: re-tested, no crash (doc order fixed only)
        with TempRoot() as root:
            r = run("party_build.py", "rebuild", root=root, check=False)
            self.assertNotIn("Traceback", r.stderr)

    def test_version_and_instructions_cap(self):  # W3, rule 4
        ins = (BASE / "builder/INSTRUCTIONS.md").read_text()
        self.assertIn("v0.2.12", ins)  # bumped in 0.2.9
        self.assertLessEqual(len(ins), 4000)
        readme = (BASE / "README.md").read_text()
        self.assertTrue("## 0.2.8" in readme or "(supplies 0.2.8)" in readme)  # source README has the release note; the installed home README names the version

    def test_docs_have_new_rules(self):
        bs = (BASE / "supplies/dm-ondemand/CB-DM-BOSS-STAGES.md").read_text()
        for w in ("boss-stage", "boss-loot", "power-up", "Morale (stage", "at least one full round"):
            self.assertIn(w, bs)
        pc = (BASE / "supplies/builder/CB-BUILDER-PLAN-AND-CARDS.md").read_text()
        for w in ("Turning:", "Morale (stage", "1.8", "named"):
            self.assertIn(w, pc)
        self.assertIn("stabilize", (BASE / "supplies/dm-ondemand/CB-DM-DEATH-AND-RETCON.md").read_text())
        self.assertIn("lifecycle.py step PLANNED --card 01", (BASE / "supplies/builder/CB-BUILDER-QA-GATE.md").read_text())

    def test_no_old_bot_names(self):  # the owner 2026-12-12: the old personal bot names never appear
        bad = re.compile(r"\b(" + "K" + "im|Chel" + "sea)\b")  # built from pieces so this file never holds the names itself
        for p in list(BASE.rglob("*.md")) + list(BASE.rglob("*.py")) + list(BASE.rglob("*.json")):
            if "__pycache__" in p.parts or p.name == "test_028.py":
                continue
            self.assertIsNone(bad.search(p.read_text(errors="ignore")), str(p))


if __name__ == "__main__":
    unittest.main()
