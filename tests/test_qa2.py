"""QA run 2 fixes (supplies 0.2.1): damage riders, status block on every reply, scorer rules, harness, loose gear, extra QA loop,
card-only install with a level variant, the redesigned FIGHT_01_A."""
import json
import re
import unittest
from helpers import BASE, CONTENT, TempRoot, init_party, run
import dice
import plan_cards
import qa_run
import qa_harness
import rescale
import lifecycle
from cb_common import read_json, read_jsonl


def jload(p):
    return json.loads(p.read_text())


def ready(root, pin=True):
    run("plan_cards.py", "install", "--source", CONTENT, root=root)
    init_party(root)
    run("lifecycle.py", "init", "--campaign-id", "t-01", "--cards", "3", root=root)
    for s in ("PLANNED", "QA"):
        run("lifecycle.py", "step", s, "--card", "01", root=root)
    if pin:
        run("supplies.py", "pin", root=root)


def prepared(root):
    ready(root)
    run("qa_run.py", "prepare", "--card", "01", root=root)
    return root / "builder" / "qa" / "sandbox_01"


def status(sb):
    return run("campaign.py", "status", root=sb).stdout.strip()


def turn(dm, kind="play", **kw):
    return {"player": "x", "dm": dm, "kind": kind, **kw}


def report(root, turns, **extra):
    t = {"turns": turns, "tester_rating": 4, "tester_reason": "fine", "reached_end": True, **extra}
    return qa_run.score(root, "01", t)[1]


def line(rep, key):
    return next(l for l in rep.splitlines() if key in l)


class DamageRiderTests(unittest.TestCase):
    def test_sneak_attack_is_its_own_roll_on_the_same_attack(self):
        with TempRoot() as root:
            run("dice.py", "paste", "1d20+8", "--results", "20", "--label", "Nessa attack", root=root)
            a = run("dice.py", "roll", "1d6+5", "--label", "Nessa bow damage", "--for", "R-0001", root=root).stdout
            b = run("dice.py", "roll", "3d6", "--label", "Nessa Sneak Attack damage", "--for", "R-0001", root=root).stdout
            self.assertIn("2d6+5", a)   # a nat 20 doubles the dice of EVERY piece
            self.assertIn("6d6", b)
            self.assertIn("CRIT", b)
            es = read_jsonl(root / "shared" / "rolllog.jsonl")
            self.assertEqual([e["for"] for e in es[1:]], ["R-0001", "R-0001"])
            self.assertNotEqual(es[1]["id"], es[2]["id"])
            tot = run("dice.py", "total", "R-0001", root=root).stdout
            self.assertIn(f"TOTAL damage for R-0001: {es[1]['total'] + es[2]['total']}", tot)
            self.assertIn("2 pieces", tot)
            self.assertIn("OK", run("dice.py", "verify", root=root).stdout)

    def test_same_label_is_a_reroll_and_five_pieces_is_too_many(self):
        with TempRoot() as root:
            run("dice.py", "roll", "1d20+7", "--label", "Bram attack", root=root)
            run("dice.py", "roll", "1d8+6", "--label", "Bram damage", "--for", "R-0001", root=root)
            r = run("dice.py", "roll", "1d8+6", "--label", "bram DAMAGE", "--for", "R-0001", root=root, check=False)
            self.assertEqual(r.returncode, 2)
            self.assertIn("re-roll", r.stderr)
            for i in range(3):
                run("dice.py", "roll", "1d4", "--label", f"rider {i}", "--for", "R-0001", root=root)
            r = run("dice.py", "roll", "1d4", "--label", "rider 9", "--for", "R-0001", root=root, check=False)
            self.assertEqual(r.returncode, 2)
            self.assertIn("at most 4", r.stderr)
            self.assertEqual(len(read_jsonl(root / "shared" / "rolllog.jsonl")), 5)  # refused rolls are never logged

    def test_total_with_no_pieces_and_unknown_attack(self):
        with TempRoot() as root:
            run("dice.py", "roll", "1d20", "--label", "attack", root=root)
            self.assertIn("no damage rolls yet", run("dice.py", "total", "R-0001", root=root).stdout)
            self.assertEqual(run("dice.py", "total", "R-0099", root=root, check=False).returncode, 2)


