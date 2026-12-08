#!/usr/bin/env python3
"""Draft checker: compares every he/she/his/her/him in narration against the party and NPC registries.
Flags mismatches and characters with no pronoun on file (use the name, never a guess).

  pronouns.py check --file draft.txt      or      echo "text" | pronouns.py check
Exit 0 clean, 1 problems. Heuristic: a pronoun outside quotation marks must fit at least one character named in the
same sentence or either of the two sentences before it (so "Orla smiles at Bram; she ..." is fine). Pronouns inside
quoted speech are not checked (they can refer to anyone). Ambiguous text should name the person instead.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import campaign_root, paths, read_json  # noqa: E402

PRON = {"he": "he/him", "him": "he/him", "his": "he/him", "himself": "he/him",
        "she": "she/her", "her": "she/her", "hers": "she/her", "herself": "she/her"}
SENT = re.compile(r"(?<=[.!?])\s+|\n+")
WORD = re.compile(r"[A-Za-z']+")
QUOTED = re.compile(r'"[^"]*"|\u201c[^\u201d]*\u201d')


def registry(root):
    p = paths(root)
    people = {}
    st = read_json(p["state"], {}) or {}
    for c in st.get("party", []):
        people[c["name"]] = c.get("pronouns")
    for n in (read_json(p["npc_shared"], {"npcs": []}) or {"npcs": []})["npcs"]:
        people[n["name"]] = n.get("pronouns")
    return people


def name_keys(people):
    """Map each full name and each distinctive name token to the full name."""
    keys = {}
    for full in people:
        keys[full.lower()] = full
        for tok in full.split():
            if len(tok) >= 3 and tok[0].isupper():
                keys.setdefault(tok.lower(), full)
    return keys


def check(text, people):
    keys = name_keys(people)
    problems, recent = [], []  # recent: named characters of the previous two sentences
    for sent in [s for s in SENT.split(text) if s.strip()]:
        words = WORD.findall(sent)
        named = []
        for w in words:
            k = w.lower()
            if k.endswith("'s"):
                k = k[:-2]
            if w[0].isupper() and k in keys and keys[k] not in named:
                named.append(keys[k])
        for full in named:
            if not people.get(full):
                problems.append(f"no pronoun on file for {full}: use the name, never a guess")
        cands = list(dict.fromkeys(named + [c for grp in reversed(recent) for c in grp]))
        # pronouns inside quoted speech are not checked
        words = WORD.findall(QUOTED.sub(" ", sent))
        for w in words:
            p = PRON.get(w.lower())
            if not p or not cands:
                continue
            if not any(people.get(c) == p for c in cands):
                who = ", ".join(f"{c} ({people.get(c) or 'none on file'})" for c in cands)
                problems.append(f"'{w}' does not fit {who}: \"{sent.strip()[:120]}\"")
        if named:
            recent = (recent + [named])[-2:]
    return sorted(set(problems))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("--file")
    a = ap.parse_args(argv)
    text = Path(a.file).read_text(encoding="utf-8") if a.file else sys.stdin.read()
    probs = check(text, registry(campaign_root(a.root)))
    if probs:
        print("PRONOUN PROBLEMS:\n  " + "\n  ".join(probs)); return 1
    print("pronouns OK"); return 0


if __name__ == "__main__":
    sys.exit(main())
