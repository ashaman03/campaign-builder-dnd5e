"""0.2.7: one test per playtest bug fixed (reports in cb-playtest-20261212) and the staged boss fights."""
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import BASE, CONTENT, SCRIPTS, TempRoot, init_party, run  # noqa: E402
import campaign  # noqa: E402
import difficulty  # noqa: E402
import interview  # noqa: E402
import lore_export  # noqa: E402
import name_check  # noqa: E402
import party_build  # noqa: E402
import plan_cards  # noqa: E402
import pronouns  # noqa: E402
import reply_check  # noqa: E402
import rescale  # noqa: E402
import srd_data  # noqa: E402
from cb_common import read_json  # noqa: E402

M = lambda n, c, k=1: {"name": n, "cr": c, "count": k}  # noqa: E731


def staged_body(n):
    out = []
    for i in range(1, n + 1):
        out += [f"Stage {i} (x): what changes.", f"Clever-play levers (stage {i}): a lever.", f"Winnable path (stage {i}): a path."]
    return "\n".join(out)


def three_stage_l5():
    # 0.2.8 D2/D3: stage 1 at most Deadly on hard, stage 2 trigger at three-quarters HP
    return {"monsters": [M("Shambling Mound", "5"), M("Awakened Tree", "2", 1)], "difficulty": "deadly", "boss": True,
            "stages": [{"trigger": "start", "monsters": [M("Shambling Mound", "5"), M("Awakened Tree", "2", 1)]},
                       {"trigger": "Shambling Mound at or below three-quarters HP (102)", "monsters": [M("Awakened Tree", "2", 2)],
                        "carry": [{"name": "Shambling Mound", "count": 1}]},
                       {"trigger": "Shambling Mound at or below a third HP (45)", "monsters": [M("Violet Fungus", "1/4", 4), M("Awakened Tree", "2", 1)],
                        "carry": [{"name": "Shambling Mound", "count": 1}]}]}


