#!/usr/bin/env python3
"""Play comes first: before any heavy builder step, check the player's remaining plan usage and downgrade the optional parts.

  usage_guard.py --root R record --left 18          the builder read its usage tool (e.g. CheckSubscriptionUsage): percent of the plan left
  usage_guard.py --root R decide --step STEP [--left 18]
        STEP: full_test | quick_check | lore_export | lore_import | builder_package | write_card | optional_extra
        prints JSON {"step","action","line"}; line (when set) is the one plain sentence to tell the player.

Rules (LOW = under 25% left; unknown or unreadable usage counts as normal):
  full_test       -> low: run the quick check instead (the state-integrity and spoiler checks run either way)
  optional_extra  -> low: skip it (the peek, extra recaps, a world-bible markdown re-render, anything the story does not need)
  quick_check, lore_export, lore_import, builder_package -> always proceed (they are small, and the story needs them)
  write_card      -> ALWAYS proceed at full quality. Low usage never makes a card leaner or the story worse: only testing and
                     optional non-story extras are ever downgraded.
Nothing here ever blocks play. A reading older than 30 minutes is ignored.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_json, campaign_root, now_iso, paths, read_json  # noqa: E402

LOW = 25.0
STALE_SECONDS = 30 * 60
STEPS = {"full_test", "quick_check", "lore_export", "lore_import", "builder_package", "write_card", "optional_extra"}


def reading_file(root):
    return paths(root)["builder"] / "usage_reading.json"


def current_left(root, left=None):
    """Percent left: the --left argument, else a fresh recorded reading, else None (unknown)."""
    if left is not None:
        return float(left)
    try:
        r = read_json(reading_file(root)) if root else None
        if r and time.time() - float(r.get("epoch", 0)) <= STALE_SECONDS:
            return float(r["left"])
    except Exception:  # unreadable, malformed or partial: counts as unknown (normal), never an error that blocks play
        pass
    return None


def decide(root, step, left=None):
    if step not in STEPS:
        raise SystemExit(f"ERROR: unknown step {step!r}; one of {sorted(STEPS)}")
    pct = current_left(root, left)
    low = pct is not None and pct < LOW
    action, line = "proceed", ""
    if step == "full_test" and low:
        action = "downgrade_to_quick_check"
        line = f"Your usage is low ({pct:g}% left), so I'm running the quick check instead of the full test, to save usage for playing."
    elif step == "optional_extra" and low:
        action = "skip"
        line = f"Your usage is low ({pct:g}% left), so I'm skipping an optional extra to save usage for playing."
    return {"step": step, "usage_left_percent": pct, "low": low, "action": action, "line": line}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record"); r.add_argument("--left", type=float, required=True)
    d = sub.add_parser("decide"); d.add_argument("--step", required=True); d.add_argument("--left", type=float)
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    if a.cmd == "record":
        if not 0 <= a.left <= 100:
            raise SystemExit("ERROR: --left is a percent from 0 to 100")
        paths(root)["builder"].mkdir(parents=True, exist_ok=True)
        atomic_write_json(reading_file(root), {"left": a.left, "epoch": time.time(), "at": now_iso(root)})
        print(f"recorded {a.left:g}% left"); return 0
    print(json.dumps(decide(root, a.step, a.left), indent=2)); return 0


if __name__ == "__main__":
    sys.exit(main())
