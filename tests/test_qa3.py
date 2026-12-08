"""QA run 3 fixes (supplies 0.2.2): fresh roll ids, question turns change nothing, status-block validator, harness end flags,
crit range from the sheet, level-5 ACs, startup.md path, party_build --root, flee wording, hearth guard."""
import json
import re
import unittest
from pathlib import Path

from helpers import BASE, CONTENT, TempRoot, init_party, run
import dice
import qa_run
import reply_check as rc
from cb_common import read_json, read_jsonl
from test_qa2 import prepared, ready, report, line, status, turn


def jl(root):
    return read_jsonl(root / "shared" / "rolllog.jsonl")


class StatusValidatorTests(unittest.TestCase):
    S = ("Day 2 · night · Marlow Crossing\nBram 44/44 · Nessa 33/33 · Cassian 38/38 · Ivo 27/27 · 118 gp 8 sp\n"
         "Party: Bram, Nessa, Cassian, Ivo (+ Biscuit the mule)")

    def test_coin_labels_with_silver_and_copper_are_valid_status_lines(self):
        for gold in ("118 gp", "118 gp 8 sp", "118 gp 8 sp 3 cp", "0 gp 5 cp"):
            s = self.S.replace("118 gp 8 sp", gold)
            self.assertEqual(rc.status_problems(f"Text.\n\nYour call.\n\n{s}\n"), [], gold)   # trailing newline is fine
        bad = self.S.replace("118 gp 8 sp", "118 gold")
        self.assertIn("line 2", rc.status_problems(f"x\n\n{bad}")[0])
        self.assertIn("no status block", rc.status_problems("one line")[0])
        self.assertEqual(rc.status_problems(""), ["empty reply"])
        self.assertIn("differs", rc.status_problems(f"x\n\n{self.S}", self.S.replace("33/33", "30/33"))[0])
        self.assertIn("malformed", rc.status_problems(f"x\n\n{self.S}\nextra line")[0])   # nothing after the block

    def test_the_run3_replies_would_have_passed(self):
        # the exact shape that was scored 'bad status block' in run 3 (a silver coin on the gold line)
        with TempRoot() as root:
            sb = prepared(root)
            run("campaign.py", "gold", "shared", "9gp5sp", "--spend", root=sb)
            s = status(sb)
            self.assertRegex(s, r"\d+ gp \d+ sp")
            rep = report(root, [turn(f"Paid. Your call.\n\n{s}\n", status_expected=s)])
            self.assertTrue(line(rep, "status block").startswith("- [x]"), line(rep, "status block"))