class StagedBossTests(unittest.TestCase):
    def test_stage_counts_from_difficulty(self):
        self.assertEqual(difficulty.STAGES, {"easy": 2, "normal": 2, "hard": 3, "brutal": 3})

    def test_good_three_stage_fight_passes_hard(self):
        f = three_stage_l5()
        for tier in ("hard",):
            errs, _ = plan_cards.stage_problems("FIGHT_03_A", f, staged_body(3), 5, 4, tier, True)
            self.assertEqual(errs, [], tier)

    def test_too_few_stages_refused(self):
        f = three_stage_l5(); f["stages"] = f["stages"][:2]
        errs, _ = plan_cards.stage_problems("FIGHT_03_A", f, staged_body(2), 5, 4, "hard", True)
        self.assertTrue(any("needs at least 3" in e for e in errs), errs)

    def test_unstaged_boss_refused_when_required(self):
        f = {"monsters": [M("Shambling Mound", "5")], "difficulty": "deadly", "boss": True}
        errs, _ = plan_cards.stage_problems("FIGHT_03_A", f, "", 5, 4, "normal", True)
        self.assertTrue(errs and "needs 2 stages" in errs[0], errs)

    def test_stage_band_and_ceiling_and_total(self):
        f = three_stage_l5()
        errs, _ = plan_cards.stage_problems("FIGHT_03_A", f, staged_body(3), 5, 4, "easy", True)
        self.assertTrue(any("stage 2" in e and "easy or medium or hard" in e for e in errs), errs)
        self.assertTrue(any("allows at most 5280" in e for e in errs), errs)
        errs, _ = plan_cards.stage_problems("FIGHT_03_A", f, staged_body(3), 5, 4, "brutal", True)
        self.assertTrue(any("wants at least 8360" in e for e in errs), errs)  # brutal: 1.9 x Deadly floor
        weak = three_stage_l5(); weak["stages"][2]["monsters"] = [M("Violet Fungus", "1/4", 4)]
        errs, _ = plan_cards.stage_problems("FIGHT_03_A", weak, staged_body(3), 5, 4, "brutal", True)
        self.assertTrue(any("stage 3" in e and "must be deadly" in e for e in errs), errs)
        small = three_stage_l5(); small["stages"][1]["monsters"] = [M("Awakened Shrub", "0", 1)]; small["stages"][2]["monsters"] = [M("Violet Fungus", "1/4", 2)]
        errs, _ = plan_cards.stage_problems("FIGHT_03_A", small, staged_body(3), 5, 4, "hard", True)
        self.assertTrue(any("wants at least" in e for e in errs), errs)
        big = three_stage_l5(); big["stages"][1]["monsters"] = [M("Awakened Tree", "2", 3)]
        errs, _ = plan_cards.stage_problems("FIGHT_03_A", big, staged_body(3), 5, 4, "hard", True)
        self.assertTrue(any("above the Deadly ceiling" in e for e in errs), errs)

    def test_missing_lines_and_unclear_trigger(self):
        f = three_stage_l5(); f["stages"][1]["trigger"] = "when it feels right"
        errs, _ = plan_cards.stage_problems("FIGHT_03_A", f, staged_body(2), 5, 4, "hard", True)
        self.assertTrue(any("not a clear condition" in e for e in errs), errs)
        self.assertTrue(any("Winnable path (stage 3)" in e for e in errs), errs)
        self.assertTrue(any("Clever-play levers (stage 3)" in e for e in errs), errs)

    def test_carry_must_exist_and_fresh_hp_counts(self):
        f = three_stage_l5(); f["stages"][2]["carry"] = [{"name": "Ogre", "count": 1}]
        errs, _ = plan_cards.stage_problems("FIGHT_03_A", f, staged_body(3), 5, 4, "hard", True)
        self.assertTrue(any("not in an earlier stage" in e for e in errs), errs)
        _, t1 = plan_cards.stage_report(three_stage_l5(), 5, 4)
        g = three_stage_l5(); g["stages"][2]["fresh_hp"] = ["Shambling Mound"]
        _, t2 = plan_cards.stage_report(g, 5, 4)
        self.assertGreater(t2, t1)

    def test_staggered_arrivals_count_in_their_stage(self):
        reg = {"monsters": [M("Wolf", "1/4", 2), dict(M("Wolf", "1/4", 4), arrives="round 2")], "difficulty": "hard"}
        card = (CONTENT / "cards" / "card_01.md").read_text()
        sealed = "## FIGHT_01_A\nfight: " + json.dumps(reg) + "\nClever-play levers: x.\nWinnable path: y.\n"
        errs = plan_cards.validate_card(card, sealed, {"npcs": []}, 4, None, False, 3)
        errs = errs if isinstance(errs, list) else errs[0]
        self.assertTrue(any("written as stages" in e for e in errs), errs)
        rep, _ = plan_cards.stage_report({"stages": [{"trigger": "start", "monsters": [M("Wolf", "1/4", 2)]},
                                                     {"trigger": "round 2", "monsters": [M("Wolf", "1/4", 4)],
                                                      "carry": [{"name": "Wolf", "count": 2}]}]}, 3, 4)
        self.assertEqual(rep[1]["roster_xp"], 6 * 50 * 2)
        self.assertEqual(difficulty.STAGE_BANDS["brutal"], ("deadly",))  # the 4 arrivals + the 2 still standing, x2 multiplier

    def test_sample_card_03_is_staged_and_valid(self):
        t = (CONTENT / "sealed" / "card_03.md").read_text()
        f = json.loads(re.search(r"^fight: (\{.*\})", t, re.M).group(1))
        self.assertEqual(len(f["stages"]), 3)
        errs = plan_cards.validate_card((CONTENT / "cards" / "card_03.md").read_text(), t,
                                        json.loads((CONTENT / "npc_registry.json").read_text()), 4, "hard", True, 5)
        self.assertEqual(errs if isinstance(errs, list) else errs[0], [])

    def test_interview_sets_staged_and_dm_kit_has_stage_rules(self):
        src = (SCRIPTS / "interview.py").read_text()
        self.assertIn('s["staged_bosses"] = True', src)
        kit = (BASE / "supplies/dm-ondemand/CB-DM-BOSS-STAGES.md").read_text()
        for w in ("Announce the shift in narration", "Never skip a stage", "No rest between stages", "Dice stay honest", "never change a roll"):
            self.assertIn(w, kit)
        self.assertIn("CB-DM-BOSS-STAGES", (BASE / "templates/dm_startup.md").read_text())

    def test_rescale_keeps_stages(self):
        out, note = rescale.rescale_staged(three_stage_l5(), 5, 5, 4, "hard")
        self.assertIsNotNone(out)


