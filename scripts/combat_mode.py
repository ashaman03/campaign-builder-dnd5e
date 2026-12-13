#!/usr/bin/env python3
"""Combat mode: how fights are played. A campaign setting (settings.json "combat_mode"), default 1.

  1 = play out combat every turn (higher token use)
  2 = play out every turn for bosses; auto combat for other fights, based on the player's given strategy
  3 = all combat is auto combat, based on the opening strategy
A boss is a fight whose sealed `fight:` line has "boss": true.

The interview question is `fight_pacing` (reworked 0.2.4, the owner 1:25 PM), asked on both Standard and Custom.
Its answer is mapped to combat_mode when the interview is recorded. Old answers map too:
"one pass; boss fights turn-by-turn" = 2; "turn-by-turn" = 1; "one pass" alone = 3.

  combat_mode.py --root R show                      the mode in force, and the rule for this fight
  combat_mode.py --root R set 2 --by "player said so"   change it (logged in shared/settings_log.jsonl; settings.json only)
  combat_mode.py --root R fight FIGHT_01_A          how to run that fight under the mode in force (turn-by-turn or auto)

The DM never asks the player which mode to use at a fight: it reads the setting. The player may change it anytime by saying so.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import append_jsonl, campaign_root, now_iso, paths, read_json  # noqa: E402

MODES = {
    "1": "play out combat every turn (higher token use)",
    "2": "play out every turn for bosses; auto combat for other fights, based on the player's given strategy",
    "3": "all combat is auto combat, based on the opening strategy",
}
WORDS = {"one": "1", "two": "2", "three": "3"}


def parse_mode(text):
    """'2', 'option 2', 'two' -> '2'. Raises ValueError otherwise."""
    import re
    s = str(text).strip().lower()
    if re.search(r"\bone[- ]pass\b", s):
        raise ValueError("free-text pacing answer; see mode_from_answer")
    s = re.sub(r"\b(" + "|".join(WORDS) + r")\b", lambda w: WORDS[w.group(1)], s)
    m = re.findall(r"\b([123])\b", s)
    if len(set(m)) != 1:
        raise ValueError(f"could not read a combat mode (1, 2 or 3) from '{text}'")
    return m[0]


def mode_from_answer(text):
    """Map a fight_pacing answer (new '1|2|3' or old free text) to a mode. Raises ValueError if unclear."""
    import re
    s = str(text).strip().lower()
    try:
        return parse_mode(s)
    except ValueError:
        pass
    boss_tbt = bool(re.search(r"boss\w*.*(turn[- ]by[- ]turn|every turn)", s))
    one_pass = "one pass" in s or "one-pass" in s or "auto" in s
    if one_pass and boss_tbt:
        return "2"
    if one_pass:
        return "3"
    if re.search(r"turn[- ]by[- ]turn|every turn", s):
        return "1"
    raise ValueError(f"could not read a combat mode (1, 2 or 3) from '{text}'")


def interview_mode(root):
    iv = read_json(paths(root)["builder"] / "interview.json", None)
    if not iv:
        return None
    ans = (iv.get("answers") or {}).get("fight_pacing")
    if not ans:
        return None
    try:
        return mode_from_answer(ans["value"])
    except ValueError:
        return None


def get_mode(root):
    """settings.json combat_mode, else the interview's fight_pacing answer (read only), else 1."""
    s = read_json(Path(root) / "settings.json", {}) or {}
    v = str(s.get("combat_mode", ""))
    if v in MODES:
        return v
    return interview_mode(root) or "1"


def set_mode(root, mode, by):
    from cb_common import atomic_write_json
    mode = parse_mode(mode)
    p = Path(root) / "settings.json"
    s = read_json(p, {}) or {}
    before = get_mode(root)
    s["combat_mode"] = mode
    atomic_write_json(p, s)
    append_jsonl(paths(root)["shared"] / "settings_log.jsonl",
                 {"at": now_iso(root), "key": "combat_mode", "before": before, "after": mode, "by": by})
    return before, mode


def fight_is_boss(root, heading):
    import re
    for f in sorted((paths(root)["dm"]).glob("dm*/sealed.md")) + sorted(paths(root)["sealed"].glob("card_[0-9][0-9].md")):
        text = f.read_text(encoding="utf-8")
        m = re.search(rf"^## {re.escape(heading)}\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
        if m:
            j = re.search(r"^fight: (\{.*\})\s*$", m.group(1), re.M)
            if j:
                import json
                return bool(json.loads(j.group(1)).get("boss"))
    raise ValueError(f"no fight block {heading}")


def how(mode, boss):
    if mode == "1" or (mode == "2" and boss):
        return "turn-by-turn"
    return "auto"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("show")
    st = sub.add_parser("set"); st.add_argument("mode"); st.add_argument("--by", required=True, help="who asked for the change, in words")
    fg = sub.add_parser("fight"); fg.add_argument("heading")
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    try:
        if a.cmd == "show":
            m = get_mode(root)
            src = "settings.json" if str((read_json(Path(root) / "settings.json", {}) or {}).get("combat_mode", "")) in MODES else (
                "interview fight_pacing" if interview_mode(root) else "default")
            print(f"combat_mode {m}: {MODES[m]} (from {src})")
        elif a.cmd == "set":
            b, m = set_mode(root, a.mode, a.by)
            print(f"combat_mode {b} -> {m}: {MODES[m]}")
        elif a.cmd == "fight":
            m = get_mode(root)
            boss = fight_is_boss(root, a.heading)
            print(f"{a.heading}: {'boss' if boss else 'not a boss'}; combat_mode {m}; run it {how(m, boss)}")
    except ValueError as ex:
        print(f"ERROR: {ex}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
