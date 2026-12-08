#!/usr/bin/env python3
"""Fight difficulty (0.2.6, player request): the campaign's difficulty tier, settings.json "difficulty_tier".

Interview question `difficulty_tier` (Standard and Custom): easy / normal / hard / brutal (default hard). Free-text synonyms map
("deadly", "punishing", "lethal" -> brutal; "challenging", "tough" -> hard; "medium", "standard" -> normal; "casual", "gentle" -> easy).
Each tier maps to DMG 2014 encounter bands (party size x per-character XP thresholds, group multiplier):

  tier     regular fights        set pieces (sealed fight line "set_piece": true or "boss": true)
  easy     Easy (Medium ok)      Medium or Hard
  normal   Medium or Hard        Hard or Deadly
  hard     Hard (Medium ok)      Deadly
  brutal   Hard or Deadly        Deadly
Tolerance: across the campaign at least half of the regular fights sit in the tier's main band (easy: Easy, normal: Medium,
hard: Hard; brutal: Hard or Deadly). Winnable: no fight ever exceeds 1.3 x the Deadly threshold, a card with 2+ fights is never all
Deadly, and every sealed fight lists its clever-play levers and a winnable path (plan_cards.py validate checks all of it).

  difficulty.py --root R show
  difficulty.py --root R set brutal --by "player's words"    (logged in shared/settings_log.jsonl)
  difficulty.py parse "make it punishing"                    -> brutal
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import append_jsonl, atomic_write_json, campaign_root, now_iso, paths, read_json  # noqa: E402

TIERS = {
    "easy":   {"regular": ("easy", "medium"), "set_piece": ("medium", "hard"), "main": ("easy",)},
    "normal": {"regular": ("medium", "hard"), "set_piece": ("hard", "deadly"), "main": ("medium",)},
    "hard":   {"regular": ("medium", "hard"), "set_piece": ("deadly",), "main": ("hard",)},
    "brutal": {"regular": ("hard", "deadly"), "set_piece": ("deadly",), "main": ("hard", "deadly")},
}
DEFAULT = "hard"
DESCRIBE = {
    "easy": "Easy fights (DMG Easy, some Medium); set pieces Medium or Hard",
    "normal": "Normal fights (DMG Medium or Hard); set pieces Hard or Deadly",
    "hard": "Hard fights (DMG Hard, some Medium); set pieces Deadly",
    "brutal": "Brutal fights (DMG Hard or Deadly); set pieces Deadly, never over 1.3x Deadly; always winnable",
}
SYN = [  # checked in order; first match wins
    ("brutal", r"brutal|deadly|punishing|lethal|merciless|savage|nightmare|very hard|extreme|insane|unforgiving|hardcore|\b4\b"),
    ("easy", r"\beasy\b|casual|gentle|relaxed|forgiving|story mode|\blight\b|\blow\b|beginner|\b1\b"),
    ("normal", r"normal|medium|standard|moderate|average|balanced|middle|\b2\b"),
    ("hard", r"\bhard\b|challenging|tough|difficult|real challenge|\b3\b"),
]
NEG = re.compile(r"\b(not|no|never|don'?t|nothing|without|isn'?t)\b[^.,;]{0,20}$")


def parse_tier(text):
    """Map an answer to easy|normal|hard|brutal. Raises ValueError when unclear or when the only match is negated ('not brutal')."""
    s = " ".join(str(text or "").lower().replace("’", "'").split())
    if s in TIERS:
        return s
    hits = []
    for tier, rx in SYN:
        for m in re.finditer(rx, s):
            if NEG.search(s[:m.start()]):
                continue  # "not too brutal" does not pick brutal
            hits.append((m.start(), tier))
    tiers = {t for _, t in hits}
    if len(tiers) == 1:
        return tiers.pop()
    if len(tiers) > 1:
        raise ValueError(f"'{text}' names more than one difficulty ({', '.join(sorted(tiers))}); ask: easy, normal, hard or brutal?")
    raise ValueError(f"could not read a difficulty (easy, normal, hard or brutal) from '{text}'; ask again")


def get_tier(root):
    """settings.json difficulty_tier; None for campaigns made before 0.2.6 (no tier check for them)."""
    v = (read_json(Path(root) / "settings.json", {}) or {}).get("difficulty_tier")
    return v if v in TIERS else None


def is_set_piece(fight):
    return bool(fight.get("set_piece") or fight.get("boss"))


def allowed(tier, fight):
    return TIERS[tier]["set_piece" if is_set_piece(fight) else "regular"]


def set_tier(root, value, by):
    t = parse_tier(value)
    p = Path(root) / "settings.json"
    s = read_json(p, {}) or {}
    before = s.get("difficulty_tier")
    s["difficulty_tier"] = t
    atomic_write_json(p, s)
    append_jsonl(paths(root)["shared"] / "settings_log.jsonl", {"at": now_iso(root), "key": "difficulty_tier", "before": before, "after": t, "by": by})
    return before, t


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("show")
    st = sub.add_parser("set"); st.add_argument("tier"); st.add_argument("--by", required=True)
    pa = sub.add_parser("parse"); pa.add_argument("text")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "parse":
            print(parse_tier(a.text)); return 0
        root = campaign_root(a.root)
        if a.cmd == "show":
            t = get_tier(root)
            print(f"difficulty_tier {t}: {DESCRIBE[t]}" if t else f"difficulty_tier not set (campaign made before 0.2.6): {DESCRIBE[DEFAULT]}")
        else:
            b, t = set_tier(root, a.tier, a.by)
            print(f"difficulty_tier {b} -> {t}: {DESCRIBE[t]}. Cards already written keep their fights; re-check them with plan_cards.py validate.")
    except ValueError as ex:
        print(f"ERROR: {ex}", file=sys.stderr); return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