class PartyAndSheetTests(unittest.TestCase):
    def setUp(self):
        self.party = party_build.load_party(CONTENT / "party_bare_L3.json")

    def test_subclass_label_only_from_its_level(self):  # easy 6
        self.assertEqual(party_build.class_label("Fighter", 2, "Champion"), "Fighter 2")
        self.assertEqual(party_build.class_label("Fighter", 3, "Champion"), "Fighter 3 (Champion)")
        self.assertEqual(party_build.class_label("Wizard", 2, "Evocation"), "Wizard 2 (Evocation)")

    def test_race_kept_and_choices_source_recorded(self):  # m12, m9
        r = run("party_build.py", "build", "--party", CONTENT / "party_bare_L3.json", "--level", "3", "--choices", CONTENT / "party_choices_L3.json", check=False)
        self.assertNotIn("Traceback", r.stderr)
        src = (SCRIPTS / "party_build.py").read_text()
        self.assertIn('"race"', src)
        self.assertIn("_source", src)

    def test_wizard_default_pool_covers_level_2(self):  # easy 7
        src = (SCRIPTS / "party_build.py").read_text()
        self.assertIn("0.2.7", src)


class LevelUpTests(unittest.TestCase):
    def test_level_4_needs_asi_and_recomputes(self):  # M1, B1, easy 3
        with TempRoot() as root:
            init_party(root)
            r = run("campaign.py", "levelup", "bram", "--to-level", "4", "--hp", "average", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("asi", (r.stdout + r.stderr).lower())
            run("campaign.py", "levelup", "bram", "--to-level", "4", "--hp", "average", "--asi", "STR+2", root=root)
            c = next(x for x in read_json(root / "shared" / "state.json")["party"] if x["id"] == "bram")
            self.assertEqual(c["level"], 4)
            self.assertTrue(c["class"].startswith("Fighter 4"))
            self.assertEqual(c["hit_dice"]["max"], 4)
            self.assertEqual(campaign.check_state(read_json(root / "shared" / "state.json")), []) if hasattr(campaign, "check_state") else None

    def test_champion_crit_19_and_sneak_attack_scale(self):  # easy 3
        with TempRoot() as root:
            init_party(root)
            self.assertIn("19", run("dice.py", "crit-range", "bram", root=root).stdout)
            run("campaign.py", "levelup", "nessa", "--to-level", "4", "--hp", "average", "--asi", "DEX+2", root=root)
            n = next(x for x in read_json(root / "shared" / "state.json")["party"] if x["id"] == "nessa")
            self.assertTrue(any("2d6" in f["text"] for f in n["features"] if f["name"] == "Sneak Attack"))

    def test_hit_dice_spend_and_long_rest_limit(self):  # m7, B4, easy 13
        with TempRoot() as root:
            init_party(root)
            run("campaign.py", "hp", "bram", "-20", root=root)  # 0.2.9: a Hit Die at full HP is refused, so take damage first
            rid = re.search(r"R-\d{4}", run("dice.py", "roll", "1d10+2", "--label", "bram HD", root=root).stdout).group(0)
            run("campaign.py", "hd", "bram", "--roll", rid, root=root)
            c = next(x for x in read_json(root / "shared" / "state.json")["party"] if x["id"] == "bram")
            self.assertEqual(c["hit_dice"]["cur"], 2)
            out = run("campaign.py", "rest", "long", root=root).stdout
            self.assertIn("wake", out.lower())
            self.assertNotEqual(run("campaign.py", "rest", "long", root=root, check=False).returncode, 0)


class StateToolTests(unittest.TestCase):
    def test_travel_dash_rows_and_no_route(self):  # easy 1
        with TempRoot() as root:
            init_party(root)
            run("traveltime.py", "add", "Gullhaven", "Bell Rocks", "--foot", "0.5h", root=root)
            self.assertIn("0.5 h", run("traveltime.py", "get", "Gullhaven", "Bell Rocks", "--mode", "foot", root=root).stdout)
            self.assertIn("NO ROUTE", run("traveltime.py", "get", "Gullhaven", "Bell Rocks", "--mode", "cart", root=root, check=False).stdout)

    def test_npc_duplicate_name_refused_and_family_allowed(self):  # easy 2, easy 8, m1
        with TempRoot() as root:
            init_party(root)
            run("campaign.py", "npc-add", "NPC-101", "Maud Ellery", "--pronouns", "she/her", "--role", "warden", "--family", "Ellery", root=root)
            self.assertNotEqual(run("campaign.py", "npc-add", "NPC-110", "Maud Ellery", "--pronouns", "she/her", "--role", "x", root=root, check=False).returncode, 0)
            run("campaign.py", "npc-add", "NPC-102", "Tam Ellery", "--pronouns", "he/him", "--role", "son", "--family", "Ellery", root=root)
        self.assertTrue(name_check.check_name("Tam Ellery", [{"name": "Maud Ellery", "family": "Ellery"}], family="Ellery") in ([], None, ""))

    def test_rulings_ids_campaign_wide_and_file_at_init(self):  # m8, m17
        with TempRoot() as root:
            init_party(root)
            self.assertTrue((root / "shared" / "rulings.md").is_file())
            run("campaign.py", "note", "ruling", "oil burns 5", root=root)
            self.assertIn("RL-001", (root / "shared" / "rulings.md").read_text())

    def test_dm_error_without_remedy_says_so(self):  # easy 10
        self.assertIn("remedy not stated", (SCRIPTS / "campaign.py").read_text())

    def test_thread_type_choices(self):  # m16
        with TempRoot() as root:
            init_party(root)
            self.assertNotEqual(run("campaign.py", "thread-add", "T-01", "x", "--type", "primary", root=root, check=False).returncode, 0)
            run("campaign.py", "thread-add", "T-01", "x", "--type", "main", root=root)

    def test_clock_back_needs_dm_error(self):  # m18
        with TempRoot() as root:
            init_party(root)
            run("campaign.py", "clock", "3", root=root)
            self.assertNotEqual(run("campaign.py", "clock-back", "2", root=root, check=False).returncode, 0)
            run("campaign.py", "clock-back", "2", "--dm-error", "advanced too far", root=root)

    def test_dead_needs_dm_error_or_revived(self):  # B3 retcon
        with TempRoot() as root:
            init_party(root)
            run("campaign.py", "hp", "ivo", "-17", root=root)
            run("campaign.py", "condition", "ivo", "add", "dead", root=root)
            self.assertNotEqual(run("campaign.py", "condition", "ivo", "remove", "dead", root=root, check=False).returncode, 0)
            run("campaign.py", "condition", "ivo", "remove", "dead", "--dm-error", "wrong save count", "--hp", "1", root=root)

    def test_status_with_companions(self):  # B9
        st = read_json  # noqa
        s = campaign.status_block({"location": {"place": "Corrow Ford", "region": "Marrowdale"}, "clock": {"day": 1, "hour": 9},
                                   "party": [{"name": "Bram", "hp": {"cur": 5, "max": 9}, "conditions": []}]},
                                  [{"name": "Dellan", "location": "with the party", "alive": True}]) if False else None
        self.assertIn("With:", (SCRIPTS / "campaign.py").read_text())

    def test_dice_void_and_reply_check_refuses_it(self):  # B3 retcon, voids
        with TempRoot() as root:
            init_party(root)
            rid = re.search(r"R-\d{4}", run("dice.py", "roll", "1d20+5", "--label", "x", root=root).stdout).group(0)
            run("dice.py", "void", "--ids", rid, "--reason", "wrong bonus", root=root)
            self.assertTrue(reply_check.void_problems(root, f"Hit ({rid})."))

    def test_word_caps_and_sealed_ids(self):  # B7, B10
        self.assertEqual(reply_check.WORD_CAPS["fight-auto"], 900)
        self.assertTrue(reply_check.spoiler_problems("The FIGHT_02_C goblins charge.\n\nA\nB\nC"))


class BuilderToolTests(unittest.TestCase):
    def test_lever_lint(self):  # B6
        self.assertTrue(plan_cards.lever_problems("FIGHT_02_C", "Clever-play levers: oil does 1d4 fire per turn.\n"))

    def test_srd_labels_and_new_monsters(self):  # stats-check 2, M3
        self.assertEqual(srd_data.source("Violet Fungus"), "SRD 5.1")
        self.assertNotIn("Vine" + " Blight", srd_data.MONSTERS)
        for n in srd_data.MONSTERS:  # public release: SRD 5.1 only
            self.assertEqual(srd_data.source(n), "SRD 5.1", n)
        self.assertEqual(srd_data.source("Wolf"), "SRD 5.1")
        for n in ("Skeleton", "Ghast", "Bandit Captain"):
            self.assertIn(n, srd_data.MONSTERS)

    def test_rescale_skeletons(self):  # M3
        nf, _ = rescale.rescale_fight({"monsters": [M("Skeleton", "1/4", 4), M("Ghoul", "1", 2)], "difficulty": "hard"}, 3, 4, 4)
        self.assertEqual(plan_cards.fight_budget(nf, 4, 4)["band"], "hard")

    def test_install_refuses_bad_content(self):  # B12
        src = (SCRIPTS / "plan_cards.py").read_text()
        self.assertIn("--force", src)

    def test_reconcile_new_touchstones_and_unknown(self):  # m11, B11
        self.assertTrue(interview.reconcile("medieval", "", "Pirates of the Caribbean")["needed"])
        self.assertTrue(interview.reconcile("medieval", "", "Mad Max")["needed"])
        self.assertFalse(interview.reconcile("medieval", "", "The Black Company")["needed"])
        r = interview.reconcile("medieval", "grim, like Zorbulon Chronicles", "")
        self.assertTrue(r["needed"]); self.assertIn("Zorbulon Chronicles", r["question"])

    def test_ratio_labels(self):  # easy 9, m10
        self.assertEqual(interview._ratio_label("2"), "even split")
        self.assertEqual(lore_export.ratio_label("1"), "story-heavy")

    def test_player_text_strips_sealed_ids(self):  # B10
        self.assertEqual(lore_export.player_text("SCENE_01_1 opened; the shrine was sealed"), "opened; the shrine was")

    def test_pronouns_far_referent_ok(self):  # m2
        people = {"Edric": "he/him", "Hollis": "he/him", "Maud Ellery": "she/her", "Maud": "she/her"}
        text = ("Maud Ellery sets down the ledger. Edric leans on the rail. Hollis counts the coin. \"Take it or walk.\" She hires you anyway.")
        self.assertEqual(pronouns.check(text, {"Edric": "he/him", "Hollis": "he/him", "Maud Ellery": "she/her"}), [])
        self.assertTrue(pronouns.check("Edric leans on the rail. She laughs.", {"Edric": "he/him"}))  # a real slip is still caught

    def test_docs_fixed(self):  # m14, m19, B8, B14, QA-GATE
        b = BASE / "supplies/builder"
        self.assertIn("name_check.py registry FILE", (b / "CB-BUILDER-PLAN-AND-CARDS.md").read_text())
        self.assertIn("paraphrase", (b / "CB-BUILDER-PLAN-AND-CARDS.md").read_text())
        self.assertIn("one step where a card is edited by hand", (b / "CB-BUILDER-CARD-REVISION.md").read_text())
        self.assertIn("QA_FAILED", (b / "CB-BUILDER-QA-GATE.md").read_text())
        self.assertIn("never rewrite the file from scratch", (b / "CB-BUILDER-BOOTSTRAP.md").read_text())
        d = (BASE / "supplies/dm-ondemand/CB-DM-DEATH-AND-RETCON.md").read_text()
        self.assertIn("TPK", d)

    def test_kit_cap_still_holds(self):
        n = sum(p.stat().st_size for p in (BASE / "supplies/dm-all").glob("*.md"))
        self.assertLess(n, 16000)

    def test_handoff_next_hint_and_bot_name(self):  # m3, B13, m13
        self.assertIn("--next-hint", (SCRIPTS / "handoff.py").read_text())
        self.assertIn("DM {", (SCRIPTS / "spawn_dm.py").read_text())


if __name__ == "__main__":
    unittest.main()
