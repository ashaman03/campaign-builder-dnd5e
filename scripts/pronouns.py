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
# 0.2.8 M6: single-quoted speech too ('...' and curly), never an apostrophe inside a word (don't, Bram's); spans may cross sentences
QUOTED_ANY = re.compile(r'"[^"]*"|\u201c[^\u201d]*\u201d|(?<![A-Za-z])\'(?:[^\'\n]|\'(?=[A-Za-z]))*\'(?![A-Za-z])|'
                        r'(?<![A-Za-z])\u2018(?:[^\u2019\n]|\u2019(?=[A-Za-z]))*\u2019(?![A-Za-z])')
COMMON_CAPS = {"the", "a", "an", "and", "but", "then", "when", "as", "at", "in", "on", "it", "they", "we", "you", "i", "he", "she", "his",
               "her", "day", "night", "dawn", "dusk", "party", "stage", "round", "north", "south", "east", "west"}


def mask_quotes(text):
    """Pronouns inside any quoted speech become a neutral token (speech can be about anyone); names stay, so they still count as named."""
    def _m(m):
        return re.sub(r"\b(he|him|his|himself|she|her|hers|herself)\b", "they", m.group(0), flags=re.I)
    return QUOTED_ANY.sub(_m, text)


def registry(root):
    p = paths(root)
    people = {}
    st = read_json(p["state"], {}) or {}
    for c in st.get("party", []):
        people[c["name"]] = c.get("pronouns")
    for f in st.get("fallen", []):  # 0.2.12 (M6): a retired or dead PC keeps their pronouns for the epilogue and later talk
        people.setdefault(f["name"], (f.get("sheet") or {}).get("pronouns") or f.get("pronouns"))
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


def _creature_nouns():
    try:
        import srd_data as D
        names = {n.split()[-1].lower() for n in D.MONSTERS}
    except ImportError:
        names = set()
    return names | {"guard", "guards", "bandit", "thug", "scout", "soldier", "captain", "figure", "stranger", "creature", "beast", "woman",
                    "man", "girl", "boy", "child", "rider", "priest", "priestess", "merchant", "farmer", "sentry", "brute", "archer", "chief",
                    "leader", "warrior", "orc", "goblin", "kobold", "hobgoblin", "bugbear", "wolf", "spider", "rat", "zombie", "ghoul", "elf",
                    "dwarf", "halfling", "gnome", "foe", "enemy", "attacker", "survivor", "prisoner", "villager"}


UNNAMED = re.compile(r"\b(?:a|an|the|another|one|that|this)\s+(?:[a-z-]+\s+){0,2}(?:" + "|".join(sorted(map(re.escape, _creature_nouns()), key=len, reverse=True))
                     + r")s?\b", re.I)


def check(text, people):
    return check_full(text, people)[0]


def gone_names(root):
    """0.2.12 (M6): dead PCs on the sheet and everyone under 'fallen'."""
    st = read_json(paths(root)["state"], {}) or {}
    out = [c["name"] for c in st.get("party", []) if "dead" in [str(x).strip().lower() for x in c.get("conditions", [])]]
    return out + [f["name"] for f in st.get("fallen", [])]


def check_full(text, people, gone=None):
    """(problems, warnings). 0.2.8 M6: a mismatch next to an unregistered capitalised name (a creature or NPC with no registry
    entry) is a warning, not a problem: register the NPC so it can be checked."""
    text = mask_quotes(text)
    warns = []
    keys = name_keys(people)
    problems, recent = [], []  # recent: named characters of the previous two sentences
    longer = []  # 0.2.7 (playtest m2): named characters of the last six sentences of the same paragraph
    prev_raw = ""
    for sent in [s for s in re.split(r"(?<=[.!?])\s+|\n+", text.replace("\n\n", "\n\u00b6\n")) if s.strip()]:
        if sent.strip() == "\u00b6":
            longer = []
            continue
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
            if not any(people.get(c) == p for c in cands) and not any(people.get(c) == p for grp in longer for c in grp):
                who = ", ".join(f"{c} ({people.get(c) or 'none on file'})" for c in cands)
                unreg = [w2 for w2 in WORD.findall(sent)[1:] + WORD.findall(prev_raw)[1:] if w2[0].isupper() and w2.lower().rstrip("'s") not in keys
                         and w2.lower() not in COMMON_CAPS and w2.lower() not in PRON]
                unnamed = UNNAMED.search(sent) or UNNAMED.search(prev_raw)  # 0.2.9 (easy M6): "a young kobold ... her"
                fits_gone = [g for g in (gone or []) if people.get(g) == p]  # 0.2.12 (M6): "raise her later" about a dead PC
                if fits_gone and not (unreg or unnamed):
                    warns.append(f"'{w}' does not fit {who}, but fits the fallen {', '.join(fits_gone)}: \"{sent.strip()[:120]}\" (check by hand)")
                    continue
                (warns if (unreg or unnamed) else problems).append(f"'{w}' does not fit {who}: \"{sent.strip()[:120]}\""
                                                      + (f" (unregistered name nearby: {', '.join(unreg[:3])}; register it)" if unreg else "")
                                                      + (f" (an unnamed creature is nearby: '{unnamed.group(0)}'; check by hand)" if unnamed and not unreg else ""))
        if named:
            recent = (recent + [named])[-2:]
        longer = (longer + [named])[-6:]
        prev_raw = sent
    return sorted(set(problems)), sorted(set(warns))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("--file")
    a = ap.parse_args(argv)
    text = Path(a.file).read_text(encoding="utf-8") if a.file else sys.stdin.read()
    root_ = campaign_root(a.root)
    probs, warns = check_full(text, registry(root_), gone_names(root_))
    for w_ in warns:
        print(f"WARNING: {w_}")
    if probs:
        print("PRONOUN PROBLEMS:\n  " + "\n  ".join(probs)); return 1
    print("pronouns OK"); return 0


if __name__ == "__main__":
    sys.exit(main())
