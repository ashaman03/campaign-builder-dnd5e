import json
import shutil
import tempfile
import unittest
from pathlib import Path
from helpers import BASE, TempRoot, init_party, run
import supplies
import bootstrap


def copy_home():
    d = Path(tempfile.mkdtemp(prefix="cb-home-"))
    for sub in ("supplies", "routines", "scripts"):
        shutil.copytree(BASE / sub, d / sub, ignore=shutil.ignore_patterns("__pycache__"))
    return d


class ManifestTests(unittest.TestCase):
    def test_real_manifest_verifies_and_is_labeled(self):
        m = supplies.load_manifest(BASE)
        self.assertEqual(supplies.verify(BASE), [])
        aud = {}
        for it in m["items"]:
            aud.setdefault(it["audience"], []).append(it)
            self.assertTrue(Path(BASE / it["path"]).is_file())
            self.assertTrue(it["purpose"] and "\n" not in it["purpose"])
        self.assertEqual({k: len(v) for k, v in aud.items()}, {"builder": 12, "dm-all": 14, "dm-ondemand": 6})
        self.assertTrue(all(i["id"].startswith("CB-BUILDER-") for i in aud["builder"]))
        self.assertTrue(all(i["id"].startswith("CB-DM-") for i in aud["dm-all"]))
        core = BASE / "supplies/dm-all/CB-DM-CORE.md"
        self.assertLess(core.stat().st_size, 3300)  # always-on core stays tiny
        self.assertLess(sum((BASE / i["path"]).stat().st_size for i in aud["dm-all"]), 16000)

    def test_no_skill_wording_left_in_supplies(self):
        for f in (BASE / "supplies").rglob("*.md"):
            t = f.read_text()
            self.assertNotIn("SKILL.md", t, f.name)
            self.assertNotIn("shared/rules", t, f.name)
            self.assertNotIn("rules_pack", t, f.name)

    def test_verify_catches_problems(self):
        d = copy_home()
        try:
            (d / "supplies/dm-all/CB-DM-CORE.md").write_text("# CB-DM-CORE\n\nedited\n")
            (d / "supplies/dm-all/CB-DM-STRAY.md").write_text("# CB-DM-STRAY\n")
            m = supplies.load_manifest(d)
            m["items"][0]["audience"] = "dm-card-3"
            (d / "supplies/manifest.json").write_text(json.dumps(m))
            errs = "\n".join(supplies.verify(d))
            self.assertIn("sha256 differs", errs)
            self.assertIn("unlisted supply file supplies/dm-all/CB-DM-STRAY.md", errs)
            self.assertIn("bad audience", errs)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_refresh_after_edit(self):
        d = copy_home()
        try:
            f = d / "supplies/dm-all/CB-DM-CORE.md"
            f.write_text(f.read_text() + "- one more rule\n")
            self.assertTrue(supplies.verify(d))
            self.assertEqual(supplies.refresh(d, "0.1.1"), [])
            m = supplies.load_manifest(d)
            self.assertEqual(m["supplies_version"], "0.1.1")
            core = [i for i in m["items"] if i["id"] == "CB-DM-CORE"][0]
            other = [i for i in m["items"] if i["id"] == "CB-DM-PRONOUN-CHECK"][0]  # untouched item keeps its version
            self.assertEqual((core["version"], other["version"]), ("0.1.1", "0.1.0"))
        finally:
            shutil.rmtree(d, ignore_errors=True)


