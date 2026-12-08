#!/usr/bin/env python3
"""Check a DM reply BEFORE it is sent (or recorded): the status block and the roll ids it cites. Read-only except `--commit`.

  reply_check.py --root R check --file reply.txt [--kind play|fight|can_i|...] [--commit]
      1. The reply ends with the 3-line status block, and it equals `campaign.py status` exactly (so HP, gold in gp/sp/cp,
         party and mounts are right).
      2. Every roll id it cites (R-0007, or a range "R-0004 to R-0016") was logged THIS turn: after the previous committed
         reply, never an earlier turn's. A reply never re-cites an old id; say "the initiative order" instead.
      --commit  (only when nothing is wrong) records this reply's roll count in shared/reply_ledger.jsonl so the next reply's
         window starts after it. Run it once, as the last step before you send.
Exit 0 = fine, 3 = problems (printed, one per line). The scorer and qa_harness.py use the same functions.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import append_jsonl, campaign_root, now_iso, paths, read_json, read_jsonl  # noqa: E402

COIN = r"\d+ gp( \d+ sp)?( \d+ cp)?"  # exactly what campaign.py coin_label prints
STATUS_RE = [re.compile(r"^Day \d+ · (dawn|morning|midday|afternoon|dusk|night) · [^\n]+$"),
             re.compile(rf"^([A-Z][\w' -]* \d+/\d+( \(dead\))? · )+{COIN}$"),
             re.compile(r"^Party: [^\n]+$")]
ROLL_ID = re.compile(r"\bR-\d{4}\b")
ROLL_RANGE = re.compile(r"\bR-(\d{4})\s*(?:to|through|thru|-|–|—)\s*R-(\d{4})\b", re.I)


def split_status(reply):
    lines = reply.rstrip().splitlines()
    return "\n".join(lines[:-3]), lines[-3:] if len(lines) >= 3 else lines


def status_problems(reply, expected=None):
    """[] when the last three lines are a well-formed status block (and equal `expected` when given)."""
    if not reply.strip():
        return ["empty reply"]
    _, sl = split_status(reply)
    sl = [l.rstrip() for l in sl]
    for i, (rx, l) in enumerate(zip(STATUS_RE, sl), 1):
        if len(sl) == 3 and not rx.match(l):
            return [f"status block line {i} is malformed: {l!r} (paste `campaign.py status` unchanged, last three lines, nothing after them)"]
    if len(sl) != 3:
        return ["no status block (the last three lines must be the output of `campaign.py status`)"]
    if expected is not None and "\n".join(sl).strip() != expected.strip():
        return ["status block differs from campaign.py status:\n    sent:     " + " | ".join(sl) + "\n    expected: " + " | ".join(expected.strip().splitlines())]
    return []


def cited_ids(reply):
    """Every roll id the reply names, with ranges expanded ('R-0004 to R-0016' names all thirteen)."""
    nums = {int(x[2:]) for x in ROLL_ID.findall(reply)}
    for a, b in ROLL_RANGE.findall(reply):
        a, b = int(a), int(b)
        if a <= b and b - a <= 200:
            nums |= set(range(a, b + 1))
    return sorted(nums)


def roll_problems(reply, lo, hi):
    """Roll ids cited must be in (lo, hi]: logged after the previous reply (lo) and by now (hi)."""
    out = []
    for n in cited_ids(reply):
        if n > hi:
            out.append(f"R-{n:04d} is not in the roll log")
        elif n <= lo:
            out.append(f"R-{n:04d} was rolled in an earlier turn; every reply cites fresh roll ids only (roll again, or refer to it in words)")
    return out


def ledger_path(root):
    return paths(root)["shared"] / "reply_ledger.jsonl"


def window(root):
    """(lo, hi): the previous committed reply's roll count, and the roll count now."""
    led = read_jsonl(ledger_path(root))
    return (led[-1]["rolls_upto"] if led else 0), len(read_jsonl(paths(root)["rolllog"]))


def check_reply(root, reply):
    from campaign import status_block  # noqa
    expected = status_block(read_json(paths(root)["state"]))
    lo, hi = window(root)
    return status_problems(reply, expected) + roll_problems(reply, lo, hi), hi


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("--file", required=True); c.add_argument("--kind", default="play")
    c.add_argument("--commit", action="store_true")
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    reply = Path(a.file).read_text(encoding="utf-8")
    problems, hi = check_reply(root, reply)
    if problems:
        print("PROBLEMS (fix the reply, do not send it):")
        for p in problems:
            print(f"  - {p}")
        return 3
    if a.commit:
        append_jsonl(ledger_path(root), {"at": now_iso(root), "rolls_upto": hi, "kind": a.kind, "cited": cited_ids(reply)})
    print(f"reply OK ({len(cited_ids(reply))} fresh roll ids){'; committed' if a.commit else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