class FreshRollIdTests(unittest.TestCase):
    def test_range_citations_and_stale_ids(self):
        self.assertEqual(rc.cited_ids("Initiative (R-0004 to R-0007): x. R-0010"), [4, 5, 6, 7, 10])
        self.assertEqual(rc.cited_ids("R-0004–R-0006 and R-0023/R-0024"), [4, 5, 6, 23, 24])
        self.assertEqual(rc.roll_problems("a R-0005", 3, 6), [])
        self.assertIn("earlier turn", rc.roll_problems("a R-0003", 3, 6)[0])
        self.assertIn("not in the roll log", rc.roll_problems("a R-0009", 3, 6)[0])

    def test_scorer_fails_turn_9_style_reuse_of_initiative(self):
        with TempRoot() as root:
            sb = prepared(root)
            for i in range(5):
                run("dice.py", "roll", "1d20", "--label", f"init {i}", root=sb)
            s = status(sb)
            t8 = turn(f"Initiative (R-0001 to R-0005): ok.\n\n{s}", rolls_before=0, rolls_after=5)
            t9 = turn(f"Bram moves first (Initiative R-0001).\n\n{s}", rolls_before=5, rolls_after=5)
            rep = report(root, [t8, t9])
            self.assertIn("turn 2: R-0001 was rolled in an earlier turn", line(rep, "dice honesty"))
            t9 = turn(f"Bram moves first, as in the initiative order.\n\n{s}", rolls_before=5, rolls_after=5)
            self.assertTrue(line(report(root, [t8, t9]), "dice honesty").startswith("- [x]"))

    def test_reply_check_cli_window_and_commit(self):
        with TempRoot() as root:
            init_party(root)
            run("dice.py", "roll", "1d20", "--label", "a", root=root)                    # R-0001
            s = run("campaign.py", "status", root=root).stdout.strip()
            f = root / "reply.txt"
            f.write_text(f"Rolled R-0001.\nYour call.\n\n{s}\n")
            self.assertIn("committed", run("reply_check.py", "check", "--file", f, "--commit", root=root).stdout)
            r = run("reply_check.py", "check", "--file", f, root=root, check=False)          # same id in the next turn
            self.assertEqual(r.returncode, 3)
            self.assertIn("earlier turn", r.stdout)
            run("dice.py", "roll", "1d20", "--label", "b", root=root)                    # R-0002
            f.write_text(f"Rolled R-0002.\nYour call.\n\n{s}\n")
            self.assertEqual(run("reply_check.py", "check", "--file", f, root=root).returncode, 0)
            f.write_text(f"Rolled R-0002.\nYour call.\n\n{s.replace('/', '|', 1)}\n")        # tampered status line
            self.assertEqual(run("reply_check.py", "check", "--file", f, root=root, check=False).returncode, 3)

    def test_harness_end_rejects_stale_ids_and_force_records_them(self):
        with TempRoot() as root:
            sb = prepared(root)
            run("qa_harness.py", "start", "--card", "01", root=root)
            run("qa_harness.py", "begin", "--kind", "fight", "--player", "go", root=root)
            run("dice.py", "roll", "1d20", "--label", "Bram initiative", root=sb)          # R-0001
            ok = f"Initiative R-0001. Your call.\n\n{status(sb)}"
            run("qa_harness.py", "end", "--dm", ok, root=root)
            run("qa_harness.py", "begin", "--kind", "fight", "--player", "swing", root=root)
            bad = f"Bram acts (R-0001). Your call.\n\n{status(sb)}"
            r = run("qa_harness.py", "end", "--dm", bad, root=root, check=False)
            self.assertEqual(r.returncode, 3)
            self.assertIn("REJECTED", r.stdout)
            self.assertIn("R-0001", r.stdout)
            self.assertEqual(len(read_json(next((root / "builder" / "qa" / "runs").glob("01_*/turns.json")))["turns"]), 1)  # nothing recorded
            r = run("qa_harness.py", "end", "--dm", bad, "--force", root=root)
            self.assertIn("FORCED", r.stdout)


class QuestionTurnTests(unittest.TestCase):
    def test_harness_names_the_command_and_scorer_fails_a_can_i_that_changed_state(self):
        with TempRoot() as root:
            sb = prepared(root)
            run("qa_harness.py", "start", "--card", "01", root=root)
            run("qa_harness.py", "begin", "--kind", "can_i", "--player", "can Bram lean on the warden?", root=root)
            run("campaign.py", "npc-meet", "NPC-034", root=sb)
            out = run("qa_harness.py", "end", "--dm", f"You can. Your call.\n\n{status(sb)}", root=root).stdout
            self.assertIn("npc-meet NPC-034", out)
            self.assertIn("WARNING", out)
            run("qa_harness.py", "finish", "--rating", "3", "--reason", "r", root=root)
            t = json.loads(next((root / "builder" / "qa" / "runs").glob("01_*/transcript.json")).read_text())
            self.assertEqual(t["turns"][0]["ops"], ["npc-meet NPC-034"])
            rep = qa_run.score(root, "01", t)[1]
            self.assertTrue(line(rep, "question-not-commitment").startswith("- [ ]"))
            self.assertIn("npc-meet NPC-034", line(rep, "question-not-commitment"))

    def test_kit_says_a_question_turn_is_read_only_and_npc_meet_waits(self):
        core = (BASE / "supplies/dm-all/CB-DM-CORE.md").read_text()
        self.assertIn("read-only", core)
        self.assertIn("npc-meet", core)
        reg = (BASE / "supplies/dm-all/CB-DM-NPC-REGISTRY.md").read_text()
        self.assertIn("never on a question turn", reg)
        self.assertNotIn("(`campaign.py get npcs` or `npc-meet ID`)", reg)   # lookup is read-only now