class PinKitTests(unittest.TestCase):
    def setUp(self):
        self.home = copy_home()

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def sup(self, root, *args, check=True):
        return run("supplies.py", "--home", self.home, *args, root=root, check=check)

    def test_pin_kit_roundtrip_and_isolation(self):
        with TempRoot() as root:
            init_party(root)
            run("lifecycle.py", "init", "--campaign-id", "t", "--cards", "3", root=root)
            self.assertNotEqual(self.sup(root, "kit", "--card", "01", "--dest", root / "k", check=False).returncode, 0)  # not pinned
            self.sup(root, "pin")
            self.assertEqual(self.sup(root, "pin", check=False).returncode, 1)  # never re-pinned
            self.sup(root, "kit", "--card", "01", "--dest", root / "dm" / "dm01" / "kit")
            kit = root / "dm" / "dm01" / "kit"
            names = sorted(p.name for p in kit.iterdir())
            self.assertEqual(len([n for n in names if n.startswith("CB-DM-")]), 20)  # 17 dm-all + 3 on-demand (0.2.5)
            self.assertFalse(any(n.startswith("CB-BUILDER") for n in names))
            self.assertIn("KIT.md", names)
            index = (kit / "KIT.md").read_text().splitlines()
            self.assertIn("CB-DM-CORE.md", index[4])  # CORE listed first
            self.assertIn("OK 20", run("supplies.py", "kit-verify", "--dest", kit).stdout.replace("KIT ", ""))
            # editing the home after pinning does not change what a later DM gets
            f = self.home / "supplies/dm-all/CB-DM-CORE.md"
            f.write_text(f.read_text() + "- changed later\n")
            self.sup(root, "refresh", "--version", "0.1.1")
            self.sup(root, "kit", "--card", "02", "--dest", root / "dm" / "dm02" / "kit")
            self.assertNotIn("changed later", (root / "dm/dm02/kit/CB-DM-CORE.md").read_text())
            # a damaged kit is detected
            (kit / "CB-DM-COMBAT.md").write_text("tampered")
            r = run("supplies.py", "kit-verify", "--dest", kit, check=False)
            self.assertEqual(r.returncode, 1)
            self.assertIn("CB-DM-COMBAT: altered", r.stdout)
            (kit / "CB-DM-FAIRNESS.md").unlink()
            self.assertIn("CB-DM-FAIRNESS: missing", run("supplies.py", "kit-verify", "--dest", kit, check=False).stdout)

    def test_card_specific_item_goes_only_to_that_dm(self):
        d = self.home
        (d / "supplies/dm-card-02").mkdir()
        (d / "supplies/dm-card-02/CB-DM-CARD02-RIDDLES.md").write_text("# CB-DM-CARD02-RIDDLES\n\nthree riddles\n")
        m = supplies.load_manifest(d)
        m["items"].append({"id": "CB-DM-CARD02-RIDDLES", "version": "0.1.0", "audience": "dm-card-02",
                           "path": "supplies/dm-card-02/CB-DM-CARD02-RIDDLES.md", "purpose": "Riddles for card 2 only.", "sha256": "x"})
        (d / "supplies/manifest.json").write_text(json.dumps(m))
        self.assertEqual(supplies.refresh(d, "0.1.0"), [])
        with TempRoot() as root:
            init_party(root)
            run("lifecycle.py", "init", "--campaign-id", "t", "--cards", "3", root=root)
            self.sup(root, "pin")
            for card, expect in (("01", 20), ("02", 21), ("03", 20)):
                self.sup(root, "kit", "--card", card, "--dest", root / f"k{card}")
                n = len(list((root / f"k{card}").glob("CB-DM-*.md")))
                self.assertEqual(n, expect, card)
            self.assertTrue((root / "k02" / "CB-DM-CARD02-RIDDLES.md").exists())
            self.assertFalse((root / "k03" / "CB-DM-CARD02-RIDDLES.md").exists())

    def _ready(self, root):
        from helpers import CONTENT
        run("plan_cards.py", "install", "--source", CONTENT, root=root)
        init_party(root)
        run("lifecycle.py", "init", "--campaign-id", "t-01", "--cards", "3", root=root)
        for s in ("PLANNED", "QA", "QA_PASSED"):
            run("lifecycle.py", "step", s, "--card", "01", root=root)

    def test_prepare_then_confirm_never_claims_a_bot_early(self):
        with TempRoot() as root:
            self._ready(root)
            lc = lambda: json.loads((root / "builder" / "lifecycle.json").read_text())  # noqa: E731
            r = run("spawn_dm.py", "prepare", "--card", "01", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("not pinned", r.stderr)
            run("supplies.py", "pin", root=root)
            out = run("spawn_dm.py", "prepare", "--card", "01", root=root).stdout
            self.assertIn("no bot yet", out)
            self.assertIn("BOT REQUEST", out)
            # prepare wrote the folder and kit but NO journal entry and no active DM
            d = root / "dm" / "dm01"
            self.assertTrue((d / "kit" / "KIT.md").exists())
            self.assertEqual(lc()["journal"][-1]["step"], "QA_PASSED")
            self.assertIsNone(lc()["active_dm"])
            startup = (d / "startup.md").read_text()
            self.assertIn(str(d / "kit"), startup)
            self.assertNotIn("{{", startup)
            self.assertNotIn("skill", startup.lower().replace("no skills are needed or attached", ""))
            # the CLI refuses to journal SPAWNING / DM_ACTIVE by hand
            for s in ("SPAWNING", "DM_ACTIVE"):
                r = run("lifecycle.py", "step", s, "--card", "01", root=root, check=False)
                self.assertNotEqual(r.returncode, 0)
                self.assertIn("confirm-created", r.stderr)
            # confirm needs a bot id, then records SPAWNING + a confirmed DM_ACTIVE
            self.assertNotEqual(run("spawn_dm.py", "confirm-created", "--card", "01", root=root, check=False).returncode, 0)
            out = run("spawn_dm.py", "confirm-created", "--card", "01", "--bot-id", "bot-abc", root=root).stdout
            self.assertIn(f"supplies={supplies.load_manifest(BASE)['supplies_version']}", out)
            steps = [j["step"] for j in lc()["journal"]]
            self.assertEqual(steps[-2:], ["SPAWNING", "DM_ACTIVE"])
            self.assertEqual(lc()["active_dm"]["bot"], "bot-abc")
            self.assertTrue(lc()["active_dm"]["confirmed"])
            # idempotent; a different bot id is refused
            self.assertIn("already confirmed", run("spawn_dm.py", "confirm-created", "--card", "01", "--bot-id", "bot-abc", root=root).stdout)
            self.assertNotEqual(run("spawn_dm.py", "confirm-created", "--card", "01", "--bot-id", "other", root=root, check=False).returncode, 0)
            self.assertIn("already active", run("spawn_dm.py", "prepare", "--card", "01", root=root).stdout)

    def test_confirm_without_prepare_is_refused_and_prepare_recovers_a_damaged_kit(self):
        with TempRoot() as root:
            self._ready(root)
            run("supplies.py", "pin", root=root)
            r = run("spawn_dm.py", "confirm-created", "--card", "01", "--bot-id", "x", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("not prepared", r.stderr)
            run("spawn_dm.py", "prepare", "--card", "01", root=root)
            d = root / "dm" / "dm01"
            (d / "startup.md").write_text((d / "startup.md").read_text() + "\nkeep me\n")
            shutil.rmtree(d / "kit")
            run("spawn_dm.py", "prepare", "--card", "01", root=root)  # interrupted earlier: restores kit, keeps startup.md
            self.assertTrue((d / "kit" / "KIT.md").exists())
            self.assertIn("keep me", (d / "startup.md").read_text())
            self.assertEqual(run("supplies.py", "kit-verify", "--dest", d / "kit").returncode, 0)

    def test_qa_prepare_gives_sandbox_dm_the_full_startup_and_kit(self):
        with TempRoot() as root:
            self._ready(root)
            r = run("qa_run.py", "prepare", "--card", "01", root=root, check=False)
            self.assertNotEqual(r.returncode, 0)  # supplies not pinned yet: refuse rather than test a DM with no instructions
            run("supplies.py", "pin", root=root)
            before = (root / "shared" / "state.json").read_bytes()
            run("qa_run.py", "prepare", "--card", "01", root=root)
            sb = root / "builder" / "qa" / "sandbox_01"
            d = sb / "dm" / "dm01"
            for f in ("card.md", "sealed.md", "startup.md", "kit/KIT.md", "kit/kit_manifest.json"):
                self.assertTrue((d / f).exists(), f)
            self.assertEqual(run("supplies.py", "kit-verify", "--dest", d / "kit").returncode, 0)
            self.assertIn(str(sb), (d / "startup.md").read_text())  # points at the sandbox, not the real campaign
            self.assertNotIn("{{", (d / "startup.md").read_text())
            self.assertEqual((root / "shared" / "state.json").read_bytes(), before)
            self.assertFalse((root / "dm" / "dm01").exists())  # nothing leaked into the real dm/ folder


class SupplyContentTests(unittest.TestCase):
    def read(self, rel):
        return (BASE / "supplies" / rel).read_text()

    def test_combat_handback_overrides_one_pass_persona(self):
        c = self.read("dm-all/CB-DM-COMBAT.md")
        self.assertIn("never overrides the player's agency", c)
        self.assertIn("0 HP", c)
        self.assertIn("still gets those hand-backs", c)

    def test_procedures_name_the_new_commands(self):
        self.assertIn("confirm-created", self.read("builder/CB-BUILDER-SPAWN-DM.md"))
        self.assertIn("lifecycle.py --root R rollback --to QA", self.read("builder/CB-BUILDER-LIFECYCLE-RECOVERY.md"))
        self.assertIn("pinned `kit/`", self.read("builder/CB-BUILDER-QA-GATE.md"))
        self.assertIn("party_build.py", self.read("builder/CB-BUILDER-LEVEL-SHEETS.md"))
        self.assertIn("rescale.py", self.read("builder/CB-BUILDER-LEVEL-SHEETS.md"))
        self.assertIn("start_level", self.read("builder/CB-BUILDER-INTERVIEW.md"))
        self.assertIn("default 1", self.read("builder/CB-BUILDER-INTERVIEW.md"))
        self.assertNotIn("most first adventures use 3", self.read("builder/CB-BUILDER-INTERVIEW.md"))
        self.assertIn("starting levels 1 to 5 only", self.read("builder/CB-BUILDER-LEVEL-SHEETS.md"))
        self.assertIn("--spend", self.read("dm-all/CB-DM-INVENTORY-AND-RESOURCES.md"))
        ins = (BASE / "builder" / "INSTRUCTIONS.md").read_text()
        self.assertIn("lifecycle.py rollback", ins)
        self.assertIn("CB-BUILDER-LEVEL-SHEETS", ins)
        self.assertLess(len(ins), 8000)


class BootstrapTests(unittest.TestCase):
    def test_check_and_no_routine(self):
        problems = bootstrap.check(BASE)
        self.assertEqual(problems, [])
        r = run("bootstrap.py", "--home", BASE, "check")
        data = json.loads(r.stdout)
        self.assertTrue(data["ok"])
        self.assertNotIn("routine", data)
        self.assertFalse((BASE / "routines" / "stuck-handoff-watchdog.md").exists())
        self.assertTrue((BASE / "archive" / "stuck-handoff-watchdog.md").exists())

    def test_check_flags_missing_script_and_bad_supply(self):
        d = copy_home()
        try:
            (d / "scripts" / "watchdog.py").unlink()
            (d / "supplies/builder/CB-BUILDER-QA-GATE.md").write_text("edited")
            problems = bootstrap.check(d)
            self.assertIn("missing script watchdog.py", problems)
            self.assertTrue(any("CB-BUILDER-QA-GATE" in p for p in problems))
            r = run("bootstrap.py", "--home", d, "check", check=False)
            self.assertEqual(r.returncode, 1)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_no_routine_status_command(self):
        r = run("bootstrap.py", "--home", BASE, "routine-status", check=False)
        self.assertNotEqual(r.returncode, 0)

    def test_instructions_fit_a_field_and_point_at_supplies(self):
        t = (BASE / "builder" / "INSTRUCTIONS.md").read_text()
        self.assertLess(len(t), 4000)
        self.assertNotIn("skill `", t)
        m = supplies.load_manifest(BASE)
        for it in m["items"]:
            if it["audience"] == "builder":
                self.assertIn(it["id"], t, it["id"])
        self.assertIn("WATCHDOG: none", t)
        self.assertIn("Never create one", t)
        self.assertIn("watchdog_enabled false", t)
        self.assertNotIn("stuck-handoff-watchdog.md", t)
        self.assertNotIn("hourly", t)


if __name__ == "__main__":
    unittest.main()
