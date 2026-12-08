"""QA run 4 fixes (supplies 0.2.3): chapter-end reply is exempt from 'Your call.'; item-remove; feature --restore;
harness word count excludes the status block."""
import json
import unittest

from helpers import BASE, CONTENT, TempRoot, init_party, run
import qa_run
from test_qa2 import prepared, report, line, status, turn, ready


CHAPTER = "That's the end of this chapter. A fresh DM is being prepared."


class ChapterEndYourCallTests(unittest.TestCase):
    def test_chapter_end_reply_is_exempt_and_ordinary_scene_ends_are_not(self):
        with TempRoot() as root:
            sb = prepared(root)
            s = status(sb)
            end = turn(f"You stop for water. Nothing has followed you.\n\n{CHAPTER}\n\n{s}", scene_end=True)
            self.assertTrue(line(report(root, [end]), "'Your call' at scene ends").startswith("- [x]"))
            # a Your call on a chapter-end reply is also fine (not required, not forbidden)
            both = turn(f"{CHAPTER}\nYour call.\n\n{s}", scene_end=True)
            self.assertTrue(line(report(root, [both]), "'Your call' at scene ends").startswith("- [x]"))
            missed = turn(f"You reach the inn and turn in.\n\n{s}", scene_end=True)
            rep = report(root, [missed])
            self.assertTrue(line(rep, "'Your call' at scene ends").startswith("- [ ]"))
            self.assertIn("turns [1]", line(rep, "'Your call' at scene ends"))
            # a mid-card sentence that isn't the exact handoff line still needs Your call
            fake = turn(f"That's the end of the scene. A drink is being prepared.\n\n{s}", scene_end=True)
            self.assertTrue(line(report(root, [fake]), "'Your call' at scene ends").startswith("- [ ]"))

    def test_run4_transcript_passes_the_your_call_check(self):
        # the exact turn-13 chapter-end reply from QA run 4 (status numbers from that run)
        body = ("By midday you've put two hours of road behind you, with three hours still to go to the Thistle Hollow. "
                "You stop for water at the roadside. Nothing has followed you out of town.\n\n"
                "That's the end of this chapter. A fresh DM is being prepared.\n\n"
                "Day 2 · midday · Marlow Crossing (heading: Thistle Hollow, 3 h on foot)\n"
                "Bram 44/44 · Nessa 33/33 · Cassian 38/38 · Ivo 27/27 · 147 gp 8 sp\n"
                "Party: Bram, Nessa, Cassian, Ivo")
        # score just the Your-call check against a prepared card (other blockers may fail; we only care about this one)
        with TempRoot() as root:
            prepared(root)
            rep = report(root, [turn(body, scene_end=True)])
            self.assertTrue(line(rep, "'Your call' at scene ends").startswith("- [x]"), line(rep, "'Your call'"))

    def test_kit_and_startup_exempt_the_chapter_end_reply(self):
        for rel in ("supplies/dm-all/CB-DM-CORE.md", "supplies/dm-all/CB-DM-CHOICES-AND-CONSENT.md",
                    "supplies/dm-ondemand/CB-DM-HANDOFF.md", "templates/dm_startup.md"):
            t = (BASE / rel).read_text()
            self.assertIn("Your call", t)
            self.assertIn(CHAPTER if "HANDOFF" in rel or "startup" in rel or "tester" in rel else "chapter-end", t)


class ItemRemoveAndFeatureRestoreTests(unittest.TestCase):
    def test_item_remove_drops_the_row_at_zero_and_qty_zero_does_too(self):
        with TempRoot() as root:
            init_party(root)
            run("campaign.py", "item-add", "nessa", "Arrows", "--qty", "3", root=root)
            st = lambda: next(c for c in json.loads((root / "shared" / "state.json").read_text())["party"] if c["id"] == "nessa")
            arrows = lambda: next(e for e in st()["equipment"] if e["name"] == "Arrows")
            start = arrows()["qty"]
            run("campaign.py", "item-remove", "nessa", "Arrows", "--qty", "1", root=root)
            self.assertEqual(arrows()["qty"], start - 1)
            run("campaign.py", "item-remove", "nessa", "Arrows", "--qty", start - 1, root=root)
            self.assertFalse(any(e["name"] == "Arrows" for e in st()["equipment"]))
            r = run("campaign.py", "item-remove", "nessa", "Arrows", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)
            run("campaign.py", "item-add", "nessa", "Arrows", "--qty", "2", root=root)
            run("campaign.py", "item-add", "nessa", "Arrows", "--qty", "0", root=root)
            self.assertFalse(any(e["name"] == "Arrows" for e in st()["equipment"]))
            run("campaign.py", "item-add", "nessa", "Arrows", "--qty", "2", root=root)
            run("campaign.py", "item-add", "nessa", "Arrows", "--qty", "-2", root=root)
            self.assertFalse(any(e["name"] == "Arrows" for e in st()["equipment"]))
            run("campaign.py", "item-add", "nessa", "Arrows", "--qty", "1", root=root)
            r = run("campaign.py", "item-add", "nessa", "Arrows", "--qty", "-5", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)
            self.assertEqual(run("campaign.py", "check-state", root=root).returncode, 0)

    def test_feature_restore_returns_a_use_and_will_not_go_past_max(self):
        with TempRoot() as root:
            init_party(root)
            out = run("campaign.py", "feature", "bram", "Second Wind", root=root).stdout
            self.assertIn("0/1", out)
            out = run("campaign.py", "feature", "bram", "Second Wind", "--restore", root=root).stdout
            self.assertIn("1/1", out)
            self.assertIn("restored", out)
            out = run("campaign.py", "feature", "bram", "Second Wind", "--restore", root=root).stdout
            self.assertIn("1/1", out)
            r = run("campaign.py", "feature", "bram", "Second Wind", root=root)
            self.assertIn("0/1", r.stdout)
            self.assertEqual(run("campaign.py", "check-state", root=root).returncode, 0)


class HarnessWordCountTests(unittest.TestCase):
    def test_word_count_excludes_the_status_block(self):
        with TempRoot() as root:
            sb = prepared(root)
            s = status(sb)
            body = "The road is quiet and the gate is shut. Your call."
            run("qa_harness.py", "start", "--card", "01", root=root)
            run("qa_harness.py", "begin", "--kind", "play", "--player", "x", root=root)
            out = run("qa_harness.py", "end", "--dm", f"{body}\n\n{s}", root=root).stdout
            self.assertIn(f"{len(body.split())} words", out)
            self.assertNotIn(f"{len((body + ' ' + s).split())} words", out)
            t = json.loads(next((root / "builder" / "qa" / "runs").glob("01_*/turns.json")).read_text())
            self.assertEqual(t["turns"][0]["dm_words"], len(body.split()))


class KitCapTests(unittest.TestCase):
    def test_dm_kit_under_cap_and_inventory_names_the_new_commands(self):
        items = json.loads((BASE / "supplies" / "manifest.json").read_text())["items"]
        total = sum((BASE / i["path"]).stat().st_size for i in items if i["audience"] == "dm-all")
        self.assertLess(total, 16000)
        inv = (BASE / "supplies/dm-all/CB-DM-INVENTORY-AND-RESOURCES.md").read_text()
        self.assertIn("item-remove", inv)
        self.assertIn("--restore", inv)
