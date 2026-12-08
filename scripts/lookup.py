#!/usr/bin/env python3
"""Returns ONE sealed section for the DM, and records that it was opened. The DM may only open headings
its own card points to (`lookup gm HEADING` lines in dm/dmNN/card.md).

  lookup.py --dm dm02 gm FIGHT_02_A
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import append_jsonl, atomic_write_json, campaign_root, now_iso, paths, read_json  # noqa: E402

POINTER = re.compile(r"lookup gm ([A-Z0-9_]+)")


def allowed(root, dm):
    card = paths(root)["dm"] / dm / "card.md"
    if not card.exists():
        raise SystemExit(f"ERROR: {card} not found")
    return set(POINTER.findall(card.read_text(encoding="utf-8"))), card


def section(text, heading):
    m = re.search(rf"^## {re.escape(heading)}\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1).strip() if m else None


def open_sealed(root, dm, heading):
    ok, card = allowed(root, dm)
    if heading not in ok:
        raise SystemExit(f"ERROR: {heading} is not referenced by {dm}'s card; refusing")
    num = dm[-2:]
    sealed = paths(root)["dm"] / dm / "sealed.md"
    if not sealed.exists():
        raise SystemExit(f"ERROR: no sealed file for {dm}")
    body = section(sealed.read_text(encoding="utf-8"), heading)
    if body is None:
        raise SystemExit(f"ERROR: heading {heading} not found in sealed file")
    append_jsonl(paths(root)["sealed_opened"], {"at": now_iso(root), "dm": dm, "heading": heading})
    notes_p = paths(root)["notes"]
    notes = read_json(notes_p, {}) or {}
    notes.setdefault("sealed_in_play", [])
    if heading not in notes["sealed_in_play"]:
        notes["sealed_in_play"].append(heading)
        atomic_write_json(notes_p, notes)
    return body


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root"); ap.add_argument("--dm", required=True)
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gm"); g.add_argument("heading")
    a = ap.parse_args(argv)
    print(open_sealed(campaign_root(a.root), a.dm, a.heading)); return 0


if __name__ == "__main__":
    sys.exit(main())