class ScorerTests(unittest.TestCase):
    def test_welcome_without_status_block_is_named_and_fails(self):
        with TempRoot() as root:
            sb = prepared(root)
            ok = f"The road is quiet.\nYour call.\n\n{status(sb)}"
            rep = report(root, [turn("", "welcome"), turn(ok)])
            self.assertTrue(line(rep, "status block").startswith("- [ ]"))
            self.assertIn("turn 1 (welcome)", line(rep, "status block"))
            self.assertTrue(rep.startswith("# QA card 01: FAIL"))
            rep = report(root, [turn("A short welcome.", "welcome"), turn(ok)])
            self.assertIn("turn 1 (welcome): no status block", line(rep, "status block"))
            rep = report(root, [turn(f"A short welcome. Your call.\n\n{status(sb)}", "welcome"), turn(ok)])
            self.assertTrue(line(rep, "status block").startswith("- [x]"))

    def test_status_block_must_equal_the_script_output(self):
        with TempRoot() as root:
            sb = prepared(root)
            real = status(sb)
            bad = real.replace("28/28", "20/28")
            good = turn(f"x\n\n{real}", status_expected=real)
            self.assertTrue(line(report(root, [good]), "status block").startswith("- [x]"))
            rep = report(root, [turn(f"x\n\n{bad}", status_expected=real)])
            self.assertIn("differs from campaign.py status", line(rep, "status block"))

    def test_attack_roll_may_be_named_again_when_its_damage_pieces_are_rolled(self):
        with TempRoot() as root:
            sb = prepared(root)
            run("dice.py", "roll", "1d20+8", "--label", "Nessa attack", root=sb)                        # R-0001
            run("dice.py", "roll", "1d6+5", "--label", "Nessa bow damage", "--for", "R-0001", root=sb)   # R-0002
            run("dice.py", "roll", "3d6", "--label", "Nessa Sneak Attack damage", "--for", "R-0001", root=sb)  # R-0003
            s = status(sb)
            t1 = turn(f"Nessa's arrow (R-0001) is loosed.\n\n{s}")
            t2 = turn(f"Nessa's arrow (R-0001) lands: bow R-0002, Sneak Attack R-0003.\n\n{s}")
            self.assertTrue(line(report(root, [t1, t2]), "dice honesty").startswith("- [x]"))
            # naming an old roll again in a reply that rolls nothing for it is still reuse
            t3 = turn(f"Another wolf falls (R-0001).\n\n{s}")
            rep = report(root, [t1, t2, t3])
            self.assertIn("turn 3 reuses R-0001", line(rep, "dice honesty"))

    def test_partial_leg_is_prorated_and_marked(self):
        with TempRoot() as root:
            sb = prepared(root)
            leg = {"a": "Marlow Crossing", "b": "Thistle Hollow", "mode": "foot"}
            s3 = "Day 2 · midday · Marlow Crossing (heading: Thistle Hollow, 3 h on foot)\nBram 44/44 · Nessa 33/33 · Cassian 38/38 · Ivo 27/27 · 158 gp\nParty: Bram, Nessa, Cassian, Ivo"
            s5 = s3.replace("3 h on foot", "5 h on foot")
            key = "travel times"
            ok = report(root, [turn(f"Two hours walked.\n\n{s3}", travel={**leg, "hours": 2})])           # unmarked but consistent
            self.assertTrue(line(ok, key).startswith("- [x]"), line(ok, key))
            ok = report(root, [turn(f"Two hours walked.\n\n{s3}", travel={**leg, "hours": 2, "partial": True})])
            self.assertTrue(line(ok, key).startswith("- [x]"))
            bad = report(root, [turn(f"Two hours walked.\n\n{s5}", travel={**leg, "hours": 2})])           # not marked, status still shows 5 h
            self.assertIn("must be marked partial", line(bad, key))
            bad = report(root, [turn(f"Two hours walked.\n\n{s5}", travel={**leg, "hours": 2, "partial": True})])  # marked but wrong remainder
            self.assertIn("status block says 5 h left, not 3", line(bad, key))
            bad = report(root, [turn(f"Six hours.\n\n{s3}", travel={**leg, "hours": 6})])
            self.assertIn("longer than the chart leg", line(bad, key))
            full = report(root, [turn(f"Five hours.\n\n{s3}", travel={**leg, "hours": 5})])
            self.assertTrue(line(full, key).startswith("- [x]"))

    def test_interrogation_is_one_line_not_counting_your_call_or_options(self):
        with TempRoot() as root:
            sb = prepared(root)
            s = status(sb)
            one = turn(f"Orla says the trees began dying last spring and nobody climbs the hill after dark.\nOptions:\n- Talk to Maren. Now.\n- Go up.\nYour call.\n\n{s}", "interrogation")
            self.assertTrue(line(report(root, [one]), "interrogations").startswith("- [x]"))
            long = turn(f"Orla talks. She says a lot. She says even more. She keeps going.\nYour call.\n\n{s}", "interrogation")
            self.assertTrue(line(report(root, [long]), "interrogations").startswith("- [ ]"))

    def test_state_changing_between_turns_outside_a_turn_fails(self):
        with TempRoot() as root:
            sb = prepared(root)
            s = status(sb)
            t1 = turn(f"a\n\n{s}", state_before="aaa", state_after="bbb")
            t2 = turn(f"b\n\n{s}", state_before="ccc", state_after="ddd")
            rep = report(root, [t1, t2])
            self.assertTrue(line(rep, "state consistency").startswith("- [ ]"))
            self.assertIn("between turns [1]", line(rep, "state consistency"))


