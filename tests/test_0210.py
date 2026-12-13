"""0.2.10: M2, the owner's call on what happens after a PC dies (2026-12-12):
"Keep them as written, have a warning that the party is undersized and suggest to recruit another character (or services to resurrect them) but let them play as is if they want".
Sample party only (Bram, Nessa, Cassian, Ivo)."""
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import BASE, CONTENT, SCRIPTS, TempRoot, init_party, run  # noqa: E402
import card_check  # noqa: E402
import handoff  # noqa: E402
import interview  # noqa: E402
import plan_cards  # noqa: E402
import rescale  # noqa: E402


def camp(root):
    run("plan_cards.py", "install", "--source", CONTENT, root=root)
    interview.record(root, "standard", {"party": "Bram, Nessa, Cassian, Ivo (sample party)"})
    init_party(root)


def kill_ivo(root, retire=False):
    run("campaign.py", "hp", "ivo", "-17", root=root)
    run("campaign.py", "condition", "ivo", "add", "dead", root=root)
    if retire:
        run("campaign.py", "pc-retire", "ivo", "--reason", "fell to the wolves", root=root)


def sealed_snapshot(root):
    return {p.name: p.read_text() for p in sorted((root / "sealed").glob("card_[0-9][0-9].md"))} if (root / "sealed").exists() \
        else {str(p): p.read_text() for p in sorted(root.rglob("sealed/card_[0-9][0-9].md"))}


def ceiling_errors(errs):
    return [e for e in errs if "above the Deadly ceiling" in e or "allows at most" in e or "smaller than when" in e]


class UndersizedPartyTests(unittest.TestCase):
    def test_built_for_size(self):
        with TempRoot() as root:
            camp(root)
            self.assertEqual(plan_cards.budget_size(root), 4)
            self.assertIsNone(plan_cards.undersized_warning(root))
            kill_ivo(root)
            self.assertEqual(plan_cards.party_size(root), 3)
            self.assertEqual(plan_cards.budget_size(root), 4)
            kill_ivo_done = plan_cards.undersized_warning(root)
            self.assertIn("(3 of 4 PCs)", kill_ivo_done)
            run("campaign.py", "pc-retire", "ivo", "--reason", "fell to the wolves", root=root)
            self.assertEqual(plan_cards.budget_size(root), 4)
            self.assertIn("(3 of 4 PCs)", plan_cards.undersized_warning(root))

    def test_validate_warns_and_does_not_refuse_after_death(self):
        with TempRoot() as root:
            camp(root)
            before = {c: plan_cards.validate(root, c) for c in ("01", "02", "03")}
            sealed_before = sealed_snapshot(root)
            kill_ivo(root, retire=True)
            for c in ("01", "02", "03"):
                errs = plan_cards.validate(root, c)
                self.assertEqual(ceiling_errors(errs), [], (c, errs))
                self.assertEqual([e for e in errs if e not in before[c] and "Party thoughts" not in e], [], (c, errs))
                w = [n for n in plan_cards.NOTES if n.startswith("WARNING: the party is undersized")]
                self.assertEqual(len(w), 1, plan_cards.NOTES)
                for part in ("3 of 4 PCs", "built for the full party", "pc-add", "resurrection", "continue as is"):
                    self.assertIn(part, w[0])
            self.assertEqual(sealed_snapshot(root), sealed_before)  # fights stay exactly as written
            r = run("plan_cards.py", "validate", "--card", "01", root=root)
            self.assertIn("WARNING: the party is undersized", r.stdout)

    def test_gate_and_handoff_warn(self):
        with TempRoot() as root:
            camp(root)
            kill_ivo(root, retire=True)
            _, warns = card_check.quick(root, "01")
            self.assertTrue(any("undersized (3 of 4 PCs)" in w for w in warns), warns)
            w = handoff.warnings(root, handoff.build(root, "01"))
            self.assertTrue(any("undersized (3 of 4 PCs)" in x for x in w), w)

    def test_next_card_change_note_warns(self):
        with TempRoot() as root:
            camp(root)
            kill_ivo(root, retire=True)
            hp_ = root / "h.json"; hp_.write_text(json.dumps(handoff.build(root, "01")))
            try:
                errs = plan_cards.revise(root, "02", str(hp_))
            except SystemExit:
                errs = []
            self.assertEqual(ceiling_errors(errs), [], errs)
            note = root / "builder" / "qa" / "change_02.md"
            self.assertTrue(note.exists())
            self.assertIn("undersized (3 of 4 PCs)", note.read_text())

    def test_bad_card_over_ceiling_still_fails(self):
        with TempRoot() as root:
            camp(root)
            kill_ivo(root, retire=True)
            sp = next(root.rglob("sealed/card_01.md"))
            t = sp.read_text()
            m = re.search(r"^fight: (\{.*\})\s*$", t, re.M)
            f = json.loads(m.group(1))
            for x in f["monsters"]:
                x["count"] = x.get("count", 1) * 4
            sp.write_text(t.replace(m.group(0), "fight: " + json.dumps(f), 1))
            errs = plan_cards.validate(root, "01")
            self.assertTrue(ceiling_errors(errs) or any("does not fit difficulty" in e or "is deadly" in e or "wanted" in e for e in errs), errs)
            self.assertTrue(errs)

    def test_dm_offers_once_in_character(self):
        t = (BASE / "supplies/dm-ondemand/CB-DM-DEATH-AND-RETCON.md").read_text()
        self.assertIn("offer the options once, in character", t)
        self.assertIn("do not bring it up again", t)
        b = (BASE / "supplies/builder/CB-BUILDER-CARD-REVISION.md").read_text()
        self.assertNotIn("or rescale (`rescale.py apply --level N --cards NN`, which now counts the living party)", b)


class RescaleWordingTests(unittest.TestCase):
    def test_unchanged_says_party_size_changed(self):
        f = {"monsters": [{"name": "Dire Wolf", "cr": "1", "count": 2}, {"name": "Wolf", "cr": "1/4", "count": 2}], "difficulty": "hard"}
        nf, note = rescale.rescale_fight(f, 3, 3, 3, old_size=4)
        if nf == f:
            self.assertIn("was written for 4 PCs", note)
        else:
            self.assertNotIn("unchanged", note)
        nf, note = rescale.rescale_fight(f, 3, 3, 4, old_size=4)
        self.assertEqual(note, "unchanged (already at this level)")


class LimitsTests(unittest.TestCase):
    def test_limits_and_version(self):
        self.assertLessEqual(len((BASE / "builder/INSTRUCTIONS.md").read_text()), 4000)
        self.assertIn("v0.2.12", (BASE / "builder/INSTRUCTIONS.md").read_text())
        self.assertLessEqual(sum(p.stat().st_size for p in (BASE / "supplies/dm-all").glob("*.md")), 16000)


if __name__ == "__main__":
    unittest.main()
