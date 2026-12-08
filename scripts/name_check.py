#!/usr/bin/env python3
"""Rejects duplicate or confusable uncommon names.
  name_check.py check "Maran Vell" --root R      (checks against party + shared NPC registry + builder canon)
  name_check.py registry FILE                     (checks every name in a registry against the others)
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import campaign_root, paths, read_json  # noqa: E402

COMMON = {"the", "of", "old", "young", "brother", "sister", "mother", "father", "captain", "sir", "lady", "lord",
          "anna", "john", "tom", "will", "mary", "jon", "ben", "sam", "kate", "rose", "jack", "ann", "the elder"}


def _lev(a, b):
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def tokens(name):
    return [t for t in "".join(ch if ch.isalpha() else " " for ch in name.lower()).split() if t not in COMMON and len(t) >= 3]


def check_name(name, others):
    problems = []
    mine = tokens(name)
    for other in others:
        if other.strip().lower() == name.strip().lower():
            problems.append(f"'{name}' is already used")
            continue
        for t in mine:
            for u in tokens(other):
                if t == u:
                    problems.append(f"'{t}' in '{name}' duplicates '{other}'")
                elif len(t) >= 5 and len(u) >= 5 and _lev(t, u) <= 1:
                    problems.append(f"'{t}' in '{name}' is confusable with '{u}' in '{other}'")
                elif len(t) >= 4 and len(u) >= 4 and t[:3] == u[:3] and t[-2:] == u[-2:] and abs(len(t) - len(u)) <= 1:
                    problems.append(f"'{t}' in '{name}' looks like '{u}' in '{other}'")
    return sorted(set(problems))


def all_names(root):
    p = paths(root)
    names = []
    st = read_json(p["state"], {}) or {}
    names += [c["name"] for c in st.get("party", [])]
    names += [n["name"] for n in (read_json(p["npc_shared"], {"npcs": []}) or {"npcs": []})["npcs"]]
    canon = read_json(p["canon"] / "npc_registry.json", {"npcs": []}) or {"npcs": []}
    names += [n["name"] for n in canon["npcs"]]
    return sorted(set(names))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("name")
    r = sub.add_parser("registry"); r.add_argument("file")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        probs = check_name(a.name, all_names(campaign_root(a.root)))
    else:
        reg = json.loads(Path(a.file).read_text(encoding="utf-8"))
        names = [n["name"] for n in reg.get("npcs", [])] + [n["name"] for n in reg.get("party", [])]
        probs = []
        for i, n in enumerate(names):
            probs += check_name(n, names[:i])
    if probs:
        print("REJECT:\n  " + "\n  ".join(probs)); return 1
    print("names OK"); return 0


if __name__ == "__main__":
    sys.exit(main())
