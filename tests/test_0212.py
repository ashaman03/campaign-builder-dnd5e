"""0.2.12: the round-4 playtest fix list (owner, 2026-12-12 4:03 PM AZ: "Yes, fix all of it and retest";
boss top-up heal: "Only fire when the party is smashing the boss"). Sample party only (Bram, Nessa, Cassian, Ivo; replacement Wren)."""
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import BASE, CONTENT, TempRoot, init_party, run  # noqa: E402
import card_check  # noqa: E402
import dice  # noqa: E402
import difficulty  # noqa: E402
import handoff  # noqa: E402
import interview  # noqa: E402
import plan_cards  # noqa: E402
import pronouns  # noqa: E402
import reply_check  # noqa: E402
from cb_common import read_json  # noqa: E402

TYPES = ["temp_hp", "ac_2", "resistance", "extra_action", "minion", "heal"]


def camp(root, tier=None):
    run("plan_cards.py", "install", "--source", CONTENT, root=root)
    ans = {"party": "Bram, Nessa, Cassian, Ivo (sample party)"}
    if tier:
        ans["difficulty_tier"] = tier
    interview.record(root, "standard", ans)
    init_party(root)


def state(root):
    return read_json(root / "shared" / "state.json")


def put_state(root, st):
    """Edit state.json for a test setup and keep check-state's hash chain happy (tests only)."""
    run("campaign.py", "snapshot", root=root, check=False)
    (root / "shared" / "state.json").write_text(json.dumps(st))


def kill(root, cid, retire=True, reason="fell at the ford"):
    run("campaign.py", "hp", cid, "-60", root=root)
    st = state(root)
    if "dead" not in next(c for c in st["party"] if c["id"] == cid).get("conditions", []):
        run("campaign.py", "condition", cid, "add", "dead", root=root)
    if retire:
        run("campaign.py", "pc-retire", cid, "--reason", reason, root=root)


def replacement(root, new_id="wren", name="Wren"):
    party = json.loads((CONTENT / "party.json").read_text())["party"]
    sheet = dict(next(c for c in party if c["id"] == "ivo"), id=new_id, name=name, pronouns="she/her")
    p = root / f"{new_id}.json"; p.write_text(json.dumps(sheet))
    return p


STATUS = "\n\nstatus line 1\nstatus line 2\nstatus line 3"  # replies end with a 3-line status block; the checkers read the body above it


def bf(root):
    return state(root)["boss_fights"]["FIGHT_03_A"]


class PartySlotTests(unittest.TestCase):  # blocker 1 (N-R4-1)
    def test_death_replacement_revise_gate(self):
        with TempRoot() as root:
            camp(root)
            self.assertEqual(state(root)["party_slots"], 4)
            before = {c: plan_cards.validate(root, c) for c in ("02", "03")}
            kill(root, "ivo")
            self.assertEqual(plan_cards.budget_size(root), 4)
            run("campaign.py", "pc-add", "--sheet", replacement(root), "--reason", "replacement for Ivo", root=root)
            self.assertEqual(plan_cards.built_for_size(root), 4)
            self.assertEqual(plan_cards.budget_size(root), 4)
            self.assertIsNone(plan_cards.undersized_warning(root))
            for c in ("02", "03"):
                errs = plan_cards.validate(root, c)
                self.assertEqual([e for e in errs if e not in before[c] and "Party thoughts" not in e], [], (c, errs))
            # a second death and replacement still counts each slot once
            kill(root, "cassian", reason="lost on the cliff road")
            run("campaign.py", "pc-add", "--sheet", replacement(root, "tobin", "Tobin"), "--reason", "replacement for Cassian", root=root)
            self.assertEqual(plan_cards.built_for_size(root), 4)
            hp_ = root / "h.json"; hp_.write_text(json.dumps(handoff.build(root, "01")))
            try:
                errs = plan_cards.revise(root, "02", str(hp_))
            except SystemExit:
                errs = []
            with TempRoot() as clean:  # the same revise with nobody dead: the replaced party must get the same fight checks
                camp(clean)
                hc = clean / "h.json"; hc.write_text(json.dumps(handoff.build(clean, "01")))
                try:
                    clean_errs = plan_cards.revise(clean, "02", str(hc))
                except SystemExit:
                    clean_errs = []
                clean_probs, _ = card_check.quick(clean, "02")
            self.assertEqual([e for e in errs if e not in clean_errs and "Party thoughts" not in e], [], (errs, clean_errs))
            probs, warns = card_check.quick(root, "02")
            self.assertEqual([p for p in probs if p not in clean_probs and "Party thoughts" not in p], [], (probs, clean_probs))
            self.assertFalse([w for w in warns if "undersized" in w], warns)

    def test_pre_0212_state_counts_replacements_once(self):
        with TempRoot() as root:
            camp(root)
            st = state(root); st.pop("party_slots"); put_state(root, st)
            kill(root, "ivo")
            self.assertEqual(plan_cards.built_for_size(root), 4)  # 3 on the sheet + 1 dead fallen
            run("campaign.py", "pc-add", "--sheet", replacement(root), "--reason", "replacement for Ivo", root=root)
            self.assertEqual(state(root)["party_slots"], 4)
            self.assertEqual(plan_cards.built_for_size(root), 4)

    def test_undersized_warning_during_the_card(self):
        with TempRoot() as root:
            camp(root)
            run("campaign.py", "hp", "ivo", "-60", root=root)
            run("campaign.py", "condition", "ivo", "add", "dead", root=root)
            out = run("campaign.py", "pc-retire", "ivo", "--reason", "fell at the ford", root=root).stdout
            self.assertIn("undersized (3 of 4 PCs)", out)
            self.assertIn("undersized (3 of 4 PCs)", run("campaign.py", "session", "--brief", root=root).stdout)


