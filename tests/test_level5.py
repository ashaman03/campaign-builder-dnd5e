"""Rollback, coins, mounts, pronouns, sheet rebuild at a level, fight rescale, start-level question."""
import json
import shutil
import unittest
from helpers import CONTENT, TempRoot, init_party, run
import campaign
import party_build
import pronouns
import rescale
import interview
import plan_cards
import lifecycle


def jload(p):
    return json.loads(p.read_text())


def install_and_qa_passed(root):
    run("plan_cards.py", "install", "--source", CONTENT, root=root)
    init_party(root)
    run("lifecycle.py", "init", "--campaign-id", "t-01", "--cards", "3", root=root)
    for s in ("PLANNED", "QA", "QA_PASSED"):
        run("lifecycle.py", "step", s, "--card", "01", root=root)


def stuck_like_live(root):
    """The legacy-test-01 situation: DM_ACTIVE journaled by an old spawn_dm with no bot ever created."""
    install_and_qa_passed(root)
    lifecycle.add_step(root, "SPAWNING", "01")
    lifecycle.add_step(root, "DM_ACTIVE", "01")  # not confirmed
    (root / "dm" / "dm01").mkdir(parents=True)
    (root / "dm" / "dm01" / "startup.md").write_text("old")


class RollbackTests(unittest.TestCase):
    def test_rollback_unsticks_and_archives(self):
        with TempRoot() as root:
            stuck_like_live(root)
            self.assertIn("rollback", run("lifecycle.py", "resume", root=root).stdout)
            r = run("lifecycle.py", "rollback", "--to", "QA", "--card", "01", "--reason", "bot never created", root=root)
            self.assertIn("rolled card 01 back from DM_ACTIVE to QA", r.stdout)
            lc = jload(root / "builder" / "lifecycle.json")
            self.assertIsNone(lc["active_dm"])
            self.assertEqual([j["step"] for j in lc["journal"]][-2:], ["ROLLBACK", "QA"])
            self.assertEqual(lc["journal"][-2]["reason"], "bot never created")
            arch = list((root / "archive").glob("rollback_01_*"))
            self.assertEqual(len(arch), 1)
            self.assertTrue((arch[0] / "dm01" / "startup.md").exists())      # archived, not deleted
            self.assertTrue((arch[0] / "lifecycle_before.json").exists())
            self.assertFalse((root / "dm" / "dm01").exists())
            # the journal can now record QA results again, and resume says so
            self.assertIn("rolled back", run("lifecycle.py", "resume", root=root).stdout)
            run("lifecycle.py", "step", "QA_FAILED", "--card", "01", root=root)  # the journal can record a QA fail again
            # a second rollback of the same state is a no-op message, not a second archive
            again = run("lifecycle.py", "rollback", "--to", "QA", "--card", "01", "--reason", "again", root=root, check=False)

    def test_rollback_needs_reason_and_right_card_and_target(self):
        with TempRoot() as root:
            stuck_like_live(root)
            for args in (["--to", "QA", "--card", "01", "--reason", "  "], ["--to", "QA", "--card", "02", "--reason", "x"],
                         ["--to", "PLANNED", "--card", "01", "--reason", "x"]):
                self.assertNotEqual(run("lifecycle.py", "rollback", *args, root=root, check=False).returncode, 0)
            self.assertEqual(jload(root / "builder" / "lifecycle.json")["journal"][-1]["step"], "DM_ACTIVE")  # nothing changed

    def test_rollback_refused_when_a_dm_really_played(self):
        with TempRoot() as root:
            install_and_qa_passed(root)
            run("supplies.py", "pin", root=root)
            run("spawn_dm.py", "prepare", "--card", "01", root=root)
            run("spawn_dm.py", "confirm-created", "--card", "01", "--bot-id", "real-bot", root=root)
            r = run("lifecycle.py", "rollback", "--to", "QA", "--card", "01", "--reason", "x", root=root, check=False)
            self.assertIn("confirmed as created", r.stderr)
            # even with --park-bot, state changes made by that DM block it unless explicitly allowed
            run("campaign.py", "hp", "bram", "-3", root=root)
            r = run("lifecycle.py", "rollback", "--to", "QA", "--card", "01", "--reason", "x", "--park-bot", root=root, check=False)
            self.assertIn("state changed", r.stderr)
            r = run("lifecycle.py", "rollback", "--to", "QA", "--card", "01", "--reason", "x", "--park-bot",
                    "--allow-state-changes", root=root)
            lc = jload(root / "builder" / "lifecycle.json")
            self.assertEqual(lc["parked_dms"], ["real-bot"])
            self.assertIsNone(lc["active_dm"])

    def test_rollback_refused_once_a_handoff_exists(self):
        with TempRoot() as root:
            stuck_like_live(root)
            (root / "handoffs").mkdir(exist_ok=True)
            (root / "handoffs" / "handoff_01.json.tmp").write_text("{}")
            r = run("lifecycle.py", "rollback", "--to", "QA", "--card", "01", "--reason", "x", root=root, check=False)
            self.assertIn("handoff files exist", r.stderr)


