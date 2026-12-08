import json
import unittest
from pathlib import Path
from helpers import BASE, CONTENT, TempRoot, init_party, run
import pronouns
import name_check
import interview
import peek
import plan_cards


PEOPLE = {"Bram": "he/him", "Nessa": "she/her", "Maren Oakhollow": "she/her", "Tobias Rennick": "he/him", "Mystery Man": None}


class PronounTests(unittest.TestCase):
    def test_ok_and_mismatch(self):
        self.assertEqual(pronouns.check("Nessa draws her bow. She fires.", PEOPLE), [])
        self.assertEqual(pronouns.check("Maren wipes her hands. Tobias crosses his arms.", PEOPLE), [])
        self.assertTrue(pronouns.check("Maren nods. He looks tired.", PEOPLE))
        self.assertTrue(pronouns.check("Mystery Man waves.", PEOPLE))
        self.assertEqual(pronouns.check("Nessa's arrow flies; she grins.", PEOPLE), [])


class NameTests(unittest.TestCase):
    def test_rules(self):
        self.assertTrue(name_check.check_name("Hessa", ["Nessa"]))
        self.assertTrue(name_check.check_name("Maran Gale", ["Maren Oakhollow"]))
        self.assertTrue(name_check.check_name("Oakhollow Jr", ["Maren Oakhollow"]))
        self.assertEqual(name_check.check_name("Orla Finch", ["Maren Oakhollow", "Tobias Rennick", "Bram", "Nessa", "Cassian", "Ivo"]), [])

    def test_canon_registry_clean(self):
        r = run("name_check.py", "registry", CONTENT / "npc_registry.json")
        self.assertIn("names OK", r.stdout)


class InterviewTests(unittest.TestCase):
    def test_counts_and_rules(self):
        b = interview.bank()
        self.assertEqual(len(interview.selected(b, "standard")), 15)
        self.assertEqual(len(interview.selected(b, "custom")), 27)
        self.assertEqual(len(interview.selected(b, "custom", True)), 37)
        self.assertFalse(any(q["id"] == "edition" for q in b["questions"]))
        std = [q["id"] for q in interview.selected(b, "standard")]
        cus = [q["id"] for q in interview.selected(b, "custom")]
        self.assertEqual(std[std.index("tone") + 1], "setting_type")
        self.assertEqual(cus[cus.index("tone") + 1], "setting_type")
        self.assertIn("setting_type", std)
        self.assertNotIn("setting", std)  # seed stays on Custom only; Standard uses the default
        self.assertIn("setting", cus)
        self.assertNotIn("dice_companion", cus)  # moved to optional
        self.assertTrue(next(q for q in b["questions"] if q["id"] == "dice_companion").get("optional"))
        stq = next(q for q in b["questions"] if q["id"] == "setting_type")
        self.assertEqual(stq["default"], "classic medieval fantasy")
        for word in ("classic medieval fantasy", "low-magic", "high fantasy", "sci-fantasy", "custom"):
            self.assertIn(word, stq["text"])
        with self.assertRaises(SystemExit):
            interview.selected(b, "")
        with TempRoot() as root:
            with self.assertRaises(SystemExit):
                interview.record(root, "standard", {"humor": "none"}, b)  # not on the standard path
            with self.assertRaises(SystemExit):
                interview.record(root, "standard", {}, b)  # party has no default
            out = interview.record(root, "standard", {"party": "four"}, b)
            self.assertEqual(out["answers"]["humor"]["source"], "default")
            self.assertEqual(out["answers"]["setting_type"]["value"], "classic medieval fantasy")
            self.assertEqual(out["answers"]["setting_type"]["source"], "default")
            st = json.loads((root / "settings.json").read_text())
            self.assertFalse(st["watchdog_enabled"])
            self.assertEqual(st["dm_message_cap"], 250)
            self.assertFalse(any("sitting" in q["text"].lower() or "messages per" in q["text"].lower() or q["id"] == "watchdog" for q in b["questions"]))
            length = next(q for q in b["questions"] if q["id"] == "length")
            self.assertIn("one-shot", length["text"])
            self.assertNotIn("sitting", length["text"])