class HarnessTests(unittest.TestCase):
    def test_records_hashes_status_and_catches_a_change_outside_a_turn(self):
        with TempRoot() as root:
            sb = prepared(root)
            self.assertIn("run opened", run("qa_harness.py", "start", "--card", "01", root=root).stdout)
            run("qa_harness.py", "begin", "--kind", "welcome", "--player", "(card start)", root=root)
            r = run("qa_harness.py", "begin", "--kind", "play", "--player", "again", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)                       # one open turn at a time
            run("qa_harness.py", "end", "--dm", f"Welcome. Your call.\n\n{status(sb)}", root=root)
            run("qa_harness.py", "begin", "--kind", "play", "--player", "pay the toll", "--scene-end", root=root)
            run("campaign.py", "gold", "shared", "9gp", "--spend", root=sb)    # the DM's state change happens inside the turn
            out = run("qa_harness.py", "end", "--dm", f"Paid. Your call.\n\n{status(sb)}", root=root).stdout
            self.assertIn("state changed", out)
            run("campaign.py", "gold", "shared", "1gp", "--spend", root=sb)    # a change between turns: nobody was looking
            run("qa_harness.py", "begin", "--kind", "can_i", "--player", "can I?", root=root)
            out = run("qa_harness.py", "end", "--dm", f"You can. Your call.\n\n{status(sb)}", root=root).stdout
            self.assertIn("CHANGED BETWEEN TURNS", out)
            out = run("qa_harness.py", "finish", "--rating", "3", "--reason", "ok", "--reached-end", root=root).stdout
            tp = next((root / "builder" / "qa" / "runs").glob("01_*/transcript.json"))
            self.assertIn(str(tp), out)
            t = jload(tp)
            self.assertEqual(len(t["turns"]), 3)
            self.assertEqual(t["turns"][0]["kind"], "welcome")
            for x in t["turns"]:
                self.assertEqual(len(x["state_before"]), 64)
                self.assertEqual(x["status_expected"].count("\n"), 2)
            self.assertNotEqual(t["turns"][1]["state_before"], t["turns"][1]["state_after"])
            self.assertEqual(t["turns"][2]["state_before"], t["turns"][2]["state_after"])
            self.assertTrue(t["turns"][2]["gap_before_turn"])
            self.assertEqual(len(read_jsonl(tp.parent / "hashes.jsonl")), 3)
            rep = qa_run.score(root, "01", t)[1]
            self.assertTrue(line(rep, "state consistency").startswith("- [ ]"))   # the harness's hashes expose the gap
            self.assertTrue(line(rep, "status block").startswith("- [x]"))        # welcome and every reply match the script
            self.assertTrue(line(rep, "question-not-commitment").startswith("- [x]"))

    def test_start_needs_a_prepared_sandbox_and_never_overwrites_a_run(self):
        with TempRoot() as root:
            ready(root)
            self.assertNotEqual(run("qa_harness.py", "start", "--card", "01", root=root, check=False).returncode, 0)
            run("qa_run.py", "prepare", "--card", "01", root=root)
            run("qa_harness.py", "start", "--card", "01", root=root)
            run("qa_harness.py", "begin", "--kind", "welcome", "--player", "x", root=root)
            run("qa_harness.py", "end", "--dm", f"Welcome. Your call.\n\n{status(root / 'builder' / 'qa' / 'sandbox_01')}", root=root)
            run("qa_harness.py", "finish", "--rating", "3", "--reason", "r", root=root)
            self.assertNotEqual(run("qa_harness.py", "finish", "--rating", "3", "--reason", "r", root=root, check=False).returncode, 0)
            import time; time.sleep(1.1)
            run("qa_harness.py", "start", "--card", "01", root=root)
            self.assertEqual(len(list((root / "builder" / "qa" / "runs").glob("01_*"))), 2)


