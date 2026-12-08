import json
import os
import time
import unittest
from helpers import TempRoot, init_party, run
import handoff


def to_await(root):
    run("lifecycle.py", "init", "--campaign-id", "t-01", "--cards", "3", root=root)
    for s in ("PLANNED", "QA", "QA_PASSED"):
        run("lifecycle.py", "step", s, "--card", "01", root=root)
    # SPAWNING / DM_ACTIVE are refused by the CLI; spawn_dm.py confirm-created writes them. Tests that only need the journal
    # position record them through the same function it uses.
    import lifecycle
    lifecycle.add_step(root, "SPAWNING", "01")
    lifecycle.add_step(root, "DM_ACTIVE", "01", bot="dm01", confirmed=True)
    run("lifecycle.py", "step", "AWAIT_HANDOFF", "--card", "01", root=root)


class HandoffTests(unittest.TestCase):
    def test_write_validate_ack(self):
        with TempRoot() as root:
            init_party(root); to_await(root)
            out = run("handoff.py", "write", "--card", "01", root=root).stdout
            self.assertTrue(out.startswith("HANDOFF_READY campaign=t-01 card=01 file="))
            self.assertIn("ACK campaign=t-01 card=01", run("lifecycle.py", "receive", "--card", "01", root=root).stdout)
            self.assertTrue((root / "handoffs" / "handoff_01.ack").exists())
            self.assertIn("already", run("lifecycle.py", "receive", "--card", "01", root=root).stdout)

    def test_tampered_rejected_then_rewrite(self):
        with TempRoot() as root:
            init_party(root); to_await(root)
            run("handoff.py", "write", "--card", "01", root=root)
            p = root / "handoffs" / "handoff_01.json"
            h = json.loads(p.read_text()); h["party"][0]["gold"] = 999; p.write_text(json.dumps(h))
            r = run("lifecycle.py", "receive", "--card", "01", root=root, check=False)
            self.assertEqual(r.returncode, 1)
            self.assertFalse((root / "handoffs" / "handoff_01.ack").exists())
            self.assertTrue((root / "archive" / "handoff_01.rejected_1.json").exists())
            run("handoff.py", "write", "--card", "01", root=root)
            self.assertIn("ACK", run("lifecycle.py", "receive", "--card", "01", root=root).stdout)

    def test_offline_validator_rules(self):
        with TempRoot() as root:
            init_party(root)
            h = handoff.build(root, "01")
            self.assertEqual(handoff.validate(h, offline=True), [])
            bad = json.loads(json.dumps(h)); del bad["location"]
            self.assertIn("missing field: location", handoff.validate(bad, offline=True))
            bad = json.loads(json.dumps(h)); bad["party"][0]["single_use_items"][0]["charges"] = 0
            self.assertTrue(any("expended" in e for e in handoff.validate(bad, offline=True)))
            bad = json.loads(json.dumps(h)); bad["status"] = "mid_card"
            self.assertIn("mid_card handoff needs a resume_point", handoff.validate(bad, offline=True))
            bad = json.loads(json.dumps(h)); bad["party"][2]["prepared_spells"].append("Fireball")
            self.assertTrue(any("Fireball" in e for e in handoff.validate(bad, offline=True)))

    def test_tamper_outside_party_rejected(self):
        with TempRoot() as root:
            init_party(root); to_await(root)
            run("handoff.py", "write", "--card", "01", root=root)
            p = root / "handoffs" / "handoff_01.json"
            for mut in (lambda h: h["party_shared"].update(gold=5000), lambda h: h["location"].update(place="Elsewhere")):
                h = json.loads(p.read_text()); mut(h)
                self.assertTrue(any("integrity" in e for e in handoff.validate(h, root)))

    def test_tmp_without_done_not_trusted(self):
        with TempRoot() as root:
            init_party(root); to_await(root)
            (root / "handoffs").mkdir(exist_ok=True)
            (root / "handoffs" / "handoff_01.json.tmp").write_text("{}")
            r = run("lifecycle.py", "receive", "--card", "01", root=root, check=False)
            self.assertEqual(r.returncode, 3)

    def test_illegal_and_idempotent_steps(self):
        with TempRoot() as root:
            run("lifecycle.py", "init", "--campaign-id", "t", "--cards", "3", root=root)
            self.assertNotEqual(run("lifecycle.py", "step", "SPAWNING", "--card", "01", root=root, check=False).returncode, 0)
            run("lifecycle.py", "step", "PLANNED", "--card", "01", root=root)
            self.assertIn("already recorded", run("lifecycle.py", "step", "PLANNED", "--card", "01", root=root).stdout)


class WatchdogTests(unittest.TestCase):
    def setUp(self):
        import watchdog
        self.w = watchdog

    def test_quiet_stuck_young_disabled(self):
        with TempRoot() as root:
            init_party(root); to_await(root)
            run("handoff.py", "write", "--card", "01", root=root)
            done = root / "handoffs" / "handoff_01.done"
            old = time.time() - 2 * 3600
            os.utime(done, (old, old))
            # default is off (routine retired 2026-12-05): quiet even when a handoff is old
            self.assertEqual(run("watchdog.py", root=root).stdout, "")
            (root / "settings.json").write_text(json.dumps({"watchdog_enabled": True}))
            self.assertEqual(self.w.scan(root, now=done.stat().st_mtime + 600), [])  # young: quiet
            r = run("watchdog.py", root=root, check=False)
            self.assertEqual(r.returncode, 10); self.assertIn("STUCK: handoff card 01", r.stdout)
            (root / "settings.json").write_text(json.dumps({"watchdog_enabled": False}))
            r = run("watchdog.py", root=root, check=False)
            self.assertEqual((r.returncode, r.stdout), (0, ""))
            (root / "settings.json").write_text(json.dumps({"watchdog_enabled": True}))
            run("lifecycle.py", "receive", "--card", "01", root=root)
            r = run("watchdog.py", root=root, check=False)
            self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_stalled_tmp(self):
        with TempRoot() as root:
            (root / "handoffs").mkdir(parents=True)
            (root / "settings.json").write_text(json.dumps({"watchdog_enabled": True}))
            t = root / "handoffs" / "handoff_02.json.tmp"; t.write_text("{}")
            old = time.time() - 3 * 3600; os.utime(t, (old, old))
            self.assertTrue(self.w.scan(root)[0].startswith("STALLED: handoff card 02"))


if __name__ == "__main__":
    unittest.main()
