#!/usr/bin/env python3
"""Builder first-run helper.

  bootstrap.py check     python, scripts present, supplies verify
Exit 0 = ok, 1 = a problem (printed). Never creates anything outside the home.
There is no watchdog routine (removed 2026-12-05); this script does not print or install one.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import cb_home  # noqa: E402
from supplies import verify  # noqa: E402

REQUIRED = ["cb_common.py", "dice.py", "campaign.py", "handoff.py", "lifecycle.py", "watchdog.py", "interview.py", "peek.py",
            "plan_cards.py", "qa_run.py", "spawn_dm.py", "lookup.py", "traveltime.py", "name_check.py", "pronouns.py", "supplies.py",
            "combat_mode.py", "hook_check.py", "qa_harness.py", "reply_check.py", "lore_export.py", "lore_import.py", "foreign_import.py",
            "rules_profile.py", "idea.py", "new_campaign.py", "card_check.py", "usage_guard.py", "levelup.py"]


def check(home):
    problems = []
    if sys.version_info < (3, 9):
        problems.append(f"Python {sys.version_info.major}.{sys.version_info.minor} is too old (need 3.9+)")
    for s in REQUIRED:
        if not (home / "scripts" / s).is_file():
            problems.append(f"missing script {s}")
    problems += verify(home) if (home / "supplies" / "manifest.json").is_file() else ["missing supplies/manifest.json"]
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--home")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    a = ap.parse_args(argv)
    home = Path(a.home).resolve() if a.home else cb_home()
    if a.cmd == "check":
        problems = check(home)
        print(json.dumps({"ok": not problems, "home": str(home), "problems": problems}, indent=2))
        return 1 if problems else 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