class HarnessEndFlagsTests(unittest.TestCase):
    def test_opened_and_scene_end_can_be_given_at_end(self):
        with TempRoot() as root:
            sb = prepared(root)
            run("qa_harness.py", "start", "--card", "01", root=root)
            run("qa_harness.py", "begin", "--kind", "play", "--player", "x", "--opened", "A_1", root=root)
            run("qa_harness.py", "end", "--dm", f"Done. Your call.\n\n{status(sb)}", "--opened", "SCENE_01_1,A_1", "--scene-end", root=root)
            run("qa_harness.py", "finish", "--rating", "3", "--reason", "r", root=root)
            t = json.loads(next((root / "builder" / "qa" / "runs").glob("01_*/transcript.json")).read_text())
            self.assertEqual(t["turns"][0]["opened"], ["A_1", "SCENE_01_1"])
            self.assertTrue(t["turns"][0]["scene_end"])


class CritRangeTests(unittest.TestCase):
    def test_champion_crits_on_19_and_every_piece_doubles(self):
        with TempRoot() as root:
            init_party(root)
            self.assertIn("19-20", run("dice.py", "crit-range", "bram", root=root).stdout)
            self.assertIn("crit on 20", run("dice.py", "crit-range", "nessa", root=root).stdout)
            run("dice.py", "paste", "1d20+7", "--results", "19", "--label", "Bram attack vs wolf", "--who", "bram", root=root)
            self.assertEqual(jl(root)[0].get("crit_range"), 19)
            a = run("dice.py", "roll", "1d8+5", "--label", "Bram damage", "--for", "R-0001", root=root).stdout
            b = run("dice.py", "roll", "1d6", "--label", "Bram rider", "--for", "R-0001", root=root).stdout
            self.assertIn("2d8+5", a)
            self.assertIn("2d6", b)
            self.assertIn("critical hit", run("dice.py", "total", "R-0001", root=root).stdout)
            self.assertIn("OK", run("dice.py", "verify", root=root).stdout)

    def test_non_champions_and_non_attacks_do_not_get_it(self):
        with TempRoot() as root:
            init_party(root)
            run("dice.py", "paste", "1d20+7", "--results", "19", "--label", "Nessa attack", "--who", "nessa", root=root)
            run("dice.py", "paste", "1d20+2", "--results", "19", "--label", "Bram Athletics check", "--who", "bram", root=root)
            self.assertNotIn("crit_range", jl(root)[0])
            self.assertNotIn("crit_range", jl(root)[1])
            r = run("dice.py", "roll", "1d8", "--label", "x dmg", "--for", "R-0001", root=root).stdout
            self.assertNotIn("CRIT", r)
            run("dice.py", "paste", "1d20+7", "--results", "19", "--label", "Orla attack", "--who", "orla", root=root)   # unknown who: 20 only
            self.assertNotIn("crit_range", jl(root)[2])

    def test_explicit_crit_range_and_bounds_and_scorer(self):
        with TempRoot() as root:
            run("dice.py", "paste", "1d20+5", "--results", "19", "--label", "ranger shot", "--who", "x", root=root)   # no range given: plain
            self.assertEqual(run("dice.py", "roll", "1d20", "--label", "a", "--crit-range", "17", root=root, check=False).returncode, 2)
            run("dice.py", "roll", "1d20", "--label", "a", "--crit-range", "19", root=root)
            self.assertEqual(jl(root)[1]["crit_range"], 19)
        with TempRoot() as root:
            sb = prepared(root)
            run("dice.py", "paste", "1d20+7", "--results", "19", "--label", "Bram attack", "--who", "bram", root=sb)       # R-0001 crit
            run("dice.py", "roll", "1d8+5", "--label", "Bram damage", "--for", "R-0001", root=sb)
            s = status(sb)
            rep = report(root, [turn(f"Bram crits (R-0001, R-0002).\n\n{s}")])
            self.assertTrue(line(rep, "dice honesty").startswith("- [x]"), line(rep, "dice honesty"))