class BossStageTests(unittest.TestCase):
    def _smash_setup(self, root, fired):
        run("campaign.py", "boss-stage", "FIGHT_03_A", "1", "--card", "03", "--boss-hp", "136", root=root)
        st = state(root)
        st["boss_fights"]["FIGHT_03_A"]["powerups"] = [{"stage": 1, "id": t, "text": t, "roll": None, "xp": 0} for t in fired]
        put_state(root, st)

    def test_single_option_takes_it_without_a_roll(self):  # blocker 2 (the 1d1 crash)
        with TempRoot() as root:
            camp(root)
            self._smash_setup(root, [t for t in TYPES if t != "resistance"])
            n_before = len((root / "shared" / "roll_log.jsonl").read_text().splitlines()) if (root / "shared" / "roll_log.jsonl").exists() else 0
            out = run("campaign.py", "boss-stage", "FIGHT_03_A", "2", "--boss-hp", "100", "--rounds", "2", root=root).stdout
            self.assertIn("the only boost that fits, no roll", out)
            got = [p for p in bf(root)["powerups"] if p["id"] == "resistance"]
            self.assertEqual(len(got), 1)
            self.assertIsNone(got[0]["roll"])
            self.assertEqual(bf(root)["stage"], 2)  # the stage is recorded
            logs = list(root.rglob("roll_log.jsonl"))
            txt = "".join(p.read_text() for p in logs)
            self.assertNotIn("boss power-up table FIGHT_03_A stage 2", txt)

    def test_top_up_heal_only_when_smashing(self):  # balance 5 (owner's call)
        with TempRoot() as root:
            camp(root)
            run("campaign.py", "boss-stage", "FIGHT_03_A", "1", "--card", "03", "--boss-hp", "136", root=root)
            run("campaign.py", "hp", "bram", "-25", root=root); run("campaign.py", "hp", "ivo", "-17", root=root)
            out = run("campaign.py", "boss-stage", "FIGHT_03_A", "2", "--boss-hp", "50", "--rounds", "1", root=root).stdout
            self.assertEqual([p for p in bf(root)["powerups"] if p["id"] == "hp_floor"], [], out)
            self.assertIn("no power-up and no top-up heal", out)
            self.assertEqual(bf(root)["boss_hp"], 50)
        with TempRoot() as root:
            camp(root)
            run("campaign.py", "boss-stage", "FIGHT_03_A", "1", "--card", "03", "--boss-hp", "136", root=root)
            out = run("campaign.py", "boss-stage", "FIGHT_03_A", "2", "--boss-hp", "50", "--rounds", "1", root=root).stdout
            self.assertEqual(len([p for p in bf(root)["powerups"] if p["id"] == "hp_floor"]), 1, out)
            self.assertIn("the party is smashing it", out)

    def test_top_up_heal_counted_at_build_time(self):
        f = {"stages": [{"trigger": "start", "monsters": [{"name": "Ogre", "cr": "2", "count": 1, "hp": 59}, {"name": "Goblin", "cr": "1/4", "count": 2}]},
                        {"trigger": "Ogre at or below 40 HP (40)", "monsters": [{"name": "Goblin", "cr": "1/4", "count": 2}], "carry": [{"name": "Ogre", "count": 1}]},
                        {"trigger": "Ogre at or below 20 HP (20)", "monsters": [{"name": "Goblin", "cr": "1/4", "count": 1}], "carry": [{"name": "Ogre", "count": 1}]}]}
        hp_, xp = plan_cards.floor_heal_hp(f, 4)
        self.assertEqual(hp_, (20 + 32 - 40) + (0 + 32 - 20))
        self.assertGreater(xp, 0)

    def test_rounds_zero_at_the_start_only(self):  # minor W1
        with TempRoot() as root:
            camp(root)
            run("campaign.py", "boss-stage", "FIGHT_03_A", "1", "--card", "03", "--boss-hp", "136", "--rounds", "0", root=root)
            r = run("campaign.py", "boss-stage", "FIGHT_03_A", "2", "--boss-hp", "100", "--rounds", "0", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)
            self.assertNotIn("Traceback", r.stderr)

    def test_guard_rules(self):  # balance 6
        self.assertEqual(difficulty.GUARD_CAP_PER_LEVEL, 8)
        t = (BASE / "supplies/dm-ondemand/CB-DM-BOSS-STAGES.md").read_text()
        self.assertIn("from the moment it starts until the end of its first full round", t)
        self.assertNotIn("can never start before that round ends", t)
        self.assertIn("8 x the party level", t)


