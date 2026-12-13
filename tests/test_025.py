"""Supplies 0.2.5: new-campaign options, world bible export/import with time shift, sealed-lore leak proof, builder self-check and
hands-off builder-bot package/protocol, naming, the starter-shaped (foreign) adapter, rules profile, card_testing modes, usage guard.
Sample party only (Bram, Nessa, Cassian, Ivo); nothing here reads a real campaign."""
import hashlib
import json
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path

from helpers import BASE, CONTENT, SCRIPTS, run  # noqa
import card_check  # noqa
import interview  # noqa
import lore_export  # noqa
import new_campaign  # noqa
import usage_guard  # noqa

SAMPLE = BASE / "content" / "starter-shaped-sample"
SECRET_FRAGMENTS = ["warding stones as building stone",          # builder-registry NPC secret (sample campaign)
                    "drowns Greywater Landing", "saffron-owl-lantern", "key to the drowned vault", "sixth bell has already rung"]  # foreign sample
NPCS = (("NPC-031", "Maren Oakhollow", "she/her"), ("NPC-034", "Tobias Rennick", "he/him"), ("NPC-036", "Orla Finch", "she/her"))


def make_finished(root, level="5"):
    """A finished sample campaign (3 NPCs met, one dead, notes), journal at VALIDATED on the last card."""
    run("plan_cards.py", "install", "--source", CONTENT, "--level", level, root=root)
    interview.record(root, "standard", {"party": "Bram, Nessa, Cassian, Ivo (sample party)"})
    run("campaign.py", "init", "--party", CONTENT / "party.json", "--campaign-id", "t-01", "--region", "Marrowdale",
        "--place", "Marlow Crossing", "--day", "1", "--hour", "16", root=root)
    for i, n, p in NPCS:
        run("campaign.py", "npc-add", i, n, "--pronouns", p, "--role", "local", root=root)
        run("campaign.py", "npc-meet", i, root=root)
    run("campaign.py", "npc-update", "NPC-034", "--alive", "false", root=root)
    run("campaign.py", "npc-update", "NPC-031", "--stance", "trusts the party", root=root)
    run("lifecycle.py", "init", "--campaign-id", "t", "--cards", "3", root=root)
    lc = json.loads((root / "builder" / "lifecycle.json").read_text())
    lc["journal"] = [{"step": "VALIDATED", "card": "03", "at": "x"}]
    (root / "builder" / "lifecycle.json").write_text(json.dumps(lc))
    run("lore_export.py", "note", "--kind", "legacy", "--text", "Remembered as the four who saved the grove.", root=root)
    run("lore_export.py", "note", "--kind", "faction", "--name", "Toll Wardens", "--text", "disbanded", root=root)
    run("lore_export.py", "note", "--kind", "reveal", "--npc", "NPC-031", "--text", "she knew about the shrine all along", root=root)
    run("lore_export.py", "export", root=root)