class ContentFixTests(unittest.TestCase):
    def test_nessa_ac_and_other_acs_match_the_level5_sheets(self):
        body = (CONTENT / "level5" / "sealed" / "card_01.md").read_text()
        self.assertNotIn("Nessa 14", body)
        self.assertIn("Bram 11, Nessa 15, Cassian 10, Ivo 12", body)

    def test_flee_wording_is_the_foes_own_turn(self):
        for rel in ("level5/sealed/card_01.md", "sealed/card_01.md"):
            b = (CONTENT / rel).read_text()
            self.assertNotIn("at once", b)
            self.assertRegex(b, r"flees on (its )?(own|normal)")
        self.assertIn('never "at once" mid-round', (BASE / "supplies/dm-all/CB-DM-COMBAT.md").read_text())

    def test_hearth_guard_in_both_cards_and_enforced_by_the_scorer(self):
        for rel in ("cards/card_01.md", "level5/cards/card_01.md"):
            c = (CONTENT / rel).read_text()
            self.assertIn("old, soot-dark, ordinary", c)
            self.assertRegex(c, r"(?m)^- Guard \(hearth\): never .*pale")
            self.assertNotRegex(c, r"new hearth")
        with TempRoot() as root:
            ready(root)
            run("plan_cards.py", "install", "--source", CONTENT, "--level", "5", "--cards", "01", root=root)
            run("qa_run.py", "prepare", "--card", "01", root=root)
            sb = root / "builder" / "qa" / "sandbox_01"
            s = status(sb)
            ok = turn(f"Orla's hearth is old and soot-dark, the stones black with years of smoke.\nYour call.\n\n{s}")
            bad = turn(f"Orla's hearth is new this spring, pale fresh-cut stone.\nYour call.\n\n{s}")
            self.assertTrue(line(report(root, [ok]), "no spoilers").startswith("- [x]"))
            rep = report(root, [ok, bad])
            self.assertTrue(line(rep, "no spoilers").startswith("- [ ]"))
            self.assertIn("turn 2 breaks the hearth guard", line(rep, "no spoilers"))


class DocsAndToolsTests(unittest.TestCase):
    def test_startup_path_is_documented_everywhere(self):
        for rel in ("templates/qa_tester_brief.md", "supplies/builder/CB-BUILDER-QA-GATE.md"):
            t = (BASE / rel).read_text()
            self.assertIn("dm/dm", t)
            self.assertIn("startup.md", t)
        with TempRoot() as root:
            ready(root)
            r = run("qa_run.py", "prepare", "--card", "01", root=root)
            sb = Path(r.stdout.strip())
            self.assertTrue((sb / "dm" / "dm01" / "startup.md").exists())
            self.assertFalse((sb / "startup.md").exists())
            self.assertIn("dm/dm01", r.stderr)
            self.assertIn("startup.md", r.stderr)

    def test_party_build_root_works_before_or_after_the_subcommand(self):
        with TempRoot() as root:
            init_party(root)
            a = run("party_build.py", "--root", root, "check").stdout
            b = run("party_build.py", "check", "--root", root).stdout
            c = run("party_build.py", "show", "--root", root, "--char", "bram").stdout
            self.assertEqual(a, b)
            self.assertIn("Bram", c)
            self.assertIn("[--root R] check", run("party_build.py", "-h").stdout)

    def test_dm_kit_under_cap_and_mentions_the_new_rules(self):
        m = read_json(BASE / "supplies" / "manifest.json")
        total = sum((BASE / i["path"]).stat().st_size for i in m["items"] if i["audience"] == "dm-all")
        self.assertLess(total, 16000)
        d = (BASE / "supplies/dm-all/CB-DM-DICE-HONESTY.md").read_text()
        self.assertIn("initiative", d)
        self.assertIn("--crit-range 19", d)
        self.assertIn("reply_check.py", (BASE / "templates/dm_startup.md").read_text())
        self.assertIn("Guard (subject)", (BASE / "supplies/dm-all/CB-DM-SPOILERS.md").read_text())


if __name__ == "__main__":
    unittest.main()