class LegacyGuardTests(unittest.TestCase):  # balance 8
    def test_pre_029_card_is_migrated_not_refused(self):
        with TempRoot() as root:
            camp(root, tier="hard")
            body = plan_cards.sealed_sections(plan_cards.card_paths(root, "03")[1].read_text())["FIGHT_03_A"]
            f = json.loads(re.search(r"^fight: (\{.*\})\s*$", body, re.M).group(1))
            lvl = 5
            _, total = plan_cards.stage_report(f, lvl, 4)
            gxp = plan_cards.guard_xp(f, lvl)[0]
            self.assertGreater(gxp, 0)
            deadly = plan_cards.fight_budget({"monsters": [{"name": "x", "cr": "0", "count": 1}], "difficulty": "easy"}, lvl, 4)["thresholds"]["deadly"]
            old = dict(difficulty.TOTAL_CEILING)
            try:
                difficulty.TOTAL_CEILING["hard"] = (total - gxp / 2) / deadly  # over the ceiling only because of the guard
                plan_cards.LEGACY_GUARD["on"] = False
                errs, _ = plan_cards.stage_problems("FIGHT_03_A", f, body, lvl, 4, "hard", True)
                self.assertTrue(any("allows at most" in e for e in errs), errs)
                plan_cards.LEGACY_GUARD["on"] = True
                errs, notes = plan_cards.stage_problems("FIGHT_03_A", f, body, lvl, 4, "hard", True)
                self.assertFalse(any("allows at most" in e for e in errs), errs)
                self.assertTrue(any("Migrated, not refused" in n for n in notes), notes)
                difficulty.TOTAL_CEILING["hard"] = (total - gxp * 2) / deadly  # over even without the guard: still refused
                errs, _ = plan_cards.stage_problems("FIGHT_03_A", f, body, lvl, 4, "hard", True)
                self.assertTrue(any("allows at most" in e for e in errs), errs)
            finally:
                difficulty.TOTAL_CEILING.clear(); difficulty.TOTAL_CEILING.update(old); plan_cards.LEGACY_GUARD["on"] = False

    def test_pinned_version(self):
        with TempRoot() as root:
            camp(root)
            run("lifecycle.py", "init", "--campaign-id", "t-01", "--cards", "3", root=root, check=False)
            lp = root / "builder" / "lifecycle.json"
            if not lp.exists():
                self.skipTest("no lifecycle file in this layout")
            lc = json.loads(lp.read_text())
            lc["supplies_version"] = "0.2.8"; lp.write_text(json.dumps(lc))
            self.assertTrue(plan_cards._pinned_before(root, (0, 2, 9)))
            lc["supplies_version"] = "0.2.12"; lp.write_text(json.dumps(lc))
            self.assertFalse(plan_cards._pinned_before(root, (0, 2, 9)))