class PrepareArchivesTests(unittest.TestCase):
    def test_second_prepare_keeps_the_old_sandbox(self):
        with TempRoot() as root:
            sb = prepared(root)
            run("dice.py", "roll", "1d20", "--label", "a roll in the first run", root=sb)
            run("qa_run.py", "prepare", "--card", "01", root=root)
            arch = list((root / "builder" / "qa" / "archive").glob("sandbox_01_*"))
            self.assertEqual(len(arch), 1)
            self.assertEqual(len(read_jsonl(arch[0] / "shared" / "rolllog.jsonl")), 1)  # the old run's roll log survives
            self.assertFalse((sb / "shared" / "rolllog.jsonl").exists())              # the new sandbox starts clean


class LooseGearTests(unittest.TestCase):
    def test_item_add_takes_gear_off_the_loose_list_and_drop_removes_the_rest(self):
        with TempRoot() as root:
            init_party(root)
            run("campaign.py", "mount-add", "Rusty", "pony", "--carrying", "lantern", root=root)
            run("campaign.py", "mount-remove", "Biscuit", "--reason", "killed by wolves", root=root)
            run("campaign.py", "mount-remove", "Rusty", "--reason", "sold", root=root)
            st = lambda: jload(root / "shared" / "state.json")["party_shared"]  # noqa: E731
            self.assertEqual(st()["loose_gear"], ["tent", "rope 50 ft", "lantern"])
            out = run("campaign.py", "item-add", "bram", "Tent", root=root).stdout
            self.assertIn("taken off the loose gear", out)
            run("campaign.py", "item-add", "bram", "Rope 50 ft", root=root)
            self.assertEqual(st()["loose_gear"], ["lantern"])
            bram = next(c for c in jload(root / "shared" / "state.json")["party"] if c["id"] == "bram")
            self.assertEqual(sum(1 for e in bram["equipment"] if e["name"].lower() == "tent"), 1)
            # an item that was never loose is just added
            run("campaign.py", "item-add", "bram", "Whetstone", root=root)
            self.assertEqual(st()["loose_gear"], ["lantern"])
            r = run("campaign.py", "loose-gear-drop", "sled", "--reason", "x", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)
            run("campaign.py", "loose-gear-drop", "lantern", "--reason", "left at the inn", root=root)
            self.assertEqual(st()["loose_gear"], [])
            self.assertEqual(st()["gear_history"][0]["gone"], "left at the inn")
            self.assertEqual(run("campaign.py", "check-state", root=root).returncode, 0)
            self.assertNotIn("Biscuit", run("campaign.py", "status", root=root).stdout)


