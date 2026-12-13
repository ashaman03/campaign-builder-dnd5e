import json
import unittest
from helpers import TempRoot, init_party, run
from campaign import check_state, status_block, time_label


class CampaignTests(unittest.TestCase):
    def test_status_block_format(self):
        with TempRoot() as root:
            init_party(root)
            out = run("campaign.py", "status", root=root).stdout.strip().splitlines()
            self.assertEqual(out[0], "Day 1 · afternoon · Marlow Crossing")
            self.assertEqual(out[1], "Bram 28/28 · Nessa 21/21 · Cassian 24/24 · Ivo 17/17 · 120 gp")
            self.assertEqual(out[2], "Party: Bram, Nessa, Cassian, Ivo (+ Biscuit the mule)")

    def test_single_use_item_expends(self):
        with TempRoot() as root:
            init_party(root)
            run("campaign.py", "use-item", "bram", "Potion of Healing", root=root)
            st = json.loads((root / "shared" / "state.json").read_text())
            pot = st["party"][0]["single_use_items"][0]
            self.assertEqual((pot["charges"], pot["expended"]), (0, True))
            self.assertEqual(run("campaign.py", "use-item", "bram", "Potion of Healing", root=root, check=False).returncode, 1)

    def test_hp_clamps_and_slots(self):
        with TempRoot() as root:
            init_party(root)
            run("campaign.py", "hp", "ivo", "-17", root=root)  # to 0 HP exactly: no leftover damage, so not massive damage
            self.assertIn("Ivo 0/17", run("campaign.py", "status", root=root).stdout)
            for _ in range(2):
                run("campaign.py", "slot", "ivo", "2", root=root)
            self.assertEqual(run("campaign.py", "slot", "ivo", "2", root=root, check=False).returncode, 1)
            run("campaign.py", "rest", "long", root=root)
            self.assertIn("Ivo 17/17", run("campaign.py", "status", root=root).stdout)

    def test_clock_never_backward_and_travel(self):
        with TempRoot() as root:
            init_party(root)
            self.assertNotEqual(run("campaign.py", "clock", "-1", root=root, check=False).returncode, 0)
            run("campaign.py", "travel-start", "Thistle Hollow", "--hours", "5", "--mode", "foot", root=root)
            run("campaign.py", "travel-progress", "2", root=root)
            self.assertIn("on the road Marlow Crossing -> Thistle Hollow (3 h to go on foot)", run("campaign.py", "status", root=root).stdout)
            run("campaign.py", "travel-progress", "3", root=root)
            self.assertIn("· Thistle Hollow", run("campaign.py", "status", root=root).stdout)

    def test_check_state_catches_outside_edit_and_bad_spell(self):
        with TempRoot() as root:
            init_party(root)
            p = root / "shared" / "state.json"
            st = json.loads(p.read_text())
            st["party"][3]["prepared_spells"].append("Wish")
            p.write_text(json.dumps(st))
            out = run("campaign.py", "check-state", root=root, check=False).stdout
            self.assertIn("Wish", out)
            self.assertIn("outside campaign.py", out)

    def test_invariants(self):
        bad = {"party": [{"name": "X", "pronouns": "he/him", "hp": {"cur": 5, "max": 4},
                          "single_use_items": [{"name": "P", "charges": 0, "max": 1, "expended": False}]}],
               "location": {"day": 1}}
        probs = check_state(bad)
        self.assertTrue(any("HP" in p for p in probs))
        self.assertTrue(any("expended" in p for p in probs))
        self.assertEqual(time_label(18), "dusk")

    def test_npc_add_name_check(self):
        with TempRoot() as root:
            init_party(root)
            run("campaign.py", "npc-add", "NPC-090", "Harlan Voss", "--pronouns", "he/him", "--role", "miller", root=root)
            r = run("campaign.py", "npc-add", "NPC-091", "Hessa Brook", "--pronouns", "she/her", "--role", "x", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)  # confusable with Nessa
            r = run("campaign.py", "npc-meet", "NPC-999", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