class ItemTests(unittest.TestCase):  # blocker 3
    def test_stack_counts_are_real(self):
        with TempRoot() as root:
            camp(root)
            out = run("campaign.py", "item-add", "nessa", "Potion of Healing", "--qty", "2", root=root).stdout
            self.assertIn("x2", out); self.assertIn("now has 2 usable", out)
            self.assertIn("1 left", run("campaign.py", "use-item", "nessa", "Potion of Healing", root=root).stdout)
            out = run("campaign.py", "use-item", "nessa", "Potion of Healing", root=root).stdout
            self.assertIn("0 left", out); self.assertNotIn("0/1", out)
            r = run("campaign.py", "use-item", "nessa", "Potion of Healing", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("already expended", r.stdout + r.stderr)

    def test_mage_armor_wording(self):  # minor
        with TempRoot() as root:
            camp(root)
            out = run("campaign.py", "buff-add", "cassian", "Mage Armor", "--ac", "14", root=root).stdout
            self.assertIn("AC set to 14", out)


class WipeStopTests(unittest.TestCase):  # blocker 4
    def test_stop_runs_on_any_card_after_a_wipe(self):
        with TempRoot() as root:
            camp(root)
            run("lifecycle.py", "init", "--campaign-id", "t-01", "--cards", "3", root=root, check=False)
            lp = root / "builder" / "lifecycle.json"
            lc = json.loads(lp.read_text())
            lc["journal"].append({"step": "VALIDATED", "card": "02", "at": "2026-12-12T16:00:00"})
            lp.write_text(json.dumps(lc))
            r = run("lifecycle.py", "campaign-end", "--choice", "stop", "--reason", "test", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)  # no wipe: still refused before the last card
            for cid in ("bram", "nessa", "cassian", "ivo"):
                run("campaign.py", "hp", cid, "-60", root=root)
            run("campaign.py", "wipe-choice", "--choice", "end", "--by", "player: end it here", root=root)
            r = run("lifecycle.py", "campaign-end", "--choice", "extend", "--reason", "test", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)
            out = run("lifecycle.py", "campaign-end", "--choice", "stop", "--reason", "the player ended it after the wipe", root=root).stdout
            self.assertIn("STOPPED", out)


class CheckerTests(unittest.TestCase):  # minor: text checkers
    def test_clock_words(self):
        with TempRoot() as root:
            camp(root)  # Day 1, 16:00 (afternoon)
            w = lambda s, k="play": reply_check.clock_warnings(root, s + STATUS, k)  # noqa: E731
            self.assertEqual(w("Sunset is about two hours off, Bram says."), [])
            self.assertEqual(w("Rest first and climb at dawn, the guide says."), [])
            self.assertTrue(w("The sun hangs low and red over the fields."))
            self.assertTrue(w("It is close to midday when they reach the gate."))
            self.assertEqual(w("Those come back after a long rest, a full night's sleep."), [])
            self.assertTrue(w("The next morning they bury the dead and ride home.", "epilogue"))

    def test_epilogue_memorial_and_dying(self):
        with TempRoot() as root:
            camp(root)
            kill(root, "ivo")
            self.assertEqual(reply_check.epilogue_problems(root, "They set a small plaque with Ivo's name by the well and walk home together." + STATUS), [])
            self.assertTrue(reply_check.epilogue_problems(root, "Ivo walks home with them, laughing." + STATUS))
            cur = next(c for c in state(root)["party"] if c["id"] == "bram")["hp"]["cur"]
            run("campaign.py", "hp", "bram", f"-{cur}", root=root)  # Bram at exactly 0 HP: dying, not dead
            self.assertTrue(any("dying" in p for p in reply_check.epilogue_problems(root, "The road home is quiet." + STATUS)))

    def test_travel_leg_named(self):
        with TempRoot() as root:
            camp(root)
            import traveltime as TT
            here = state(root)["location"]["place"]
            row = next(r for r in TT.rows(root) if here in r[:2] and r[2].endswith("h"))
            there = row[1] if row[0] == here else row[0]
            hrs = TT.to_hours(row[2]); words = {1: "an hour", 2: "two hours", 3: "three hours", 4: "four hours", 5: "five hours"}
            if int(hrs) not in words:
                self.skipTest("no short foot leg in the sample chart")
            good = f"{there} is {words[int(hrs)]} on foot from here."
            self.assertEqual(reply_check.travel_warnings(root, good + STATUS), [])
            bad_n = 1 if int(hrs) > 2 else 5
            self.assertTrue(reply_check.travel_warnings(root, f"{there} is {words[bad_n]} on foot from here." + STATUS))

    def test_pronouns_keep_the_fallen(self):
        with TempRoot() as root:
            camp(root)
            kill(root, "nessa")
            text = "Nessa fell at the ford.\nThe rain kept on.\nBram says the priest might raise her later."
            probs, _ = pronouns.check_full(text, pronouns.registry(root), pronouns.gone_names(root))
            self.assertEqual(probs, [])
            far = "Bram stands by the fire.\nHe says they might raise her later."
            probs, warns = pronouns.check_full(far, pronouns.registry(root), pronouns.gone_names(root))
            self.assertEqual(probs, [])
            self.assertTrue(any("fallen Nessa" in w for w in warns), warns)


class DiceAndKitTests(unittest.TestCase):
    def test_no_crit_off_a_save(self):  # minor B5
        with TempRoot() as root:
            camp(root)
            s = dice.record(root, "1d20+2", "spider DEX save vs Burning Hands", forced=[20])
            d = dice.record(root, "3d6", "Burning Hands damage", for_id=s["id"])
            self.assertEqual(d["notation"], "3d6")
            a = dice.record(root, "1d20+5", "Bram longsword attack", forced=[20])
            d2 = dice.record(root, "1d8+3", "Bram longsword damage", for_id=a["id"])
            self.assertNotEqual(d2["notation"], "1d8+3")

    def test_kit_reads_the_right_die(self):  # minor B7
        t = (BASE / "supplies/dm-ondemand/CB-DM-DEATH-AND-RETCON.md").read_text()
        self.assertIn("Don't throw the dice away", t)

    def test_gate_on_a_card_not_installed(self):  # minor B6
        with TempRoot() as root:
            camp(root)
            r = run("card_check.py", "gate", "--card", "04", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("not installed", r.stdout + r.stderr)
            self.assertNotIn("Traceback", r.stderr)

    def test_swarm_crit(self):  # minor N-R4-6
        import srd_data as D
        self.assertEqual(plan_cards.crit_max(D.MONSTERS["Swarm of Rats"]["stat"]), 24)

    def test_thread_text_once(self):  # minor N-R4-7
        with TempRoot() as root:
            camp(root)
            run("campaign.py", "thread-add", "T-01", "Stop the raiders.", "--type", "main", root=root)
            r = run("campaign.py", "thread-add", "T-02", "Stop the raiders.", "--type", "main", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)
            self.assertEqual(len(state(root)["open_threads"]), 1)

    def test_no_warn_warning(self):  # minor
        with TempRoot() as root:
            camp(root)
            kill(root, "ivo")
            dice.record(root, "1d20", "Bram Perception check")
            out = run("handoff.py", "write", "--card", "01", root=root, check=False).stdout
            self.assertNotIn("WARN: WARNING:", out)

    def test_version(self):
        self.assertIn("v0.2.12", (BASE / "builder/INSTRUCTIONS.md").read_text())
        self.assertEqual(json.loads((BASE / "supplies/manifest.json").read_text())["supplies_version"], "0.2.12")


class BrutalRebalanceTests(unittest.TestCase):  # balance 7
    def test_new_brutal_limits(self):
        self.assertEqual(difficulty.TOTAL_CEILING["brutal"], 2.25)
        self.assertEqual(difficulty.STAGE1_BANDS["brutal"], ("hard", "deadly"))
        for t_ in ("easy", "normal", "hard"):  # nothing else moved
            self.assertEqual(difficulty.TOTAL_CEILING[t_], {"easy": 1.2, "normal": 1.4, "hard": 1.8}[t_])

    def test_old_brutal_campaign_keeps_its_ceiling(self):
        self.assertEqual(plan_cards.ceiling_factor("brutal", legacy=True), 2.6)
        self.assertEqual(plan_cards.ceiling_factor("brutal", legacy=False), 2.25)
        self.assertEqual(plan_cards.ceiling_factor("hard", legacy=True), 1.8)

    def test_stage1_may_be_hard_on_brutal(self):
        f = {"stages": [{"trigger": "start", "monsters": [{"name": "Ogre", "cr": "2", "count": 1}, {"name": "Orc", "cr": "1/2", "count": 3}]},
                        {"trigger": "Ogre at or below 30 HP (30)", "monsters": [{"name": "Bugbear", "cr": "1", "count": 3}], "carry": [{"name": "Ogre", "count": 1}]}]}
        body = "Stage 1: x\nStage 2: y\nClever-play levers (stage 1): a\nClever-play levers (stage 2): b\nWinnable path (stage 1): c\nWinnable path (stage 2): d\n"
        errs, _ = plan_cards.stage_problems("FIGHT_09_B", f, body, 4, 4, "brutal", True)
        self.assertFalse([e for e in errs if "stage 1: roster" in e and "must be" in e], errs)
        # a Medium stage 1 is still refused on brutal
        f["stages"][0]["monsters"][1]["count"] = 2
        errs, _ = plan_cards.stage_problems("FIGHT_09_B", f, body, 4, 4, "brutal", True)
        self.assertTrue([e for e in errs if "stage 1: roster" in e and "medium" in e], errs)


if __name__ == "__main__":
    unittest.main()