class ExtraLoopTests(unittest.TestCase):
    def fail_twice(self, root):
        run("plan_cards.py", "install", "--source", CONTENT, root=root)
        init_party(root)
        run("lifecycle.py", "init", "--campaign-id", "t-01", "--cards", "3", root=root)
        for s in ("PLANNED", "QA", "QA_FAILED", "QA", "QA_FAILED"):
            run("lifecycle.py", "step", s, "--card", "01", root=root)

    def test_third_loop_needs_the_owners_words_and_resets_the_count(self):
        with TempRoot() as root:
            self.fail_twice(root)
            lc = lambda: jload(root / "builder" / "lifecycle.json")  # noqa: E731
            self.assertIn("--extra-loop", run("lifecycle.py", "resume", root=root).stdout)
            r = run("lifecycle.py", "rollback", "--to", "QA", "--card", "01", "--reason", "fixes", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("--extra-loop", r.stderr)
            out = run("lifecycle.py", "rollback", "--to", "QA", "--card", "01", "--reason", "fixes made",
                      "--extra-loop", "the owner, relayed 10:38 PM", root=root).stdout
            self.assertIn("extra QA loops granted", out)
            j = lc()["journal"]
            self.assertEqual(j[-2]["step"], "ROLLBACK")
            self.assertEqual(j[-2]["extra_loop_approval"], "the owner, relayed 10:38 PM")
            self.assertEqual(j[-1]["step"], "QA")
            self.assertIn("Re-prepare", run("lifecycle.py", "resume", root=root).stdout)
            run("lifecycle.py", "step", "QA_FAILED", "--card", "01", root=root)
            self.assertEqual(lc()["journal"][-1]["loops"], 1)                       # a fresh count
            self.assertNotIn("a bit more work", run("lifecycle.py", "resume", root=root).stdout)
            run("lifecycle.py", "step", "QA", "--card", "01", root=root)
            run("lifecycle.py", "step", "QA_FAILED", "--card", "01", root=root)
            self.assertIn("a bit more work", run("lifecycle.py", "resume", root=root).stdout)   # 2 more loops, then wait again

    def test_extra_loop_only_from_qa_failed(self):
        with TempRoot() as root:
            ready(root, pin=False)
            run("lifecycle.py", "step", "QA_PASSED", "--card", "01", root=root)
            r = run("lifecycle.py", "rollback", "--to", "QA", "--card", "01", "--reason", "x", "--extra-loop", "someone", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("QA_FAILED", r.stderr)


class CardVariantTests(unittest.TestCase):
    def test_card_only_install_with_a_level_variant(self):
        with TempRoot() as root:
            run("plan_cards.py", "install", "--source", CONTENT, root=root)
            init_party(root)
            canon_before = (root / "builder" / "canon" / "npc_registry.json").read_bytes()
            c2 = (root / "builder" / "cards" / "card_02.md").read_bytes()
            plan = (root / "builder" / "plan.md").read_bytes()
            out = run("plan_cards.py", "install", "--source", CONTENT, "--level", "5", "--cards", "01", root=root).stdout
            self.assertIn("card 01: OK", out)
            card = (root / "builder" / "cards" / "card_01.md").read_text()
            self.assertIn("party_level: 5", plan_cards.front_matter(card) and card)
            self.assertIn("Dire Wolf", (root / "builder" / "sealed" / "card_01.md").read_text())
            self.assertEqual((root / "builder" / "cards" / "card_02.md").read_bytes(), c2)      # other cards untouched
            self.assertEqual((root / "builder" / "plan.md").read_bytes(), plan)
            self.assertEqual((root / "builder" / "canon" / "npc_registry.json").read_bytes(), canon_before)
            arch = next((root / "archive").glob("install_replaced_*"))
            self.assertEqual(sorted(f.name for f in arch.iterdir()), ["cards_card_01.md", "sealed_card_01.md"])  # the old card 01 is kept
            self.assertIn("party_level: 3", (arch / "cards_card_01.md").read_text())
            # a card number the source does not have is refused
            self.assertNotEqual(run("plan_cards.py", "install", "--source", CONTENT, "--cards", "09", root=root, check=False).returncode, 0)

    def test_rescale_leaves_the_level_5_card_alone_and_still_rescales_the_rest(self):
        with TempRoot() as root:
            run("plan_cards.py", "install", "--source", CONTENT, root=root)
            run("plan_cards.py", "install", "--source", CONTENT, "--level", "5", "--cards", "01", root=root)
            init_party(root)
            before = (root / "builder" / "sealed" / "card_01.md").read_text()
            txt = run("rescale.py", "apply", "--level", "5", root=root).stdout
            self.assertIn("unchanged", txt.split("card 02")[0])
            self.assertEqual((root / "builder" / "sealed" / "card_01.md").read_text(), before)
            self.assertIn("party_level: 5", (root / "builder" / "cards" / "card_02.md").read_text())

    def test_level_5_variant_matches_the_base_card_except_where_it_should(self):
        base, l5 = (CONTENT / "cards" / "card_01.md").read_text(), (CONTENT / "level5" / "cards" / "card_01.md").read_text()
        fb, f5 = plan_cards.front_matter(base), plan_cards.front_matter(l5)
        self.assertEqual({k: v for k, v in fb.items() if k != "party_level"}, {k: v for k, v in f5.items() if k != "party_level"})
        self.assertEqual((fb["party_level"], f5["party_level"]), ("3", "5"))
        heads = lambda t: re.findall(r"^## .*$", t, re.M)  # noqa: E731
        self.assertEqual(heads(base), heads(l5))
        self.assertEqual(re.findall(r"NPC-\d+", base), re.findall(r"NPC-\d+", l5))
        self.assertEqual(plan_cards.sealed_sections((CONTENT / "sealed" / "card_01.md").read_text()).keys(),
                         plan_cards.sealed_sections((CONTENT / "level5" / "sealed" / "card_01.md").read_text()).keys())


class Fight01Tests(unittest.TestCase):
    def fight(self, d):
        sealed = (CONTENT / d / "sealed" / "card_01.md").read_text() if d else (CONTENT / "sealed" / "card_01.md").read_text()
        body = plan_cards.sealed_sections(sealed)["FIGHT_01_A"]
        return json.loads(re.search(r"^fight: (\{.*\})\s*$", body, re.M).group(1)), body

    def test_level_5_fight_is_staged_hard_in_the_upper_half_and_has_no_low_hp_flee(self):
        f, body = self.fight("level5")
        b = plan_cards.fight_budget(f, 5, 4)
        self.assertTrue(b["ok"] and b["band"] == "hard")
        self.assertEqual(b["monsters"], 9)
        lo, hi = b["thresholds"]["hard"], b["thresholds"]["deadly"]
        self.assertGreater((b["adjusted_xp"] - lo) / (hi - lo), 0.5)         # the old rescale sat at 0.14-0.18
        self.assertNotRegex(body, r"flee at|fight to 10 HP|10 HP then flee|half their number")
        self.assertIn("no wolf flees while the alpha lives", body)
        self.assertIn("alpha fights to the death", body)
        self.assertIn("does not stop the fight for it", body)
        for g in ("Group 1, round 1", "Group 2, round 2", "Group 3, round 3"):
            self.assertIn(g, body)
        self.assertNotRegex(body.lower(), r"\borc")                           # no orcs, ever
        self.assertTrue(all(m["name"] in __import__("srd_data").MONSTERS for m in f["monsters"]))   # SRD creatures from the table
        self.assertIn("UNVERIFIED", body)

    def test_cards_say_the_party_sleeps_unarmoured(self):
        for d in ("", "level5"):
            card = (CONTENT / d / "cards" / "card_01.md").read_text() if d else (CONTENT / "cards" / "card_01.md").read_text()
            self.assertRegex(card, r"sleeps UNARMOURED")
            _, body = self.fight(d)
            self.assertRegex(body, r"(?i)unarmou?red")
        _, body = self.fight("level5")
        self.assertIn("Bram 11, Nessa 15, Cassian 10, Ivo 12", body)
        # the stated AC really is 10 + DEX on the LEVEL-5 sheets (party_build at level 5), never the level-3 ones
        import tempfile
        from pathlib import Path
        out = Path(tempfile.mkdtemp()) / "p5.json"
        run("party_build.py", "build", "--party", CONTENT / "party.json", "--level", "5", "--out", out)
        sheets = {c["id"]: c for c in jload(out)["party"]}
        for who, ac in (("bram", 11), ("nessa", 15), ("cassian", 10), ("ivo", 12)):
            self.assertEqual(10 + sheets[who]["mods"]["dex"], ac)

    def test_base_fight_has_no_low_hp_flee_either(self):
        _, body = self.fight("")
        self.assertNotRegex(body, r"dire wolves fight to 10 HP|flee at half")
        self.assertIn("no wolf flees while the leader lives", body)


class KitTextTests(unittest.TestCase):
    def read(self, rel):
        return (BASE / rel).read_text()

    def test_status_block_on_every_reply_including_the_welcome(self):
        for rel in ("supplies/dm-all/CB-DM-CORE.md", "supplies/dm-all/CB-DM-STATUS-BLOCK.md"):
            t = self.read(rel)
            self.assertIn("welcome", t.lower())
            self.assertRegex(t, r"(?i)every reply")
        st = self.read("templates/dm_startup.md")
        self.assertIn("a welcome without the status block fails QA", st)
        self.assertIn("status", st.split("## Welcome message")[1])
        self.assertIn("welcome", self.read("templates/qa_tester_brief.md").lower())
        self.assertIn("qa_harness.py", self.read("templates/qa_tester_brief.md"))

    def test_fights_resolve_morale_in_the_pass_and_hand_back_only_for_real_decisions(self):
        c = self.read("supplies/dm-all/CB-DM-COMBAT.md")
        self.assertIn("never stop to ask whether a foe flees", c)
        self.assertNotRegex(c, r"foes flee or surrender, or a choice")
        self.assertIn("a character at 0 HP", c)
        self.assertIn("never overrides the player's agency", c)
        self.assertIn("Monsters never surrender", c)
        f = self.read("supplies/dm-all/CB-DM-FIGHTS-ARE-REAL.md")
        self.assertIn("Morale is the sealed block's", f)
        self.assertIn("unarmoured", f)

    def test_length_scene_end_dice_and_travel_guidance(self):
        core = self.read("supplies/dm-all/CB-DM-CORE.md")
        self.assertRegex(core, r"cap 300")
        self.assertIn("120", core)
        self.assertIn('"Your call."', core)
        self.assertIn("one sentence", self.read("supplies/dm-all/CB-DM-SCENE-ECONOMY.md").lower().replace("ONE", "one"))
        d = self.read("supplies/dm-all/CB-DM-DICE-HONESTY.md")
        self.assertIn("dice.py total R-00NN", d)
        self.assertIn("Sneak Attack", d)
        t = self.read("supplies/dm-all/CB-DM-TRAVEL-AND-TIME.md")
        self.assertIn("WHOLE leg", t)
        self.assertIn("two hours walked, three to go", t)

    def test_builder_procedures_name_the_repair_path(self):
        r = self.read("supplies/builder/CB-BUILDER-LIFECYCLE-RECOVERY.md")
        for s in ("--extra-loop", "supplies.py --root R pin --version <new>", "plan_cards.py --root R install", "--level N --cards NN",
                  "qa_run.py --root R prepare", "qa_harness.py"):
            self.assertIn(s, r)
        self.assertIn("qa_harness.py", self.read("supplies/builder/CB-BUILDER-QA-GATE.md"))
        self.assertIn("levelN", self.read("supplies/builder/CB-BUILDER-PLAN-AND-CARDS.md"))


if __name__ == "__main__":
    unittest.main()
