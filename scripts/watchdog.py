#!/usr/bin/env python3
"""Manual stuck-handoff check (the scheduled watchdog routine was retired 2026-12-05). Flags any
trusted handoff (.done) with no .ack older than the threshold (default 60 min), and any orphan .tmp
older than the threshold. Prints NOTHING and exits 0 when nothing is stuck, or when
watchdog_enabled is false in settings.json (the default; keep it false).

  watchdog.py [--root R] [--threshold-min 60] [--now EPOCH]     exit 0 quiet, exit 10 = something flagged
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import campaign_root, paths, settings  # noqa: E402

MAX_FILES = 10000  # stop condition for the scan


def scan(root, threshold_min=None, now=None):
    s = settings(root)
    if not s.get("watchdog_enabled", False):
        return []
    thr = (threshold_min if threshold_min is not None else s.get("watchdog_threshold_minutes", 60)) * 60
    now = now if now is not None else time.time()
    d = paths(root)["handoffs"]
    if not d.exists():
        return []
    flags = []
    for i, done in enumerate(sorted(d.glob("handoff_*.done"))):
        if i >= MAX_FILES:
            break
        card = done.stem.split("_", 1)[1]
        ack = d / f"handoff_{card}.ack"
        age = now - done.stat().st_mtime
        if not ack.exists() and age > thr:
            flags.append(f"STUCK: handoff card {card} has had no ACK for {int(age // 60)} min. "
                         f"Builder: run `lifecycle.py receive --card {card}` and then `lifecycle.py resume`.")
    for i, tmp in enumerate(sorted(d.glob("handoff_*.json.tmp"))):
        if i >= MAX_FILES:
            break
        card = tmp.name.split("_", 1)[1].split(".", 1)[0]
        age = now - tmp.stat().st_mtime
        if not (d / f"handoff_{card}.done").exists() and age > thr:
            flags.append(f"STALLED: handoff card {card} was started {int(age // 60)} min ago but never finished "
                         f"(.tmp without .done). The DM for card {card} should rerun `handoff.py write --card {card}`.")
    return flags


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root"); ap.add_argument("--threshold-min", type=float); ap.add_argument("--now", type=float)
    a = ap.parse_args(argv)
    flags = scan(campaign_root(a.root), a.threshold_min, a.now)
    for f in flags:
        print(f)
    return 10 if flags else 0


if __name__ == "__main__":
    sys.exit(main())