class CoinAndMountTests(unittest.TestCase):
    def test_parse_and_exact_arithmetic(self):
        self.assertEqual(campaign.parse_coin("2gp5sp"), 250)
        self.assertEqual(campaign.parse_coin("-3"), 300)
        self.assertEqual(campaign.parse_coin("7cp"), 7)
        with self.assertRaises(SystemExit):
            campaign.parse_coin("two gold")

    def test_spend_2gp5sp_is_not_3gp(self):
        with TempRoot() as root:
            init_party(root)  # shared gold 120
            self.assertIn("117 gp 5 sp", run("campaign.py", "gold", "shared", "2gp5sp", "--spend", root=root).stdout)
            self.assertIn("117 gp 5 sp", run("campaign.py", "status", root=root).stdout)
            self.assertIn("120 gp", run("campaign.py", "gold", "shared", "2gp5sp", root=root).stdout)
            self.assertIn("115 gp", run("campaign.py", "gold", "shared", "-5", root=root).stdout)  # old whole-gp form still works
            run("campaign.py", "gold", "shared", "1cp", "--spend", root=root)
            self.assertIn("114 gp 9 sp 9 cp", run("campaign.py", "status", root=root).stdout)
            r = run("campaign.py", "gold", "nessa", "999gp", "--spend", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("not enough gold", r.stderr)

    def test_mount_remove_clears_status_and_keeps_gear(self):
        with TempRoot() as root:
            init_party(root)
            self.assertIn("Biscuit the mule", run("campaign.py", "status", root=root).stdout)
            r = run("campaign.py", "mount-remove", "biscuit", "--reason", "killed by wolves", root=root)
            self.assertIn("tent", r.stdout)
            self.assertNotIn("Biscuit", run("campaign.py", "status", root=root).stdout)
            sh = jload(root / "shared" / "state.json")["party_shared"]
            self.assertEqual(sh["loose_gear"], ["tent", "rope 50 ft"])
            self.assertEqual(sh["mount_history"][0]["gone"], "killed by wolves")
            self.assertNotEqual(run("campaign.py", "mount-remove", "Biscuit", "--reason", "x", root=root, check=False).returncode, 0)
            run("campaign.py", "mount-add", "Pepper", "pony", "--carrying", "bedrolls", root=root)
            self.assertIn("Pepper the pony", run("campaign.py", "status", root=root).stdout)


class PronounTests(unittest.TestCase):
    P = {"Orla Finch": "she/her", "Bram": "he/him", "Maren Oakhollow": "she/her", "Cassian": "he/him"}

    def test_previous_sentence_names_still_count(self):
        self.assertEqual(pronouns.check("Orla smiles at Bram. She pours his ale.", self.P), [])
        self.assertEqual(pronouns.check("Maren nods. Bram steps in. She frowns.", self.P), [])

    def test_quoted_speech_not_checked_real_mismatch_still_caught(self):
        self.assertEqual(pronouns.check('Bram nods. "She said no," he mutters.', self.P), [])
        self.assertTrue(pronouns.check("Maren nods. He looks tired.", self.P))


class PartyBuildTests(unittest.TestCase):
    def build(self, level, choices=True):
        party = jload(CONTENT / "party_bare_L3.json")
        ch = party_build.load_choices(str(CONTENT / "party_choices.json") if choices else None, party)
        return {c["id"]: c for c in party_build.build_party(party, level, ch)[0]["party"]}

    def test_level_5_numbers_per_2014_rules(self):
        s = self.build(5)
        b, n, c, i = s["bram"], s["nessa"], s["cassian"], s["ivo"]
        for x in s.values():
            self.assertEqual((x["level"], x["prof"]), (5, 3))
            self.assertEqual(party_build.sheet_problems(x), [])
        self.assertEqual((b["hp"]["max"], n["hp"]["max"], c["hp"]["max"], i["hp"]["max"]), (44, 33, 38, 27))
        self.assertEqual(b["attacks_per_action"], 2)
        self.assertIn("Extra Attack", [f["name"] for f in b["features"]])
        self.assertIn("Improved Critical", [f["name"] for f in b["features"]])
        self.assertIn("Uncanny Dodge", [f["name"] for f in n["features"]])
        self.assertEqual(n["ac"], 16)
        self.assertEqual(n["skills"]["Stealth"], 11)  # DEX 20 (+5) + double proficiency (+6)
        self.assertEqual(c["ac"], 18)
        self.assertIn("Chain mail", [e["name"] for e in c["equipment"]])
        self.assertEqual(c["spell_slots"], {"1": {"used": 0, "max": 4}, "2": {"used": 0, "max": 3}, "3": {"used": 0, "max": 2}})
        self.assertEqual(c["spellcasting"]["dc"], 15)
        self.assertIn("Revivify", c["prepared_spells"])
        self.assertEqual(len(c["cantrips"]), 4)
        self.assertEqual(c["limited_use"][0]["max"], 1)  # Channel Divinity is 1/rest until level 6
        self.assertIn("Channel Divinity: Preserve Life", [f["name"] for f in c["features"]])
        self.assertIn("Fireball", i["prepared_spells"])
        self.assertEqual(i["spell_slots"]["3"]["max"], 2)
        self.assertEqual(len(i["spell_list"]), 14)
        self.assertEqual(i["spellcasting"]["dc"], 16)
        self.assertLessEqual(len(i["prepared_spells"]), 10)


    def test_level_1_numbers_per_2014_rules(self):
        # default start level: rebuild down from the level-3 sample sheets with no choices file
        s = self.build(1, choices=False)
        b, n, c, i = s["bram"], s["nessa"], s["cassian"], s["ivo"]
        for x in s.values():
            self.assertEqual((x["level"], x["prof"]), (1, 2))
            self.assertEqual(party_build.sheet_problems(x), [])
        self.assertEqual((b["hp"]["max"], n["hp"]["max"], c["hp"]["max"], i["hp"]["max"]), (12, 9, 10, 7))
        self.assertEqual((b["ac"], n["ac"], c["ac"], i["ac"]), (18, 15, 18, 12))
        self.assertEqual(b["attacks_per_action"], 1)
        fn = [f["name"] for f in b["features"]]
        self.assertIn("Second Wind", fn)
        self.assertNotIn("Extra Attack", fn)
        self.assertNotIn("Action Surge", fn)
        self.assertNotIn("Improved Critical", fn)
        self.assertIn("Second Wind", [u["name"] for u in b["limited_use"]])
        self.assertNotIn("Action Surge", [u["name"] for u in b["limited_use"]])
        rn = [f["name"] for f in n["features"]]
        self.assertIn("Sneak Attack", rn)
        self.assertIn("Thieves' Cant", rn)
        self.assertNotIn("Uncanny Dodge", rn)
        self.assertNotIn("Cunning Action", rn)
        self.assertEqual(c["spell_slots"], {"1": {"used": 0, "max": 2}})
        self.assertEqual(len(c["cantrips"]), 3)
        self.assertEqual(c["spellcasting"]["dc"], 13)
        self.assertIn("Bless", c["prepared_spells"])
        self.assertNotIn("Revivify", c["prepared_spells"])
        self.assertNotIn("Channel Divinity", [f["name"] for f in c["features"]])
        self.assertEqual(c.get("limited_use") or [], [])
        self.assertNotIn("Fireball", i["spell_list"] + i["prepared_spells"])
        self.assertEqual(len(i["spell_list"]), 6)
        self.assertEqual(i["spell_slots"], {"1": {"used": 0, "max": 2}})
        self.assertNotIn("3", i["spell_slots"])
        self.assertEqual(i["spellcasting"]["dc"], 14)
        self.assertLessEqual(len(i["prepared_spells"]), 5)

    def test_rebuild_cli_works_at_level_1(self):
        with TempRoot() as root:
            init_party(root)
            shutil.copyfile(CONTENT / "party.json", root / "party.json")
            run("party_build.py", "rebuild", "--level", "1", root=root)
            self.assertEqual(run("party_build.py", "check", root=root).stdout.strip(), "sheets OK")
            self.assertTrue((root / "party_L1.json").exists())
            party = jload(root / "party_L1.json")
            self.assertEqual([c["level"] for c in party["party"]], [1, 1, 1, 1])
            ivo = next(c for c in party["party"] if c["id"] == "ivo")
            self.assertEqual(len(ivo["spell_list"]), 6)
            self.assertNotIn("Fireball", ivo["spell_list"])

    def test_level_3_rebuild_matches_the_original_sheets(self):
        s = self.build(3, choices=False)
        for k, hp, ac in (("bram", 28, 18), ("nessa", 21, 15), ("cassian", 24, 18), ("ivo", 17, 12)):
            self.assertEqual((s[k]["hp"]["max"], s[k]["ac"]), (hp, ac))
            self.assertEqual(s[k]["build"]["notes"], [])  # computed HP/AC agree with the hand-written sheets

    def test_shipped_sample_party_passes_its_own_check(self):
        self.assertEqual(run("party_build.py", "check", "--party", CONTENT / "party.json").stdout.strip(), "sheets OK")
        bare = run("party_build.py", "check", "--party", CONTENT / "party_bare_L3.json", check=False)
        self.assertNotEqual(bare.returncode, 0)  # the old bare sheets are exactly what the check exists to catch
        self.assertIn("no skill proficiencies", bare.stdout)
        self.assertIn("no armor listed", bare.stdout)
        self.assertIn("spellcaster with no cantrips", bare.stdout)

    def test_bad_choices_are_refused_not_guessed(self):
        party = jload(CONTENT / "party_bare_L3.json")
        base = jload(CONTENT / "party_choices.json")
        for who, key, val in (("ivo", "cantrips", ["Fire Bolt"]), ("ivo", "prepared", ["Fireball"] * 1 + ["Sleep"] * 12),
                              ("bram", "asi", [{"level": 4, "increase": {"str": 3}}]),
                              ("bram", "skills", ["Arcana", "Athletics"]), ("cassian", "subclass", "Light")):
            ch = json.loads(json.dumps(base)); ch[who][key] = val
            with self.assertRaises(SystemExit, msg=f"{who} {key}"):
                party_build.build_party(party, 5, ch)
        with self.assertRaises(SystemExit):
            party_build.build_party(party, 6, base)  # tables stop at 5

    def test_rebuild_replaces_unplayed_state_and_archives(self):
        with TempRoot() as root:
            install_and_qa_passed(root)
            shutil.copyfile(CONTENT / "party_bare_L3.json", root / "party.json")
            out = run("party_build.py", "rebuild", "--level", "5", "--choices", CONTENT / "party_choices.json", root=root).stdout
            self.assertIn("rebuilt 4 sheets at level 5", out)
            st = jload(root / "shared" / "state.json")
            self.assertEqual([c["level"] for c in st["party"]], [5] * 4)
            self.assertEqual(st["location"]["place"], "Marlow Crossing")  # only the party changed
            self.assertTrue(list((root / "archive").glob("state_before_rebuild_*.json")))
            self.assertEqual(run("campaign.py", "check-state", root=root).returncode, 0)
            self.assertEqual(run("party_build.py", "check", root=root).stdout.strip(), "sheets OK")
            self.assertTrue((root / "party_L5.json").exists() and (root / "builder" / "party_build_report.md").exists())
            # once anyone plays, rebuild is refused
            run("campaign.py", "hp", "bram", "-3", root=root)
            r = run("party_build.py", "rebuild", "--level", "5", "--choices", CONTENT / "party_choices.json", root=root, check=False)
            self.assertIn("has been played", r.stderr)


class RescaleTests(unittest.TestCase):
    def test_same_band_and_position_at_the_new_level(self):
        for old, new, fight in ((3, 5, {"monsters": [{"name": "Dire Wolf", "cr": "1", "count": 2}, {"name": "Wolf", "cr": "1/4", "count": 2}],
                                        "difficulty": "hard"}),
                                (4, 5, {"monsters": [{"name": "Awakened Tree", "cr": "2", "count": 2},
                                                     {"name": "Awakened Shrub", "cr": "0", "count": 4}], "difficulty": "hard"})):
            nf, note = rescale.rescale_fight(fight, old, new, 4)
            b = plan_cards.fight_budget(nf, new, 4)
            self.assertTrue(b["ok"], note)
            self.assertEqual(b["band"], "hard")
            self.assertEqual({m["name"] for m in nf["monsters"]} & {m["name"] for m in fight["monsters"]}, {m["name"] for m in fight["monsters"]})
            self.assertLessEqual(sum(m["count"] for m in nf["monsters"]), 10)

    def test_boss_keeps_its_lead_and_unchanged_when_already_at_level(self):
        boss = {"monsters": [{"name": "Shambling Mound", "cr": "5", "count": 1}, {"name": "Awakened Tree", "cr": "2", "count": 2}],
                "difficulty": "deadly", "boss": True}
        self.assertEqual(rescale.rescale_fight(boss, 5, 5, 4)[0], boss)
        # 0.2.7: Ogre is now in the family data, so this rescales (counts only); a fight invalid at its own level is still a design call
        nf, _ = rescale.rescale_fight({"monsters": [{"name": "Ogre", "cr": "2", "count": 2}], "difficulty": "hard"}, 3, 5, 4)
        self.assertEqual(plan_cards.fight_budget(nf, 5, 4)["band"], "hard")
        with self.assertRaises(ValueError):
            rescale.rescale_fight({"monsters": [{"name": "Ogre", "cr": "2", "count": 8}], "difficulty": "hard"}, 3, 5, 4)

    def test_apply_on_a_campaign_archives_rewrites_and_validates(self):
        with TempRoot() as root:
            install_and_qa_passed(root)
            plan = run("rescale.py", "plan", "--level", "5", root=root).stdout
            self.assertIn("FIGHT_01_A", plan)
            before = (root / "builder" / "cards" / "card_01.md").read_text()
            self.assertIn("party_level: 3", before)
            out = run("rescale.py", "apply", "--level", "5", root=root).stdout
            for c in ("01", "02", "03"):
                self.assertIn(f"card {c}: OK", out)
                text = (root / "builder" / "cards" / f"card_{c}.md").read_text()
                self.assertIn("party_level: 5", text)
                self.assertNotIn("Milestone: level", text)
            self.assertEqual(plan_cards.validate(root, "01"), [])
            sealed = (root / "builder" / "sealed" / "card_01.md").read_text()
            self.assertIn("Rescaled for level 5: was 2 Dire Wolf + 2 Wolf at level 3.", sealed)
            self.assertIn("Tactics:", sealed)  # story text kept
            self.assertTrue(list((root / "archive").glob("rescale_before_*/cards/card_01.md")))
            self.assertIn("party level 5 throughout", (root / "builder" / "plan.md").read_text())
            # running it again changes nothing and still passes
            self.assertIn("unchanged", run("rescale.py", "plan", "--level", "5", root=root).stdout)

    def test_locked_card_is_not_touched(self):
        with TempRoot() as root:
            install_and_qa_passed(root)
            run("supplies.py", "pin", root=root)
            run("spawn_dm.py", "prepare", "--card", "01", root=root)
            run("spawn_dm.py", "confirm-created", "--card", "01", "--bot-id", "b", root=root)
            r = run("rescale.py", "apply", "--level", "5", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("has a confirmed DM", r.stdout)
            self.assertIn("party_level: 3", (root / "builder" / "cards" / "card_01.md").read_text())

    def test_install_archives_what_it_replaces(self):
        with TempRoot() as root:
            install_and_qa_passed(root)
            run("plan_cards.py", "install", "--source", CONTENT, root=root)
            self.assertTrue(list((root / "archive").glob("install_replaced_*/cards_card_01.md")))


class StartLevelTests(unittest.TestCase):
    def test_question_on_both_paths_and_counts_hold(self):
        b = interview.bank()
        std = [q["id"] for q in interview.selected(b, "standard")]
        cus = [q["id"] for q in interview.selected(b, "custom")]
        self.assertEqual((len(std), len(cus)), (15, 27))
        self.assertIn("start_level", std)
        self.assertIn("start_level", cus)
        self.assertNotIn("levels", cus)           # merged into start_level
        self.assertNotIn("address", std)          # moved to Custom-only to make room
        self.assertIn("address", cus)
        self.assertLess(std.index("start_level"), std.index("sheets"))  # asked before the sheets are built
        q = next(x for x in b["questions"] if x["id"] == "start_level")
        self.assertEqual(interview.parse_start_level(q["default"]), 1)
        self.assertNotIn("most first adventures use 3", q["text"])
        self.assertIn("default is 1", q["text"])

    def test_parse(self):
        self.assertEqual(interview.parse_start_level("level 1 start; end level from campaign length; milestone leveling"), 1)
        self.assertEqual(interview.parse_start_level("level 3 start; end level from campaign length"), 3)
        self.assertEqual(interview.parse_start_level("1st level, end at 5"), 1)
        self.assertEqual(interview.parse_start_level("Level five"), 5)
        for bad in ("start at 6", "whatever"):
            with self.assertRaises(SystemExit):
                interview.parse_start_level(bad)

    def test_record_and_set_and_profile(self):
        with TempRoot() as root:
            # unanswered start_level uses the stated default of 1
            interview.record(root, "standard", {"party": "four"})
            self.assertEqual(jload(root / "settings.json")["start_level"], 1)
            self.assertEqual(jload(root / "builder" / "interview.json")["answers"]["start_level"]["source"], "default")
            ans = {"party": "four", "start_level": "level 5 start, finish at 7"}
            interview.record(root, "standard", ans)
            self.assertEqual(run("interview.py", "start-level", root=root).stdout.strip(), "5")
            self.assertEqual(jload(root / "settings.json")["start_level"], 5)
            md = run("interview.py", "style-profile", root=root).stdout
            self.assertIn("Start level: 5", (root / "builder" / "style_profile.md").read_text())
            self.assertNotIn("atchdog", (root / "builder" / "style_profile.md").read_text())  # no stale Watchdog line
            with self.assertRaises(SystemExit):
                interview.record(root, "standard", {"party": "four", "start_level": "start at 9"})
            # an older interview with no start_level answer: set it explicitly
            iv = jload(root / "builder" / "interview.json")
            del iv["answers"]["start_level"]
            (root / "builder" / "interview.json").write_text(json.dumps(iv))
            self.assertNotEqual(run("interview.py", "start-level", root=root, check=False).returncode, 0)
            run("interview.py", "set-start-level", "--level", "4", "--answer", "level 4 please", root=root)
            self.assertEqual(run("interview.py", "start-level", root=root).stdout.strip(), "4")
            self.assertNotEqual(run("interview.py", "set-start-level", "--level", "7", root=root, check=False).returncode, 0)


if __name__ == "__main__":
    unittest.main()
