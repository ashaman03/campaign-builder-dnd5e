#!/usr/bin/env python3
"""Optional shape peek (Q5). The disclaimer ALWAYS comes first, and nothing from the plan is shown
unless the player explicitly says yes. Backing out is logged and nothing is shown.

  peek.py disclaimer                      prints the disclaimer and the yes/no question
  peek.py answer --choice yes|no          yes: prints the player-safe peek; no: prints the back-out line
The peek comes only from the '## Peek (player-safe)' block of builder/plan.md (premise, tone, card count).
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import append_jsonl, campaign_root, now_iso, paths  # noqa: E402

DISCLAIMER = ("Before play I can show you a short peek at the shape of this campaign: the premise, the tone, and how many "
              "chapters it has. I've kept it spoiler-free, but any peek may still contain spoilers about what's ahead. "
              "If you'd rather go in completely blind, say no and I'll show nothing. Want the peek? (yes / no)")
BACK_OUT = "No problem. I won't show anything about the plan. Your first DM is next."
YES = {"yes", "y", "sure", "ok", "okay", "show me"}


def peek_block(root):
    plan = paths(root)["builder"] / "plan.md"
    text = plan.read_text(encoding="utf-8")
    m = re.search(r"^## Peek \(player-safe\)\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not m:
        raise SystemExit("ERROR: plan.md has no '## Peek (player-safe)' block")
    return m.group(1).strip()


def answer(root, choice):
    log = paths(root)["builder"] / "peek_log.jsonl"
    c = choice.strip().lower()
    if c in YES:
        append_jsonl(log, {"at": now_iso(root), "choice": "yes", "shown": True})
        return peek_block(root)
    append_jsonl(log, {"at": now_iso(root), "choice": c or "no", "shown": False})
    return BACK_OUT


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("disclaimer")
    an = sub.add_parser("answer"); an.add_argument("--choice", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "disclaimer":
        print(DISCLAIMER); return 0
    print(answer(campaign_root(a.root), a.choice)); return 0


if __name__ == "__main__":
    sys.exit(main())