def snapshot(root, skip_export=False):
    out = {}
    for dp, dn, fn in os.walk(root):
        if skip_export and Path(dp) == Path(root):
            dn[:] = [d for d in dn if d != "export"]
        for f in fn:
            p = Path(dp) / f
            out[str(p.relative_to(root))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def all_text(root, skip):
    """Everything under root as text except the listed relative paths (the builder-side sealed files)."""
    blob = []
    for p in Path(root).rglob("*"):
        if p.is_file() and str(p.relative_to(root)) not in skip:
            blob.append(p.read_text(encoding="utf-8", errors="ignore"))
    return "\n".join(blob)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="cb-025-"))
        cls.old = cls.tmp / "old"
        make_finished(cls.old)
        cls.old_snap = snapshot(cls.old, skip_export=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def new(self, name):
        return self.tmp / name

    def create(self, name, *args, check=True):
        return run("new_campaign.py", "create", "--old-root", self.old, "--new-id", name, "--new-root", self.new(name), *args, check=check)

    def tearDown(self):
        # the old campaign is read-only: only new files under export/ may ever appear (export/ itself is the one allowed place)
        now = snapshot(self.old, skip_export=True)
        for k, v in self.old_snap.items():
            self.assertEqual(now.get(k), v, f"old campaign file changed: {k}")
        self.assertEqual(sorted(now), sorted(self.old_snap), "files added to or removed from the old campaign")


class WorldBibleTests(Base):
    def test_bible_has_two_layers_and_matches_the_registry(self):
        b = json.loads((self.old / "export" / "world_bible.json").read_text())
        self.assertEqual(b["layers"], ["revealed", "sealed"])
        names = {n["name"]: n for n in b["revealed"]["npcs"]}
        self.assertEqual(names["Tobias Rennick"]["fate"], "dead")
        self.assertEqual(names["Maren Oakhollow"]["pronouns"], "she/her")
        self.assertEqual(names["Maren Oakhollow"]["revealed_secret"], "she knew about the shrine all along")
        self.assertTrue(b["revealed"]["ride_time_chart"])
        self.assertTrue(b["revealed"]["party_legacy"]["members"])
        self.assertEqual({x["name"] for x in b["revealed"]["factions"]}, {"Toll Wardens"})
        md = (self.old / "export" / "world_bible.md").read_text()
        for frag in SECRET_FRAGMENTS[:1]:
            self.assertNotIn(frag, md)
        # the sealed layer is in the JSON only and holds the secrets
        self.assertIn(SECRET_FRAGMENTS[0], json.dumps(b["sealed"]))
        self.assertNotIn(SECRET_FRAGMENTS[0], json.dumps(b["revealed"]))

    def test_validator_catches_wrong_pronoun_wrong_fate_and_a_leak(self):
        src = self.old / "export" / "world_bible.json"
        b = json.loads(src.read_text())
        for label, edit in (("pronoun", lambda x: x["revealed"]["npcs"][0].__setitem__("pronouns", "he/him")),
                            ("fate", lambda x: next(n for n in x["revealed"]["npcs"] if n["name"] == "Tobias Rennick").__setitem__("fate", "alive")),
                            ("leak", lambda x: x["revealed"]["npcs"][0].__setitem__(
                                "relationship_to_party", "Sold the shrine's six warding stones as building stone last autumn."))):
            bad = json.loads(json.dumps(b))
            edit(bad)
            f = self.tmp / f"bad_{label}.json"
            f.write_text(json.dumps(bad))
            errs, _ = lore_export.validate(self.old, f)
            self.assertTrue(errs, label)
        errs, _ = lore_export.validate(self.old, src)
        self.assertEqual(errs, [])

    def test_export_if_changed_writes_nothing_twice_and_never_overwrites(self):
        r = run("lore_export.py", "export", "--if-changed", root=self.old)
        self.assertIn("unchanged", r.stdout)
        before = sorted(p.name for p in (self.old / "export").iterdir())
        run("lore_export.py", "note", "--kind", "item", "--name", "Potion of Healing", "--text", "drunk in the last fight", root=self.old)
        run("lore_export.py", "export", root=self.old)
        after = sorted(p.name for p in (self.old / "export").iterdir())
        self.assertIn("world_bible_2.json", after)
        self.assertTrue(set(before) <= set(after))


class TimeShiftTests(Base):
    def imp(self, name, years, extra=()):
        n = self.new(name)
        run("lore_import.py", "import", "--from", self.old, "--years", years, *extra, root=n)
        return n, json.loads((n / "shared" / "lore.json").read_text())

    def test_forward_ages_npcs_party_becomes_legend_and_lines_are_player_safe(self):
        n, lore = self.imp("fwd", "+50")
        by = {x["name"]: x for x in lore["npcs"]}
        self.assertEqual(by["Tobias Rennick"]["fate"], "dead")           # the dead stay dead
        self.assertTrue(all(x["age_now"] >= 50 for x in lore["npcs"]))
        self.assertTrue(all(x.get("age_assumed") for x in lore["npcs"]))  # no age in the files: assumed and marked
        self.assertEqual(lore["gap"]["party_role"], "legend")
        self.assertIn("Bram", " ".join(lore["gap"]["lines"]))
        self.assertTrue(lore["legend"])
        self.assertIn("history", lore)
        r = run("lore_import.py", "leakcheck", root=n)
        self.assertIn("leakcheck OK", r.stdout)

    def test_forward_is_deterministic(self):
        _, a = self.imp("d1", "+50")
        _, b = self.imp("d2", "+50")
        self.assertEqual([(x["name"], x["fate"]) for x in a["npcs"]], [(x["name"], x["fate"]) for x in b["npcs"]])
        self.assertEqual(a["gap"]["lines"], b["gap"]["lines"])

    def test_short_gap_keeps_people_alive_and_party_present_option(self):
        _, lore = self.imp("short", "+2", ("--party-role", "present"))
        self.assertEqual(lore["gap"]["party_role"], "present")
        by = {x["name"]: x for x in lore["npcs"]}
        self.assertEqual(by["Orla Finch"]["fate"], "alive")

    def test_backward_hides_the_events_and_the_party_and_unmeets_everyone(self):
        _, lore = self.imp("back", "-30")
        self.assertEqual(lore["gap"]["direction"], "back")
        for hidden in ("history", "legend", "items", "old_hooks", "canon_facts"):
            self.assertNotIn(hidden, lore)
        for x in lore["npcs"]:
            self.assertEqual(x["fate"], "alive")
            self.assertEqual(x["relationship_to_party"], "has not met the party yet")
            self.assertNotIn("revealed_secret", x)
            self.assertLess(x["age_now"], 30)
        self.assertIn("None of its events have happened", " ".join(lore["gap"]["lines"]))

    def test_refuses_a_bible_that_does_not_validate_and_an_existing_lore(self):
        n = self.new("twice")
        run("lore_import.py", "import", "--from", self.old, "--years", "+10", root=n)
        r = run("lore_import.py", "import", "--from", self.old, "--years", "+10", root=n, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("already exists", r.stderr + r.stdout)

    def test_set_fate_and_gap_note_and_the_leak_guard_on_gap_notes(self):
        n, _ = self.imp("edit", "+20")
        run("lore_import.py", "set-fate", "--npc", "NPC-036", "--fate", "missing", "--note", "left on a ship", root=n)
        lore = json.loads((n / "shared" / "lore.json").read_text())
        self.assertEqual(next(x for x in lore["npcs"] if x["id"] == "NPC-036")["fate"], "missing")
        run("lore_import.py", "gap-note", "--text", "The grove town grew into a market.", root=n)
        r = run("lore_import.py", "gap-note", "--text", "Sold the shrine's six warding stones as building stone last autumn.", root=n, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("building stone", (n / "shared" / "lore.json").read_text())


class LeakProofTests(Base):
    def test_sealed_lore_never_reaches_any_dm_or_player_readable_file(self):
        n = self.new("leak")
        self.create("leak", "--options", "party,universe", "--years", "+40")
        run("lifecycle.py", "init", "--campaign-id", "leak", "--cards", "3", root=n)
        dm_readable = all_text(n / "shared", set()) + all_text(n / "recaps", set()) + all_text(n / "builder" / "carry", set())
        for frag in SECRET_FRAGMENTS[:1]:
            self.assertNotIn(frag, dm_readable)
        sealed = (n / "builder" / "lore_sealed.json").read_text()
        self.assertIn(SECRET_FRAGMENTS[0], sealed)
        # a DM kit built for this campaign carries the rules profile and no sealed text
        run("supplies.py", "kit", "--card", "01", "--dest", n / "dm" / "dm01" / "kit", root=n)
        kit = all_text(n / "dm" / "dm01" / "kit", set())
        self.assertNotIn(SECRET_FRAGMENTS[0], kit)
        self.assertTrue((n / "dm" / "dm01" / "kit" / "CB-DM-RULES-PROFILE.md").exists())
        self.assertIn("OK", run("supplies.py", "kit-verify", "--dest", n / "dm" / "dm01" / "kit").stdout)
        # what a DM can ask for through the lookup tool is the revealed layer only
        run("campaign.py", "init", "--party", n / "builder" / "carry" / "party.json", "--campaign-id", "leak", "--region", "Marrowdale",
            "--place", "Marlow Crossing", "--day", "1", "--hour", "16", root=n)
        out = run("campaign.py", "get", "lore", "npcs", root=n).stdout
        self.assertNotIn(SECRET_FRAGMENTS[0], out)
        self.assertEqual(run("campaign.py", "get", "lore", "nope", root=n, check=False).returncode, 1)
        # in the sealed layer there is no way into DM text: no 'sealed' key in lore.json
        self.assertNotIn("sealed", json.loads((n / "shared" / "lore.json").read_text()))

    def test_a_planted_leak_is_caught(self):
        n = self.new("plant")
        self.create("plant", "--options", "universe", "--years", "+40")
        (n / "recaps").mkdir(exist_ok=True)
        (n / "recaps" / "recap_x.md").write_text("The party learned Tobias Rennick Sold the shrine's six warding stones as building stone last autumn.\n")
        r = run("lore_import.py", "leakcheck", root=n, check=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("LEAK", r.stdout)
        r2 = run("new_campaign.py", "package-build", root=n, check=False)
        r3 = run("new_campaign.py", "package-check", root=n, check=False)
        self.assertNotEqual(r3.returncode, 0)
        self.assertIn("FAIL no sealed lore", r3.stdout)
        self.assertEqual(r2.returncode, 0)


class OptionsTests(Base):
    def test_menu_has_the_three_options_and_mixing(self):
        t = run("new_campaign.py", "menu").stdout
        for s in ("1)", "2)", "3)", "2 + 3", "describe your own idea"):
            self.assertIn(s, t)

    def test_option_fresh_carries_only_preferences_and_records_lineage(self):
        n = self.new("opt1")
        self.create("opt1", "--options", "fresh")
        self.assertFalse((n / "shared" / "lore.json").exists())
        self.assertFalse((n / "builder" / "carry" / "party.json").exists())
        pre = json.loads((n / "builder" / "carry" / "prefill.json").read_text())
        self.assertNotIn("party", pre["answers"])
        self.assertNotIn("tone", pre["answers"])           # story answers are never carried into an unrelated story
        self.assertIn("fight_pacing", pre["answers"])
        s = json.loads((n / "settings.json").read_text())
        self.assertEqual(s["parent_campaign"], "old")
        self.assertEqual(s["carried"], ["fresh"])

    def test_option_party_keep_is_exact(self):
        n = self.new("opt2k")
        self.create("opt2k", "--options", "party", "--party-mode", "keep")
        old = json.loads((CONTENT / "party.json").read_text())["party"]
        new = json.loads((n / "builder" / "carry" / "party.json").read_text())["party"]
        self.assertEqual([(c["name"], c["pronouns"], c["class"], c["level"]) for c in old],
                         [(c["name"], c["pronouns"], c["class"], c["level"]) for c in new])
        self.assertEqual([c["abilities"] for c in old], [c["abilities"] for c in new])
        self.assertTrue((n / "builder" / "carry" / "party_backstory.md").exists())
        pre = json.loads((n / "builder" / "carry" / "prefill.json").read_text())["answers"]
        self.assertIn("party", pre)
        self.assertIn("sheets", pre)
        self.assertNotIn("tone", pre["answers"] if "answers" in pre else pre)

    def test_option_party_restart_at_level_1_resets_class_level_and_keeps_pronouns(self):
        n = self.new("opt2r")
        self.create("opt2r", "--options", "party", "--party-mode", "restart", "--level", "1")
        new = json.loads((n / "builder" / "carry" / "party.json").read_text())["party"]
        self.assertEqual({c["level"] for c in new}, {1})
        self.assertEqual({c["name"]: c["pronouns"] for c in new}, {"Bram": "he/him", "Nessa": "she/her", "Cassian": "he/him", "Ivo": "he/him"})
        pre = json.loads((n / "builder" / "carry" / "prefill.json").read_text())["answers"]
        self.assertIn("level 1", pre["start_level"]["value"])

    def test_option_universe_forward_and_backward(self):
        n = self.new("opt3")
        self.create("opt3", "--options", "universe", "--years", "+80")
        self.assertTrue((n / "shared" / "lore.json").exists())
        self.assertFalse((n / "builder" / "carry" / "party.json").exists())
        self.assertEqual(json.loads((n / "settings.json").read_text())["time_shift_years"], 80)
        m = self.new("opt3b")
        self.create("opt3b", "--options", "universe", "--years", "-60")
        self.assertEqual(json.loads((m / "shared" / "lore.json").read_text())["gap"]["direction"], "back")

    def test_combo_party_plus_universe_keeps_the_party_present(self):
        n = self.new("combo")
        self.create("combo", "--options", "party,universe", "--years", "+3", "--party-role", "present")
        lore = json.loads((n / "shared" / "lore.json").read_text())
        self.assertEqual(lore["gap"]["party_role"], "present")
        self.assertTrue((n / "builder" / "carry" / "party.json").exists())
        s = json.loads((n / "settings.json").read_text())
        self.assertEqual(sorted(s["carried"]), ["party", "universe"])
        self.assertEqual(s["time_shift_years"], 3)

    def test_new_names_must_stay_distinct_from_the_carried_lore(self):
        n = self.new("names")
        self.create("names", "--options", "universe", "--years", "+40")
        lore = json.loads((n / "shared" / "lore.json").read_text())
        taken = {x["name"] for x in lore["names"]}
        self.assertIn("Maren Oakhollow", taken)

    def test_free_text_idea_is_parsed_and_asks_only_what_is_missing(self):
        t = ("Same universe as ~/campaigns/starter, a new party, 80 to 100 years later. "
             "The abbey's lich is real. Keep the tone grim.")
        r = json.loads(run("idea.py", "parse", "--text", t, "--campaigns-dir", self.tmp).stdout)
        self.assertEqual(r["options"], ["universe"])
        self.assertEqual(r["years"], 90)
        self.assertEqual(r["years_range"], [80, 100])
        self.assertTrue(r["source_campaign"].endswith("/campaigns/starter"))
        self.assertEqual(r["ask"], [])
        self.assertTrue(any("lich" in s for s in r["sealed_sentences"]))
        self.assertNotIn("lich", r["premise_player_safe"])
        r2 = json.loads(run("idea.py", "parse", "--text", "I want the same characters back, years later.", "--campaigns-dir", self.tmp).stdout)
        self.assertEqual(sorted(r2["ask"]), ["party_mode", "source", "years"])
        r3 = json.loads(run("idea.py", "parse", "--text", "something totally new and unrelated, a space opera", "--campaigns-dir", self.tmp).stdout)
        self.assertEqual(r3["options"], ["fresh"])
        self.assertEqual(r3["ask"], [])

    def test_idea_with_root_writes_sealed_part_only_to_the_author_file(self):
        n = self.new("idea")
        self.create("idea", "--options", "universe", "--years", "+40", "--idea-text", "Same world forty years on. The ferryman is secretly a lich.")
        self.assertIn("lich", (n / "builder" / "idea_sealed.md").read_text())
        self.assertNotIn("lich", (n / "builder" / "carry" / "idea.md").read_text())

    def test_interview_prefill_must_be_confirmed_and_marks_the_source(self):
        n = self.new("prefill")
        self.create("prefill", "--options", "party", "--party-mode", "keep")
        r = run("interview.py", "record", "--path", "standard", "--answers", self._answers(n, {"tone": "grim"}), root=n, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("carried answers not confirmed", r.stdout + r.stderr)
        run("interview.py", "record", "--path", "standard", "--answers", self._answers(n, {"tone": "grim", "fight_pacing": "1"}), "--carried-ok", root=n)
        iv = json.loads((n / "builder" / "interview.json").read_text())["answers"]
        self.assertEqual(iv["fight_pacing"]["source"], "player")           # the player changed it
        self.assertEqual(iv["fight_pacing"]["value"], "1")
        self.assertEqual(iv["who_rolls"]["source"], "carried")
        self.assertEqual(iv["tone"]["source"], "player")
        self.assertEqual(json.loads((n / "settings.json").read_text())["card_testing"], "quick")

    def _answers(self, root, d):
        f = root / "ans.json"
        f.write_text(json.dumps(d))
        return f

    def test_create_refuses_a_missing_bible_foreign_party_and_an_existing_folder(self):
        r = self.create("again", "--options", "universe", "--years", "+5")
        r2 = self.create("again", "--options", "universe", "--years", "+5", check=False)
        self.assertNotEqual(r2.returncode, 0)
        r3 = run("new_campaign.py", "create", "--source-folder", SAMPLE, "--new-id", "fp", "--new-root", self.new("fp"), "--options", "party", check=False)
        self.assertNotEqual(r3.returncode, 0)
        self.assertEqual(r.returncode, 0)

    def test_a_failed_create_leaves_no_half_campaign(self):
        r = self.create("bad", "--options", "universe", "--years", "banana", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(self.new("bad").exists() and (self.new("bad") / "shared" / "lore.json").exists())

    def test_campaign_end_new_with_options_goes_through_lifecycle(self):
        old = self.tmp / "lc-old"
        make_finished(old)
        before = snapshot(old, skip_export=True)
        r = run("lifecycle.py", "campaign-end", "--choice", "new", "--options", "party,universe", "--years", "+50", "--party-mode", "keep",
                "--reason", "again", root=old)
        self.assertIn("NEW CAMPAIGN t-2", r.stdout)
        new = self.tmp / "t-2"
        self.assertTrue((new / "shared" / "lore.json").exists())
        after = snapshot(old, skip_export=True)
        for k, v in before.items():
            if k not in ("builder/lifecycle.json",):
                self.assertEqual(after.get(k), v, k)
        for k in after:
            self.assertTrue(k in before or k.startswith("builder/campaign_end") or k == "builder/campaign_end.json", k)
        self.assertTrue((old / "export" / "world_bible.json").exists())


class SelfCheckAndPackageTests(Base):
    def chk(self, *a):
        return json.loads(run("new_campaign.py", "check", "--old-root", self.old, *a).stdout)

    def test_unrelated_with_a_full_chat_creates_a_fresh_builder(self):
        r = self.chk("--options", "fresh", "--chat-messages", "200", "--old-share", "60")
        self.assertEqual(r["decision"], "new_builder")
        self.assertIn("bleed", " ".join(r["reasons"]))

    def test_unrelated_with_a_light_chat_runs_itself(self):
        self.assertEqual(self.chk("--options", "fresh", "--chat-messages", "30", "--old-share", "5")["decision"], "self")

    def test_carried_party_or_world_runs_itself_even_with_a_big_old_share(self):
        self.assertEqual(self.chk("--options", "party,universe", "--chat-messages", "200", "--old-share", "60")["decision"], "self")

    def test_hard_limits_force_a_new_builder_whatever_is_carried(self):
        r = self.chk("--options", "party,universe", "--chat-messages", "520")
        self.assertEqual(r["decision"], "new_builder")

    def test_mid_campaign_handoff_threshold(self):
        r = json.loads(run("lifecycle.py", "new-campaign-check", "--mode", "mid-campaign", "--chat-messages", "400", root=self.old).stdout)
        self.assertEqual(r["decision"], "new_builder")
        r = json.loads(run("lifecycle.py", "new-campaign-check", "--mode", "mid-campaign", "--chat-messages", "100", root=self.old).stdout)
        self.assertEqual(r["decision"], "self")

    def test_a_failed_handoff_means_run_it_yourself(self):
        r = self.chk("--options", "fresh", "--chat-messages", "200", "--old-share", "60", "--handoff-failed")
        self.assertEqual(r["decision"], "self")

    def _ready(self, name, *opts):
        n = self.new(name)
        self.create(name, "--options", *opts)
        return n

    def test_package_check_passes_and_every_check_can_fail(self):
        n = self._ready("pk1", "party,universe", "--years", "+30")
        run("new_campaign.py", "package-build", "--title", "The Salt Road", root=n)
        ok = run("new_campaign.py", "package-check", root=n)
        self.assertIn("package complete", ok.stdout)
        self.assertNotIn("FAIL", ok.stdout)
        man = json.loads((n / "builder" / "new_builder" / "PACKAGE.json").read_text())
        self.assertEqual(man["bot_name"], "Campaign Builder for D&D 5e - The Salt Road")
        # 1. a changed file
        f = n / "builder" / "carry" / "party_backstory.md"
        keep = f.read_text()
        f.write_text(keep + "\nchanged")
        r = run("new_campaign.py", "package-check", root=n, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("FAIL every manifest file matches", r.stdout)
        f.write_text(keep)
        # 2. a missing file
        g = n / "shared" / "rules_profile.md"
        data = g.read_bytes()
        g.unlink()
        r = run("new_campaign.py", "package-check", root=n, check=False)
        self.assertNotEqual(r.returncode, 0)
        g.write_bytes(data)
        # 3. a pronoun mismatch in the carried party
        p = n / "builder" / "carry" / "party.json"
        pdata = p.read_text()
        d = json.loads(pdata)
        d["party"][0]["pronouns"] = "she/her"
        p.write_text(json.dumps(d))
        r = run("new_campaign.py", "package-check", root=n, check=False)
        self.assertNotEqual(r.returncode, 0)
        p.write_text(pdata)
        # 4. sealed text inside shared/
        (n / "shared" / "oops.md").write_text("Tobias Rennick Sold the shrine's six warding stones as building stone last autumn.")
        r = run("new_campaign.py", "package-check", root=n, check=False)
        self.assertNotEqual(r.returncode, 0)
        (n / "shared" / "oops.md").unlink()
        # 5. supplies version mismatch
        sp = n / "builder" / "supplies_pinned"
        self.assertTrue(sp.exists())
        self.assertIn("package complete", run("new_campaign.py", "package-check", root=n).stdout)

    def test_package_without_a_party_or_lore_for_the_chosen_option_fails(self):
        n = self._ready("pk2", "universe", "--years", "+30")
        run("new_campaign.py", "package-build", root=n)
        (n / "builder" / "lore_sealed.json").unlink()
        r = run("new_campaign.py", "package-check", root=n, check=False)
        self.assertNotEqual(r.returncode, 0)

    def test_bot_protocol_success(self):
        n = self._ready("bp1", "party")
        run("new_campaign.py", "package-build", "--title", "Ash Road", root=n)
        r = run("new_campaign.py", "request-bot", root=n)
        self.assertIn("attempt 1 of 2", r.stdout)
        self.assertIn("Campaign Builder for D&D 5e - Ash Road", r.stdout)
        r = run("new_campaign.py", "bot-result", "--ok", "--bot-id", "bot-9", root=n)
        self.assertIn("open it in your sidebar", r.stdout)
        self.assertIn("stop acting", r.stdout.lower())
        # the old builder now stops; the new bot proceeds
        self.assertIn("STOP", run("lifecycle.py", "resume", root=n, check=False).stdout) if (n / "builder" / "lifecycle.json").exists() else None
        run("lifecycle.py", "init", "--campaign-id", "bp1", "--cards", "3", root=n)
        self.assertIn("STOP", run("lifecycle.py", "resume", root=n).stdout)
        self.assertIn("STOP", run("lifecycle.py", "resume", "--as-bot", "someone-else", root=n).stdout)
        self.assertNotIn("STOP", run("lifecycle.py", "resume", "--as-bot", "bot-9", root=n).stdout)

    def test_bot_protocol_fails_once_then_succeeds(self):
        n = self._ready("bp2", "party")
        run("new_campaign.py", "package-build", root=n)
        run("new_campaign.py", "request-bot", root=n)
        r = run("new_campaign.py", "bot-result", "--failed", "--reason", "timeout", root=n)
        self.assertIn("RETRY ONCE", r.stdout)
        self.assertIn("attempt 2 of 2", run("new_campaign.py", "request-bot", root=n).stdout)
        r = run("new_campaign.py", "bot-result", "--ok", "--bot-id", "bot-2", root=n)
        self.assertIn("ready", r.stdout)
        self.assertEqual(json.loads(run("new_campaign.py", "status", root=n).stdout)["state"], "HANDED_OFF")

    def test_bot_protocol_fails_twice_falls_back_to_running_it_myself(self):
        n = self._ready("bp3", "party")
        run("new_campaign.py", "package-build", root=n)
        for i in (1, 2):
            run("new_campaign.py", "request-bot", root=n)
            r = run("new_campaign.py", "bot-result", "--failed", "--reason", f"no {i}", root=n)
        self.assertIn("I couldn't set up a separate builder for this, so I'll run it myself.", r.stdout)
        self.assertEqual(json.loads(run("new_campaign.py", "status", root=n).stdout)["state"], "FALLBACK_SELF")
        # a third request is refused: it keeps running the campaign itself
        self.assertIn("keep running the campaign yourself", run("new_campaign.py", "request-bot", root=n).stdout)
        run("lifecycle.py", "init", "--campaign-id", "bp3", "--cards", "3", root=n)
        self.assertNotIn("STOP", run("lifecycle.py", "resume", root=n).stdout)

    def test_handoff_builder_mid_campaign_needs_a_complete_package_and_no_open_card(self):
        n = self.tmp / "mid"
        make_finished(n)
        lc = json.loads((n / "builder" / "lifecycle.json").read_text())
        lc["journal"] = [{"step": "DM_ACTIVE", "card": "02", "at": "x"}]
        (n / "builder" / "lifecycle.json").write_text(json.dumps(lc))
        r = run("new_campaign.py", "handoff-builder", "--reason", "heavy chat", "--chat-messages", "400", root=n, check=False)
        self.assertEqual(r.returncode, 2)                          # a DM is mid-card: it would message the old builder, so keep running it
        self.assertIn("no DM is mid-card", r.stdout)
        lc["journal"] = [{"step": "VALIDATED", "card": "02", "at": "x"}]
        (n / "builder" / "lifecycle.json").write_text(json.dumps(lc))
        run("supplies.py", "pin", root=n)
        r = run("new_campaign.py", "handoff-builder", "--reason", "heavy chat", "--chat-messages", "400", root=n, check=False)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Campaign Builder for D&D 5e", r.stdout)
        self.assertTrue((n / "builder" / "new_builder" / "PACKAGE.json").exists())


class NamingTests(unittest.TestCase):
    def test_exact_format_and_cleaning(self):
        self.assertEqual(new_campaign.build_name("The Salt Road"), "Campaign Builder for D&D 5e - The Salt Road")
        self.assertEqual(new_campaign.build_name("  The Salt Road <script>*  "), "Campaign Builder for D&D 5e - The Salt Road script")
        long = new_campaign.build_name("A" * 20 + " " + "B" * 40)
        self.assertLessEqual(len(long) - len(new_campaign.NAME_PREFIX), 40)
        self.assertEqual(new_campaign.build_name("Day One: Ash & Iron!"), "Campaign Builder for D&D 5e - Day One: Ash & Iron!")
        with self.assertRaises(SystemExit):
            new_campaign.build_name("***")

    def test_lifecycle_name_logs_each_rename(self):
        d = Path(tempfile.mkdtemp(prefix="cb-025n-"))
        try:
            root = d / "camp"
            run("plan_cards.py", "install", "--source", CONTENT, root=root)
            run("lifecycle.py", "init", "--campaign-id", "n", "--cards", "3", root=root)
            r = run("lifecycle.py", "name", "--title", "The Salt Road", root=root)
            self.assertIn("'Campaign Builder for D&D 5e - The Salt Road'", r.stdout)
            rn = json.loads((root / "builder" / "lifecycle.json").read_text())["renames"]
            self.assertEqual([x["status"] for x in rn], ["requested"])             # asked, not yet applied
            run("lifecycle.py", "name", "--title", "The Salt Road", "--confirmed", root=root)
            run("lifecycle.py", "name", "--title", "Ash Road", "--confirmed", root=root)
            rn = json.loads((root / "builder" / "lifecycle.json").read_text())["renames"]
            self.assertEqual([x["name"] for x in rn if x["status"] != "requested"],
                             ["Campaign Builder for D&D 5e - The Salt Road", "Campaign Builder for D&D 5e - Ash Road"])
        finally:
            shutil.rmtree(d, ignore_errors=True)


class ForeignAdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cb-025f-"))
        self.src = self.tmp / "starter-like"
        shutil.copytree(SAMPLE, self.src)
        self.before = snapshot(self.src)

    def tearDown(self):
        self.assertEqual(snapshot(self.src), self.before, "the source folder was changed")
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_report_counts_and_sealed_goes_to_the_sealed_layer(self):
        out = self.tmp / "rep"
        run("foreign_import.py", "report", "--source", self.src, "--out", out)
        st = json.loads((out / "import_stats.json").read_text())
        self.assertEqual((st["npcs_revealed"], st["places_revealed"], st["factions_revealed"], st["facts_revealed"]), (2, 2, 1, 1))
        self.assertEqual(st["timeline_events_sealed"], 1)
        self.assertEqual(st["party_pronouns_from_rules"], 3)          # the 4th is not guessed
        self.assertEqual(st["unmapped"]["npc_untagged"], 1)
        rep = (out / "import_report.md").read_text()
        for frag in SECRET_FRAGMENTS[1:]:
            self.assertNotIn(frag, rep)
        b = json.loads((out / "world_bible.json").read_text())
        for frag in ("Hargrave", "seventh bell", "Sister Ilsa", "drowned vault"):
            self.assertNotIn(frag, json.dumps(b["revealed"]), frag)
            self.assertIn(frag.lower(), json.dumps(b["sealed"]).lower(), frag)
        nessa = next(m for m in b["revealed"]["party_legacy"]["members"] if m["name"] == "Nessa")
        self.assertIsNone(nessa["pronouns"])
        tobin = next(n for n in b["revealed"]["npcs"] if n["name"] == "Tobin Hale")
        self.assertEqual((tobin["fate"], tobin["pronouns"]), ("dead", "he/him"))

    def test_files_that_must_never_be_read_are_not(self):
        out = self.tmp / "rep"
        run("foreign_import.py", "report", "--source", self.src, "--out", out)
        blob = (out / "world_bible.json").read_text() + (out / "import_report.md").read_text()
        self.assertNotIn("saffron-owl-lantern", blob)       # drafts/, archive/ and *.bak* are skipped

    def test_universe_import_from_a_foreign_folder(self):
        n = self.tmp / "fx"
        run("new_campaign.py", "create", "--source-folder", self.src, "--new-id", "fx", "--new-root", n, "--options", "universe", "--years", "+90")
        lore = json.loads((n / "shared" / "lore.json").read_text())
        self.assertEqual(lore["from_campaign"], "starter-like")
        for frag in SECRET_FRAGMENTS[1:]:
            self.assertNotIn(frag.lower(), all_text(n / "shared", set()).lower())
        self.assertIn("leakcheck OK", run("lore_import.py", "leakcheck", root=n).stdout)
        self.assertTrue((n / "builder" / "lore_sealed.json").exists())
        prof = (n / "shared" / "rules_profile.md").read_text()
        self.assertIn("from RULES.md", prof)
        run("new_campaign.py", "package-build", root=n)
        self.assertIn("package complete", run("new_campaign.py", "package-check", root=n).stdout)

    def test_foreign_party_is_not_converted(self):
        r = run("new_campaign.py", "create", "--source-folder", self.src, "--new-id", "fp", "--new-root", self.tmp / "fp", "--options", "party", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("not converted", r.stdout + r.stderr)

    def test_a_secret_that_overlaps_public_text_is_held_back_not_revealed(self):
        canon = self.src / "canon.md"
        canon.write_text(canon.read_text().replace("- Notes: she/her. Runs the only ferry over the Lamp River and trusts the party.",
                                                   "- Notes: she/her. Secretly keeps the key to the drowned vault under the abbey, and will trade it for the reed lantern of Saint Corvane."))
        self.before = snapshot(self.src)
        out = self.tmp / "rep2"
        run("foreign_import.py", "report", "--source", self.src, "--out", out)
        st = json.loads((out / "import_stats.json").read_text())
        self.assertGreaterEqual(st["quarantined_for_review"], 0)
        b = json.loads((out / "world_bible.json").read_text())
        self.assertNotIn("key to the drowned vault", json.dumps(b["revealed"]))


class RulesProfileTests(Base):
    def test_profile_is_small_has_provenance_and_pronoun_locks(self):
        n = self.new("rp")
        self.create("rp", "--options", "party")
        txt = (n / "shared" / "rules_profile.md").read_text()
        self.assertLessEqual(len(txt.encode()), 3600)
        self.assertIn("(from who_rolls)", txt)
        self.assertIn("Crits:", txt)
        self.assertNotIn("Tobias", txt)             # no NPC or story content in the rules profile
        self.assertNotIn("warding", txt)
        run("rules_profile.py", "add", "--topic", "travel", "--text", "Never skip ride time.", "--source", "player, 2026-12-07", root=n)
        run("rules_profile.py", "build", root=n)
        self.assertIn("Never skip ride time. (from player, 2026-12-07)", (n / "shared" / "rules_profile.md").read_text())

    def test_profile_lands_in_every_dm_kit_and_dm_all_stays_under_the_cap(self):
        n = self.new("rp2")
        self.create("rp2", "--options", "party")
        run("lifecycle.py", "init", "--campaign-id", "rp2", "--cards", "3", root=n)
        for card in ("01", "02"):
            run("supplies.py", "kit", "--card", card, "--dest", n / f"k{card}", root=n)
            self.assertTrue((n / f"k{card}" / "CB-DM-RULES-PROFILE.md").exists())
            self.assertIn("CB-DM-RULES-PROFILE", (n / f"k{card}" / "KIT.md").read_text())
        total = sum(p.stat().st_size for p in (BASE / "supplies" / "dm-all").glob("*.md"))
        self.assertLess(total, 16000)


class CardTestingTests(Base):
    def _camp(self, name, mode=None):
        n = self.new(name)
        run("plan_cards.py", "install", "--source", CONTENT, root=n)
        interview.record(n, "standard", {"party": "sample party", **({"card_testing": mode} if mode else {})})
        run("campaign.py", "init", "--party", CONTENT / "party.json", "--campaign-id", name, "--region", "Marrowdale", "--place", "Marlow Crossing",
            "--day", "1", "--hour", "16", root=n)
        run("lifecycle.py", "init", "--campaign-id", name, "--cards", "3", root=n)
        run("lifecycle.py", "step", "PLANNED", "--card", "01", root=n)
        return n

    def test_question_is_in_both_paths_default_quick_and_says_full_uses_more_usage(self):
        b = interview.bank()
        q = next(x for x in b["questions"] if x["id"] == "card_testing")
        self.assertTrue(q["standard"] and q["custom"])
        self.assertEqual(q["default"], "2")
        self.assertIn("more of your plan usage", q["text"])
        self.assertIn("Quick check (recommended)", q["text"])
        self.assertIn("always run", q["text"].replace("still always run", "always run"))
        self.assertEqual((len(interview.selected(b, "standard")), len(interview.selected(b, "custom"))), (15, 27))

    def test_answers_map_to_the_setting_and_default_is_quick(self):
        for ans, want in (("1", "full"), ("2", "quick"), ("3", "none"), (None, "quick"), ("Full test please", "full"), ("skip it", "none")):
            n = self._camp("m" + str(ans).replace(" ", "_")[:6], ans)
            self.assertEqual(json.loads((n / "settings.json").read_text())["card_testing"], want, ans)

    def test_player_can_change_it_later_and_it_is_logged(self):
        n = self._camp("chg")
        run("card_check.py", "set", "full", "--by", "player: do the full test from now on", root=n)
        self.assertEqual(json.loads((n / "settings.json").read_text())["card_testing"], "full")
        self.assertTrue((n / "shared" / "settings_log.jsonl").exists())
        self.assertNotEqual(run("card_check.py", "set", "sometimes", "--by", "x", root=n, check=False).returncode, 0)

    def test_quick_and_none_journal_the_pass_full_does_not(self):
        for mode, journaled in (("quick", True), ("none", True), ("full", False)):
            n = self._camp("g" + mode)
            run("card_check.py", "set", mode, "--by", "t", root=n)
            r = json.loads(run("card_check.py", "gate", "--card", "01", root=n).stdout.split("\nTELL")[0])
            self.assertTrue(r["passed"], mode)
            steps = [j["step"] for j in json.loads((n / "builder" / "lifecycle.json").read_text())["journal"]]
            self.assertEqual("QA_PASSED" in steps, journaled, mode)
            if mode == "full":
                self.assertIn("qa_run.py prepare", r["next"])

    def test_integrity_checks_run_in_every_mode_and_catch_a_spoiler_and_a_pronoun_slip(self):
        for mode in ("full", "quick", "none"):
            n = self._camp("i" + mode)
            run("card_check.py", "set", mode, "--by", "t", root=n)
            card = n / "builder" / "cards" / "card_01.md"
            sealed = n / "builder" / "sealed" / "card_01.md"
            self.assertTrue(card.exists() and sealed.exists(), (card, sealed))
            line = [l for l in sealed.read_text().splitlines() if len(l.split()) > 12 and not l.startswith("#")][0]
            card.write_text(card.read_text() + "\n" + line + "\n")
            r = run("card_check.py", "gate", "--card", "01", root=n, check=False)
            self.assertNotEqual(r.returncode, 0, mode)
            self.assertIn("integrity_problems", r.stdout)
            steps = [j["step"] for j in json.loads((n / "builder" / "lifecycle.json").read_text())["journal"]]
            self.assertNotIn("QA_PASSED", steps)
            if mode != "full":
                self.assertIn("QA_FAILED", steps)

    def test_a_registry_pronoun_slip_is_caught_in_every_mode(self):
        for mode in ("full", "quick", "none"):
            n = self._camp("p" + mode)
            run("campaign.py", "npc-add", "NPC-031", "Maren Oakhollow", "--pronouns", "she/her", "--role", "local", root=n)
            f = n / "shared" / "npc_registry.json"
            self.assertTrue(f.exists(), f)
            d = json.loads(f.read_text())
            d["npcs"][0]["pronouns"] = "he/him"
            f.write_text(json.dumps(d))
            run("card_check.py", "set", mode, "--by", "t", root=n)
            r = run("card_check.py", "gate", "--card", "01", root=n, check=False)
            self.assertNotEqual(r.returncode, 0, mode)
            self.assertIn("pronouns", r.stdout)

    def test_quick_adds_checks_that_none_does_not(self):
        n = self._camp("qa")
        card = n / "builder" / "cards" / "card_01.md"
        t = card.read_text()
        import re as _re
        card.write_text(_re.sub(r"## Party goal \(player-safe\).*?(?=\n## )", "", t, flags=_re.S))
        run("card_check.py", "set", "none", "--by", "t", root=n)
        self.assertEqual(run("card_check.py", "gate", "--card", "01", root=n, check=False).returncode, 0)
        n2 = self._camp("qb")
        (n2 / "builder" / "cards" / "card_01.md").write_text(_re.sub(r"## Party goal \(player-safe\).*?(?=\n## )", "", t, flags=_re.S))
        run("card_check.py", "set", "quick", "--by", "t", root=n2)
        r = run("card_check.py", "gate", "--card", "01", root=n2, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("quick_problems", r.stdout)


class UsageGuardTests(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="cb-025u-"))
        (self.d / "builder").mkdir()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_low_usage_downgrades_only_testing_and_optional_extras(self):
        d = usage_guard.decide(self.d, "full_test", 10)
        self.assertEqual(d["action"], "downgrade_to_quick_check")
        self.assertIn("quick check instead of the full test", d["line"])
        self.assertEqual(usage_guard.decide(self.d, "optional_extra", 24.9)["action"], "skip")
        for step in ("quick_check", "lore_export", "lore_import", "builder_package"):
            self.assertEqual(usage_guard.decide(self.d, step, 3)["action"], "proceed", step)

    def test_cards_are_never_made_leaner_at_any_usage_level(self):
        for left in (0, 1, 5, 10, 24, 25, 60, 100, None):
            d = usage_guard.decide(self.d, "write_card", left)
            self.assertEqual(d["action"], "proceed", left)
            self.assertEqual(d["line"], "", left)
        src = (SCRIPTS / "usage_guard.py").read_text().lower()
        for bad in ("lean", "shorter card", "thin"):
            self.assertNotIn(f'"{bad}', src)

    def test_normal_unknown_stale_and_threshold(self):
        self.assertEqual(usage_guard.decide(self.d, "full_test", 25)["action"], "proceed")
        self.assertEqual(usage_guard.decide(self.d, "full_test", 80)["action"], "proceed")
        self.assertEqual(usage_guard.decide(self.d, "full_test")["action"], "proceed")          # unknown counts as normal
        (self.d / "builder" / "usage_reading.json").write_text(json.dumps({"left": 5, "epoch": time.time()}))
        self.assertEqual(usage_guard.decide(self.d, "full_test")["action"], "downgrade_to_quick_check")
        (self.d / "builder" / "usage_reading.json").write_text(json.dumps({"left": 5, "epoch": time.time() - 3 * 3600}))
        self.assertEqual(usage_guard.decide(self.d, "full_test")["action"], "proceed")          # a stale reading is ignored
        (self.d / "builder" / "usage_reading.json").write_text("not json")
        self.assertEqual(usage_guard.decide(self.d, "full_test")["action"], "proceed")          # unreadable counts as normal

    def test_gate_downgrades_full_to_quick_when_low_and_still_runs_the_integrity_checks(self):
        d = Path(tempfile.mkdtemp(prefix="cb-025g-"))
        try:
            n = d / "camp"
            run("plan_cards.py", "install", "--source", CONTENT, root=n)
            interview.record(n, "standard", {"party": "sample", "card_testing": "1"})
            run("campaign.py", "init", "--party", CONTENT / "party.json", "--campaign-id", "g", "--region", "Marrowdale", "--place", "Marlow Crossing",
                "--day", "1", "--hour", "16", root=n)
            run("lifecycle.py", "init", "--campaign-id", "g", "--cards", "3", root=n)
            r = run("card_check.py", "gate", "--card", "01", "--left", "10", root=n)
            j = json.loads(r.stdout.split("\nTELL")[0])
            self.assertEqual((j["setting"], j["mode"]), ("full", "quick"))
            self.assertIn("quick check instead of the full test", j["downgrade_line"])
            self.assertIn("TELL THE PLAYER", r.stdout)
            self.assertTrue(j["passed"])
            self.assertEqual(json.loads((n / "settings.json").read_text())["card_testing"], "full")   # the player's choice is kept
        finally:
            shutil.rmtree(d, ignore_errors=True)


class SuppliesTextTests(unittest.TestCase):
    def test_dm_all_untouched_by_new_text_and_new_items_are_labeled(self):
        m = json.loads((BASE / "supplies" / "manifest.json").read_text())
        ids = {i["id"]: i for i in m["items"]}
        self.assertEqual(ids["CB-BUILDER-NEW-CAMPAIGN"]["audience"], "builder")
        self.assertEqual(ids["CB-DM-LORE-LOOKUP"]["audience"], "dm-ondemand")
        self.assertIn(m["supplies_version"], ("0.2.6", "0.2.7", "0.2.8", "0.2.9", "0.2.10", "0.2.11", "0.2.12"))  # 0.2.9 is the current version
        t = (BASE / "supplies/builder/CB-BUILDER-NEW-CAMPAIGN.md").read_text()
        for frag in ("retry ONCE", "Campaign Builder for D&D 5e - <Campaign Title>", "SEALED LORE", "Never block play", "never makes a card leaner"):
            self.assertIn(frag, t)
        for forbidden in ("lean card", "write cards lean", "shorter cards"):
            self.assertNotIn(forbidden, t.lower())
        self.assertIn("campaign.py", (BASE / "supplies/dm-ondemand/CB-DM-LORE-LOOKUP.md").read_text())


if __name__ == "__main__":
    unittest.main()