class ReconcileTests(unittest.TestCase):
    def test_mixed_published_works_need_a_follow_up(self):
        r = interview.reconcile("classic medieval fantasy", "grimdark", "The Expanse and Game of Thrones")
        self.assertTrue(r["needed"])
        q = r["question"]
        self.assertIn("the grit from The Expanse", q)
        self.assertIn("the politics from Game of Thrones", q)
        self.assertIn("medieval world", q)

    def test_same_genre_or_matching_setting_needs_no_follow_up(self):
        self.assertFalse(interview.reconcile("classic medieval fantasy", "heroic",
                                            "The Lord of the Rings and The Hobbit")["needed"])
        self.assertFalse(interview.reconcile("sci-fantasy (5e-compatible, spelljammer-like)", "",
                                            "Spelljammer")["needed"])

    def test_notes_round_trip_into_style_profile(self):
        with TempRoot() as root:
            interview.record(root, "standard", {"party": "four", "tone": "grimdark",
                                                "setting_type": "classic medieval fantasy"}, interview.bank())
            notes = "The politics from Game of Thrones and the grit from The Expanse, in a medieval world."
            interview.record_touchstones(root, notes)
            md, rb = interview.style_profile(root)
            self.assertIn("classic medieval fantasy", md)
            self.assertIn(notes, md)
            self.assertIn("setting type: classic medieval fantasy", rb.lower())
            self.assertIn("Touchstones:", rb)


class PeekTests(unittest.TestCase):
    def test_back_out_shows_nothing(self):
        with TempRoot() as root:
            (root / "builder").mkdir(parents=True)
            (root / "builder" / "plan.md").write_text((CONTENT / "plan.md").read_text())
            self.assertEqual(peek.answer(root, "no"), peek.BACK_OUT)
            self.assertEqual(peek.answer(root, "hmm, maybe later"), peek.BACK_OUT)
            shown = peek.answer(root, "yes")
            self.assertIn("three chapters", shown)
            for secret in ("warden", "stone", "heart-root", "Rootsalt", "Shrine"):
                self.assertNotIn(secret.lower(), shown.lower())
            self.assertIn("spoilers", peek.DISCLAIMER)


class CardTests(unittest.TestCase):
    def test_budgets(self):
        expect = {("01", 3): (1000, "hard"), ("02", 4): (1880, "hard"), ("03", 5): (5400, "deadly")}
        for (card, lvl), (xp, band) in expect.items():
            sealed = plan_cards.sealed_sections((CONTENT / "sealed" / f"card_{card}.md").read_text())
            fight = json.loads(sealed[f"FIGHT_{card}_A"].splitlines()[0][len("fight: "):])
            b = plan_cards.fight_budget(fight, lvl, 4)
            self.assertEqual((b["adjusted_xp"], b["band"], b["ok"]), (xp, band, True))

    def test_cards_validate(self):
        canon = json.loads((CONTENT / "npc_registry.json").read_text())
        for card in ("01", "02", "03"):
            errs = plan_cards.validate_card((CONTENT / "cards" / f"card_{card}.md").read_text(),
                                            (CONTENT / "sealed" / f"card_{card}.md").read_text(), canon)
            self.assertEqual(errs, [], card)

    def test_card_validation_catches(self):
        canon = json.loads((CONTENT / "npc_registry.json").read_text())
        text = (CONTENT / "cards" / "card_01.md").read_text().replace("Maren Oakhollow (she/her)", "Maren Oakhollow (he/him)")
        text = text.replace("## Rewards", "## Rewardz")
        errs = plan_cards.validate_card(text + "x" * 7000, (CONTENT / "sealed" / "card_01.md").read_text(), canon)
        self.assertTrue(any("bytes" in e for e in errs))
        self.assertTrue(any("Rewards" in e for e in errs))
        self.assertTrue(any("NPC-031" in e for e in errs))


if __name__ == "__main__":
    unittest.main()
