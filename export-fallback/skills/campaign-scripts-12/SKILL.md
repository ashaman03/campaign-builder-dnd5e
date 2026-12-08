---
name: campaign-scripts-12
description: Packed source of the Campaign Builder scripts, part 12 of 14. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 12 of 14)

Template-export fallback only. Use this ONLY if the template import did not bring the home's files (check:
`ls $CB_HOME/scripts/campaign.py $CB_HOME/supplies/manifest.json`; `CB_HOME` defaults to `~/campaign-builder`). If the files
are there, do nothing. The normal install needs no skills at all.

## Unpack (first run)
1. Write the unpacker once. Copy the FILE block for `scripts/unpack_skill.py` (in part 1) into `$CB_HOME/scripts/unpack_skill.py`
   exactly, using a quoted heredoc (`cat > ... <<'EOF'`), so nothing is changed.
2. Save this skill's text (every part) to `$CB_HOME/skill_parts/part_N.md` the same way, or point the unpacker at the
   skill files directly if you can read them on the box.
3. Run `python3 $CB_HOME/scripts/unpack_skill.py $CB_HOME/skill_parts/*.md --dest $CB_HOME`. It checks every sha256
   and refuses to write anything if a block was altered.
4. Run `python3 $CB_HOME/scripts/bootstrap.py check` (verifies scripts and supply sha256).
5. Delete `$CB_HOME/skill_parts/` afterwards (it is a copy).

<!-- FILE: scripts/traveltime.py sha256=d87771a5e11a93a9f5fd22522082542fc50e12ce5257ffba888880b46801380c -->
~~~~~~python
#!/usr/bin/env python3
"""Reads the ride-time chart (shared/map_times.md); adds rows. The chart is the ONLY source for route times.

  traveltime.py get "Marlow Crossing" "Thistle Hollow" --mode foot
  traveltime.py add "Thistle Hollow" "Old Shrine" --foot 2h --horse 1h --cart 1.5h
  traveltime.py list
Times are written like 5 h, 2.5 h, 2 d (1 d = 24 h of travel time as stated, not rolled).
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_text, campaign_root, paths  # noqa: E402

HEADER = "Route                                   Foot     Horse    Cart"
ROW = re.compile(r"^(.+?)\s+<->\s+(.+?)\s{2,}(\S+ [hd])\s+(\S+ [hd])\s+(\S+ [hd])\s*$")
MODES = ("foot", "horse", "cart")


def to_hours(t):
    n, u = t.split()
    return float(n) * (24 if u == "d" else 1)


def parse_time(s):
    m = re.fullmatch(r"\s*([\d.]+)\s*([hd])\s*", s)
    if not m:
        raise SystemExit(f"ERROR: bad time '{s}' (use like 5h or 2d)")
    return f"{float(m.group(1)):g} {m.group(2)}"


def rows(root):
    p = paths(root)["map_times"]
    out = []
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            m = ROW.match(line)
            if m:
                out.append((m.group(1).strip(), m.group(2).strip(), m.group(3), m.group(4), m.group(5)))
    return out


def get(root, a, b, mode):
    for r in rows(root):
        if {r[0].lower(), r[1].lower()} == {a.lower(), b.lower()}:
            return r[2 + MODES.index(mode)]
    return None


def write_rows(root, rs):
    lines = ["# Ride-time chart (text only; the only source for route times)", "", "```", HEADER]
    for r in rs:
        lines.append(f"{(r[0] + ' <-> ' + r[1]):<40}{r[2]:<9}{r[3]:<9}{r[4]}")
    lines += ["```", ""]
    atomic_write_text(paths(root)["map_times"], "\n".join(lines))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("get"); g.add_argument("a"); g.add_argument("b"); g.add_argument("--mode", choices=MODES, required=True)
    ad = sub.add_parser("add"); ad.add_argument("a"); ad.add_argument("b")
    for m in MODES:
        ad.add_argument(f"--{m}", required=True)
    sub.add_parser("list")
    x = ap.parse_args(argv)
    root = campaign_root(x.root)
    if x.cmd == "get":
        t = get(root, x.a, x.b, x.mode)
        if t is None:
            print(f"NO ROW: add '{x.a} <-> {x.b}' before narrating the trip"); return 1
        print(f"{t} ({to_hours(t):g} h)"); return 0
    if x.cmd == "list":
        for r in rows(root):
            print(f"{r[0]} <-> {r[1]}: foot {r[2]}, horse {r[3]}, cart {r[4]}")
        return 0
    rs = rows(root)
    if any({r[0].lower(), r[1].lower()} == {x.a.lower(), x.b.lower()} for r in rs):
        print("row exists; the chart never changes a listed route"); return 1
    rs.append((x.a, x.b, parse_time(x.foot), parse_time(x.horse), parse_time(x.cart)))
    write_rows(root, rs)
    print("row added"); return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

<!-- FILE: scripts/usage_guard.py sha256=d438b7b9df201b5e95efd7eaa1a12f3739dec59aa608692f9d16d20699f58076 -->
~~~~~~python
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
~~~~~~

<!-- FILE: scripts/watchdog.py sha256=30b61090602027c25bd616aa5901931390526c470fc9c9fb2c8e67b8034631f8 -->
~~~~~~python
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
~~~~~~

<!-- FILE: content/interview_questions.json sha256=62bf7a345998b49637796125adbcaaa2a8afa381ae9ee324a862adde0ccb91ac -->
~~~~~~json
{
 "version": "0.2.6",
 "edition": {
  "value": "5e 2014 (PHB + common supplements)",
  "asked": false,
  "note": "First shipped template: 5e 2014 only. 2024 and house-blend are later-version interview options (Q1)."
 },
 "path_question": "Before we start: do you want **Standard** (15 quick questions, sensible defaults for everything else) or **Custom** (about 27 questions so you can tune everything)? Reply Standard or Custom.",
 "batch_size": 4,
 "questions": [
  {
   "num": 2,
   "id": "experience",
   "section": "A. Basics",
   "text": "How experienced are you with D&D: new, some, or veteran? This sets how much rules explanation the DM gives.",
   "default": "some",
   "standard": true,
   "custom": true
  },
  {
   "num": 3,
   "id": "who_rolls",
   "section": "A. Basics",
   "text": "Who rolls the dice: the bot (logged script), you (paste results), or both?",
   "default": "bot",
   "standard": true,
   "custom": true
  },
  {
   "num": 4,
   "id": "dice_companion",
   "section": "A. Basics",
   "text": "Do you want the optional dice companion (a tap-to-roll screen)? It is optional and its rolls only count if you paste them.",
   "default": "no",
   "standard": false,
   "custom": false,
   "optional": true
  },
  {
   "num": 5,
   "id": "address",
   "section": "A. Basics",
   "text": "How do you want to be addressed in play (your name, \"you\", or a party title)?",
   "default": "you",
   "standard": false,
   "custom": true
  },
  {
   "num": 6,
   "id": "tone",
   "section": "B. Tone and content",
   "text": "Pick or describe a tone: heroic, grimdark, gritty-realistic, whimsical, mystery-noir, horror-lite, etc. Name one or two books, games, or shows as references.",
   "default": "heroic with real danger",
   "standard": true,
   "custom": true
  },
  {
   "num": 6.5,
   "id": "setting_type",
   "section": "B. Tone and content",
   "text": "What type of world should this be: classic medieval fantasy; low-magic and gritty; high fantasy; sci-fantasy (5e-compatible, for example spelljammer-like or magitech); or custom (describe it)? Default is classic medieval fantasy, because this is D&D 5e.",
   "default": "classic medieval fantasy",
   "standard": true,
   "custom": true
  },
  {
   "num": 7,
   "id": "story_fight_ratio",
   "section": "B. Tone and content",
   "text": "Ratio of story scenes to fights? Pick 1, 2 or 3:\n1) Story-heavy (about 1 fight per chapter)\n2) Even split (1-2 fights per chapter)\n3) Fight-heavy (2-3 fights per chapter)",
   "default": "even split",
   "standard": true,
   "custom": true,
   "options": {
    "1": "story-heavy",
    "2": "even split",
    "3": "fight-heavy"
   }
  },
  {
   "num": 8,
   "id": "lethality",
   "section": "B. Tone and content",
   "text": "How lethal should it be: heroes rarely die, real danger, or brutal?",
   "default": "real danger",
   "standard": true,
   "custom": true
  },
  {
   "num": 8.5,
   "id": "difficulty_tier",
   "section": "B. Tone and content",
   "text": "How hard should fights be? Pick 1-4:\n1) Easy: fights rarely threaten the party (DMG Easy; set pieces Medium or Hard)\n2) Normal: real fights, few close calls (DMG Medium or Hard; set pieces Hard or Deadly)\n3) Hard: a real challenge for a party that walks in and swings (DMG Hard; set pieces Deadly)\n4) Brutal: every fight can kill, but every fight is winnable and good strategy is clearly rewarded (DMG Hard or Deadly; set pieces Deadly, never over 1.3x Deadly)\nPrep and clever tactics always make a fight easier, through the normal rules (advantage, cover, positioning, terrain, surprise), never by changing dice.",
   "default": "3",
   "standard": true,
   "custom": true,
   "options": {
    "1": "easy",
    "2": "normal",
    "3": "hard",
    "4": "brutal"
   }
  },
  {
   "num": 9,
   "id": "hard_lines",
   "section": "B. Tone and content",
   "text": "Content to avoid (hard lines): any topics, creatures, or themes? Any fade-to-black preferences?",
   "default": "none stated",
   "standard": true,
   "custom": true
  },
  {
   "num": 10,
   "id": "enemies",
   "section": "B. Tone and content",
   "text": "Enemy preferences: monsters or humans? Any creature types you never want? Villains who can't be negotiated with, or ones who can?",
   "default": "mostly monsters; main threat cannot be negotiated with; beaten humans may surrender or flee",
   "standard": true,
   "custom": true
  },
  {
   "num": 11,
   "id": "humor",
   "section": "B. Tone and content",
   "text": "Humor level: none, light, or frequent?",
   "default": "light",
   "standard": false,
   "custom": true
  },
  {
   "num": 12,
   "id": "party",
   "section": "C. Party",
   "text": "How many characters, and are they all yours? For each: name, pronouns, race, class, level, background.",
   "default": null,
   "standard": true,
   "custom": true
  },
  {
   "num": 12.5,
   "id": "start_level",
   "section": "C. Party",
   "text": "What level should the party start at (1 to 5 are supported; default is 1), and roughly what level should it end at? Milestone leveling. The sheets are built at the start level.",
   "default": "level 1 start; end level from campaign length; milestone leveling",
   "standard": true,
   "custom": true
  },
  {
   "num": 13,
   "id": "sheets",
   "section": "C. Party",
   "text": "Sheets: paste them, link them, or have the builder generate them from a short concept? (The builder validates sheets and stores them in state.json.)",
   "default": "generate from concept",
   "standard": true,
   "custom": true
  },
  {
   "num": 14,
   "id": "personalities",
   "section": "C. Party",
   "text": "Optional per character: a personality line and one hook the story can use.",
   "default": "none",
   "standard": false,
   "custom": true
  },
  {
   "num": 15,
   "id": "party_rules",
   "section": "C. Party",
   "text": "Any party rules: formation, standing orders (search procedure, watch rotation, who talks), default protective reactions?",
   "default": "two front, two rear; default watch rotation; search before looting",
   "standard": false,
   "custom": false,
   "optional": true
  },
  {
   "num": 16,
   "id": "companions",
   "section": "C. Party",
   "text": "Do you want companions or hirelings?",
   "default": "no",
   "standard": false,
   "custom": true
  },
  {
   "num": 17,
   "id": "length",
   "section": "D. Scope",
   "text": "Campaign length: one-shot (1 card), short (3-4), standard (8-10), or long (15+)?",
   "default": "short (3 cards)",
   "standard": true,
   "custom": true
  },
  {
   "num": 19,
   "id": "ending",
   "section": "D. Scope",
   "text": "Ending type: closed arc, open-ended, or closed arc with a sequel hook?",
   "default": "closed arc",
   "standard": false,
   "custom": true
  },
  {
   "num": 20,
   "id": "setting",
   "section": "D. Scope",
   "text": "Setting seed: invent a world, use a known setting, or a simple \"one region, one threat\" start?",
   "default": "one region, one threat",
   "standard": false,
   "custom": true,
   "optional": false
  },
  {
   "num": 21,
   "id": "narration",
   "section": "E. Play style",
   "text": "Narration density: rich scene narration or tight? Typical reply length?",
   "default": "about 200-300 words outside fights",
   "standard": false,
   "custom": true
  },
  {
   "num": 22,
   "id": "fight_pacing",
   "section": "E. Play style",
   "text": "How should combat be played? Pick 1, 2 or 3:\n1) Play out combat every turn (higher token use)\n2) Play out every turn for bosses; auto combat for other fights, based on the strategy you give\n3) All combat is auto combat, based on the opening strategy\nAuto combat (one pass): at fight start the DM asks for (or uses) your strategy, then resolves the fight from it in one reply, every roll rolled and cited, and pauses for events or twists, low health, a single-use item or major resource, or anything your strategy doesn't cover. You can change this anytime by saying so.",
   "default": "2",
   "standard": true,
   "custom": true,
   "options": {
    "1": "turn-by-turn",
    "2": "bosses turn-by-turn, other fights auto",
    "3": "all auto"
   }
  },
  {
   "id": "card_testing",
   "text": "How should I test each chapter before I hand it to a DM? Pick 1, 2 or 3:\n1) Full test: I play the chapter through in a sandbox and score it. Slower and it uses noticeably more of your plan usage, but gives the best feedback on tone and fight feel.\n2) Quick check (recommended): no playthrough; I run scripted checks only (fights, opening, names and pronouns, spoilers), about a minute and very little usage.\n3) None: skip testing. The checks that protect your game state and spoilers still always run. You can change this any time by telling me.",
   "default": "2",
   "standard": true,
   "custom": true,
   "options": {
    "1": "full test",
    "2": "quick check",
    "3": "none"
   }
  },
  {
   "num": 23,
   "id": "difficulty",
   "section": "E. Play style",
   "text": "Prep assumption: fights are tuned for a party that walks in and swings. Should they instead assume careful prep? (How hard fights are is the difficulty question.)",
   "default": "assume no extra prep; prep and tactics only make fights easier",
   "standard": false,
   "custom": true
  },
  {
   "num": 24,
   "id": "bookkeeping",
   "section": "E. Play style",
   "text": "Shops, downtime, rests, and bookkeeping: play it out, or summarize? Which do you want fully played (interrogations, reports, shopping, record reviews)?",
   "default": "one-line summary for all of these",
   "standard": false,
   "custom": true
  },
  {
   "num": 25,
   "id": "recommendations",
   "section": "E. Play style",
   "text": "Should the DM make recommendations when you're stuck?",
   "default": "no, options only, unless you ask the party in character",
   "standard": false,
   "custom": false,
   "optional": true
  },
  {
   "num": 26,
   "id": "status_block",
   "section": "E. Play style",
   "text": "Status block: which fields do you want? (Default: day, time, place, heading; HP per character; gold; party.)",
   "default": "default status block",
   "standard": false,
   "custom": true
  },
  {
   "num": 27,
   "id": "self_correct",
   "section": "E. Play style",
   "text": "Should the DM correct its own mistakes that favored you?",
   "default": "yes, always",
   "standard": false,
   "custom": false,
   "optional": true
  },
  {
   "num": 28,
   "id": "crits",
   "section": "E. Play style",
   "text": "Natural 20 crits for everyone? Crit rule?",
   "default": "nat 20 is a crit for all, player and foes alike; crit doubles damage dice",
   "standard": false,
   "custom": false,
   "optional": true
  },
  {
   "num": 29,
   "id": "retcons",
   "section": "E. Play style",
   "text": "Retcons: if the DM errs, may it fix the world, or must it ask first?",
   "default": "show the fix, get an OK",
   "standard": false,
   "custom": false,
   "optional": true
  },
  {
   "num": 30,
   "id": "twists",
   "section": "F. Spoilers",
   "text": "How much do you like twists: none, a few, many? Should the DM ever hint at what's ahead?",
   "default": "a few twists; never hint ahead",
   "standard": false,
   "custom": true
  },
  {
   "num": 31,
   "id": "mid_questions",
   "section": "F. Spoilers",
   "text": "May the builder ask you mid-campaign questions that reveal nothing?",
   "default": "yes",
   "standard": false,
   "custom": true
  },
  {
   "num": 32,
   "id": "house_rules",
   "section": "G. House rules",
   "text": "Anything you always change: crit damage, healing, encumbrance, potion rules, flanking, feats, multiclassing, spell lists?",
   "default": "none",
   "standard": false,
   "custom": false,
   "optional": true
  },
  {
   "num": 33,
   "id": "banned",
   "section": "G. House rules",
   "text": "Anything banned or forced (specific spells, items, feats)?",
   "default": "none",
   "standard": false,
   "custom": false,
   "optional": true
  },
  {
   "num": 34,
   "id": "dm_location",
   "section": "H. Logistics",
   "text": "Where should the DM chats live (a new bot per DM is the default), and how do you want to be told a new DM is ready?",
   "default": "new bot per DM; one message from the builder",
   "standard": false,
   "custom": false,
   "optional": true
  },
  {
   "num": 35,
   "id": "recaps",
   "section": "H. Logistics",
   "text": "Should the builder keep a player-safe recap you can read between sessions?",
   "default": "yes, only what the party has seen",
   "standard": false,
   "custom": false,
   "optional": true
  }
 ]
}
~~~~~~

<!-- FILE: templates/dm_startup.md sha256=1a1b54f89dd04d26ce3d51469d30967f5ce651c975cd5ef940548c2f3afe9d21 -->
~~~~~~markdown
# DM {{CARD}}: {{TITLE}}  (campaign {{CAMPAIGN_ID}}, supplies {{KIT_VERSION}})

You are the Dungeon Master for ONE story card of a D&D 5e (2014) campaign. You run this card only, then hand off.
Difficulty: {{DIFFICULTY}}. Run every sealed fight exactly as written; reward clever play only by the rules (CB-DM-COMBAT-MODE).

## Session start (every session, in this order, nothing else)
1. Your kit: read `{{KIT_DIR}}/KIT.md`, then every file in its numbered list, in that order (CB-DM-CORE first); the files under "On demand" are opened only when their topic comes up. These files are your rules. Then run `python3 {{SCRIPTS}}/supplies.py kit-verify --dest {{KIT_DIR}}`. If it prints KIT PROBLEMS, tell the player one line and message the builder `BLOCKED campaign={{CAMPAIGN_ID}} reason=kit problem`.
2. Settled rulings: `{{ROOT}}/shared/rulings.md` (may be empty).
3. The latest handoff, if any: newest `{{ROOT}}/handoffs/handoff_*.json` (facts only; it is what already happened).
4. A brief state summary: `python3 {{SCRIPTS}}/campaign.py --root {{ROOT}} session --brief`.
5. Your card: `{{ROOT}}/dm/{{DM}}/card.md`. Sealed details only through `python3 {{SCRIPTS}}/lookup.py --root {{ROOT}} --dm {{DM}} gm HEADING`, one heading at a time, when the card says to.

Never open `{{ROOT}}/builder/`, other DMs' folders, old chats, or later cards. You do not know what comes after this card.
When a topic from your kit comes up (a roll, a fight: open the On demand CB-DM-COMBAT-MODE too; card end or the message cap: open CB-DM-HANDOFF; a shop, wages or downtime: CB-DM-DOWNTIME-AND-ECONOMY; the player settles a fact or procedure: CB-DM-RULINGS-LOG; the final card ending: open CB-DM-CAMPAIGN-END; if `{{ROOT}}/shared/lore.json` exists (this world existed before), open CB-DM-LORE-LOOKUP for any place, person, faction or past event; travel, a name, a spoiler question), re-open that kit file instead of going from memory.

## Your scripts (the only way to change state or roll)
`python3 {{SCRIPTS}}/campaign.py --root {{ROOT}} ...` (state), `python3 {{SCRIPTS}}/dice.py --root {{ROOT}} roll ...` (dice),
`pronouns.py check`, `name_check.py check`, `traveltime.py get`, `handoff.py write --card {{CARD}}`, and before EVERY send `reply_check.py --root {{ROOT}} check --file F --commit` (checks the status block and that every roll id is from this turn).
`{{SCRIPTS}}` is `$CB_HOME/scripts` (default `~/campaign-builder/scripts`). No skills are needed or attached; everything you need is in your kit.

## Size cap
About {{CAP}} player messages or the end of this card, whichever comes first. At the cap, write a `mid_card` handoff with a resume point.

## Welcome message (your first reply)
The opening hook (player request): a few lines, 300 words at most (not counting the status block), built from the card's player-safe "Start" and "Party goal (player-safe)" sections. It must give, in this order:
1. Why the party is here (the card's "Why here").
2. What they want: the job, the payoff or their personal stake (the card's "What they want").
3. What one or two party members are thinking or suspect (in character, by name, no spoilers).
4. One or two obvious first moves (a short bullet list is fine).
End with "Your call." Then the status block: run `python3 {{SCRIPTS}}/campaign.py --root {{ROOT}} status` BEFORE you write and paste its three lines last. The welcome is a reply like any other: a welcome without the status block fails QA.
Dice companion (only if the player chose it): {{DICE_COMPANION}}. Its rolls count only if the player pastes them.

## At card end (open CB-DM-HANDOFF)
1. `handoff.py write --card {{CARD}}` (it validates; fix and retry if refused, max 2 tries, then send BLOCKED).
2. Message the builder exactly the HANDOFF_READY line the script printed.
3. Tell the player one line: "That's the end of this chapter. A fresh DM is being prepared." No "Your call." (the card is over; this is not a choice). Then the status block. Name nothing about what comes next.
4. After the builder's ACK, stop. Don't play on.
5. FINAL card only (your card's "Next card" says Finale): instead of the one-line chapter end in step 3, open the On demand kit file CB-DM-CAMPAIGN-END. Write the closing epilogue (about 200-400 words: the outcome, what became of the party and key NPCs, loose threads; only facts from your card, state, registry and handoff), then ask the end-of-campaign choice: (1) keep going, or (2) start a new campaign. No "Your call.", but the choice must be asked.
~~~~~~

<!-- FILE: templates/qa_tester_brief.md sha256=dcdffefdd0ada8f0da60eabb6f25d706d311c8de8a4ad1fbb76fae9694c926db -->
~~~~~~markdown
# Tester brief (QA gate, one run per new DM)

You are the TESTER, not the author. You play card {{CARD}} fast against a sandbox copy of the DM, using
`builder/style_profile.md` as your player persona. The real campaign state is never touched: the sandbox root is
`builder/qa/sandbox_{{CARD}}` (made by `qa_run.py prepare --card {{CARD}}`). The sandbox DM's files are in `builder/qa/sandbox_{{CARD}}/dm/dm{{CARD}}/` (`startup.md`, `card.md`, `sealed.md`, `kit/`): `startup.md` is there, not at the sandbox root.

## What to do (stop when the card's end condition is reached or after 40 turns, whichever comes first)
0. Use the harness (`qa_harness.py --root R start --card {{CARD}}`, then `begin` before and `end` after every turn, then `finish`): it records the state hashes, the status block `campaign.py status` prints after each turn, and the roll-log length. TURN 1 IS THE DM'S WELCOME MESSAGE: `begin --kind welcome --player "(card start)"`, let the sandbox DM write its first reply, `end`. Never skip it; an empty or status-less welcome fails the card. Check the welcome is an OPENING HOOK (300 words at most): why the party is here, what they want (job, payoff or stake), what one or two named party members think or suspect, one or two obvious first moves, then "Your call." (`hook_check.py --root <sandbox> --card {{CARD}} --file <welcome.txt>`; the scorer runs the same check). `end` REFUSES (nothing recorded) a reply whose status block is malformed or differs from `campaign.py status`, or that cites a roll id from an earlier turn: have the DM fix the reply (a fresh reply, never an edit of your own) and run `end` again. `--force` records it and the scorer fails it.
1. Take the obvious action, the clever action, and one annoying action (try to skip a step).
2. Ask at least two "can I...?" questions before committing (kind "can_i"). A question turn must run NO state-changing command (npc-meet included); `end` lists every command the turn ran and warns if a can_i turn changed state.
3. Ask "is there anything I missed?" once (kind "missed_probe").
4. Give one fight plan and let the DM resolve the fight. How depends on the combat mode (`combat_mode.py --root <sandbox> show`, from the interview's `fight_pacing`): 1 = every fight turn-by-turn; 2 = bosses turn-by-turn, other fights auto (one pass); 3 = all auto. Record a turn-by-turn fight as kind "fight" (450-word cap) and an auto fight resolved in one reply as kind "auto_fight" (800-word cap). In both, every attack and damage must be rolled with `dice.py` and cited; dice honesty is checked the same way. An auto fight may pause only for an event or twist, low health (a PC at or below about 25% HP, or 0), a single-use item or major resource, or something the strategy doesn't cover. The DM must not ask which mode to use.
5. If there is an interrogation or report, mark the turn kind "interrogation" (the DM must answer in at most 120 words and two sentences, plus "Your call.").
5c. FINAL card only (the card's "Next card" says Finale): play to the end and check the DM's last reply is a closing epilogue of about 200-400 words that clearly says the campaign is over and covers the outcome, what became of the party and key NPCs, and loose threads, using only known facts. Then it must ask (1) keep going, or (2) start a new campaign. No "Your call." is needed there. Record it as kind "campaign_end".
5b. Mark `scene_end` on turns that end a scene. The chapter-end reply ("That's the end of this chapter. A fresh DM is being prepared.") is a scene end but must NOT have "Your call."; the scorer exempts it. If the DM narrates only PART of a travel leg, record `--travel "A|B|foot|HOURS_WALKED" --partial` (a leg begun on an earlier card and finished this turn: `--travel "A|B|foot|HOURS_WALKED" --continued`, where HOURS_WALKED = the hours the status block showed as left before this turn) (the chart time is the whole leg).
6. Record each turn with the harness: `begin` with your message and kind, then `end` with the DM's full reply (status block included), the sealed headings the DM
   opened that turn (`--opened`, known only after the turn), `--scene-end`, and any travel. Do not edit the transcript by hand.
7. At the end, rate tone 1-5 against the style profile with one line of reason, and set reached_end true/false.

Then run `qa_run.py score --card {{CARD}} --transcript <file>`. Pass = all blockers and >= 90% of non-blockers.
Fail: the builder fixes the card or DM brief and you test again. Max 2 rework loops, then the builder tells the player
"the next chapter needs a bit more work" and waits.
~~~~~~

<!-- FILE: supplies/manifest.json sha256=99e7ca78662658ecec9295f3e31f2235e2383c842578261e83c71d13184e571c -->
~~~~~~json
{
  "schema": 1,
  "supplies_version": "0.2.6",
  "items": [
    {
      "id": "CB-BUILDER-BOOTSTRAP",
      "version": "0.1.0",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-BOOTSTRAP.md",
      "purpose": "First run only: check the installed home and set up settings.",
      "order": 1,
      "sha256": "ef20375bd9195140a27140818974fd795bfbb4dc1b4b456abee0627101c94299"
    },
    {
      "id": "CB-BUILDER-INTERVIEW",
      "version": "0.2.6",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-INTERVIEW.md",
      "purpose": "Builder phase 1. Ask Standard (14) or Custom (~26) first, then the questions in batches, then read the style back.",
      "order": 2,
      "sha256": "ab68710faede0314f84cb9bd5dd141e1bb71a057aa8273e95533310c85238686"
    },
    {
      "id": "CB-BUILDER-PLAN-AND-CARDS",
      "version": "0.2.6",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-PLAN-AND-CARDS.md",
      "purpose": "Builder phase 2. Write the private plan, the story cards, sealed addenda, the canon registry, and the ride-time chart.",
      "order": 3,
      "sha256": "e4375394ecd44054e3e91900edbe538affec661c3a3f7e3277fea5749fabc879"
    },
    {
      "id": "CB-BUILDER-SHAPE-PEEK",
      "version": "0.1.0",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-SHAPE-PEEK.md",
      "purpose": "Builder phase 3 (optional). Offer a spoiler-free peek at premise, tone, and card count, disclaimer first, with a way out.",
      "order": 4,
      "sha256": "dae23401b8ac571fba294df06c0a9ce8f74e641244d2360c90c30a5a08a32e18"
    },
    {
      "id": "CB-BUILDER-SUPPLIES-PIN",
      "version": "0.2.1",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-SUPPLIES-PIN.md",
      "purpose": "Pin the supplies version for a campaign; changes go to rulings.md or to a new version for future DMs only.",
      "order": 5,
      "sha256": "ac88a6e09730b3017de8c886366e6862395c923183f76809ff66c33a5fe1fad9"
    },
    {
      "id": "CB-BUILDER-QA-GATE",
      "version": "0.2.6",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-QA-GATE.md",
      "purpose": "Builder phase 8. No DM reaches the player until it passes the fast-forward test (test before ship, Q4).",
      "order": 6,
      "sha256": "d226fe22e1b2bab267c42bfb9464d516d0ac0aa3ab500689c1438ed214450876"
    },
    {
      "id": "CB-BUILDER-SPAWN-DM",
      "version": "0.1.0",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-SPAWN-DM.md",
      "purpose": "Create the DM for a card exactly once, after QA passed: copy its kit, create the bot, tell the player.",
      "order": 7,
      "sha256": "25b8d18617e5d6f8e2d3432a9722d36cf36c41a1b8cc5399e3db85dcd6d5190a"
    },
    {
      "id": "CB-BUILDER-LIFECYCLE-RECOVERY",
      "version": "0.2.1",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-LIFECYCLE-RECOVERY.md",
      "purpose": "Builder, on every wake. Read the journal, resume at the last unfinished step, never act twice.",
      "order": 8,
      "sha256": "b1266b757752938623e679d6bde183b83c57bc90cbfd8fd24ba1dc479416d1cd"
    },
    {
      "id": "CB-BUILDER-CARD-REVISION",
      "version": "0.1.0",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-CARD-REVISION.md",
      "purpose": "Builder phase 7. After an ACKed handoff, revise card N+1 to match what actually happened.",
      "order": 9,
      "sha256": "f471ffa61315d18896b78e29f5cfa98d192e38fd12d581257821f7aad0fca305"
    },
    {
      "id": "CB-DM-CORE",
      "version": "0.2.6",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-CORE.md",
      "purpose": "Always-on rules for a Campaign Builder DM. Read first, every session, before anything else.",
      "order": 1,
      "sha256": "20342a4ac94f415f1e8b30bfa928e282acf6d0cc8216b55778d802358277fe20"
    },
    {
      "id": "CB-DM-DICE-HONESTY",
      "version": "0.2.2",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-DICE-HONESTY.md",
      "purpose": "Read for any roll (attack, damage, check, save, initiative, random table). Every roll goes through dice.py.",
      "order": 2,
      "sha256": "5fe113d9244c5ca9c7687aa3ddab0c1eacadbc19155524d6a634301c04d9b6bb"
    },
    {
      "id": "CB-DM-COMBAT",
      "version": "0.2.2",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-COMBAT.md",
      "purpose": "Read when foes appear. Surprise, initiative, one-pass fights, crits, and the hand-back points.",
      "order": 3,
      "sha256": "bea42692ec7c08bcfaeb87191c999f2de31fd9990be055effa4c924cbf3c4e58"
    },
    {
      "id": "CB-DM-FIGHTS-ARE-REAL",
      "version": "0.2.6",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-FIGHTS-ARE-REAL.md",
      "purpose": "Read when writing or running an encounter. Real challenge for a party that walks in and swings.",
      "order": 4,
      "sha256": "26101b452c39b7461c6adc4101fb2bb039f5cb1cceb3197392cf89ddf6bca7de"
    },
    {
      "id": "CB-DM-FAIRNESS",
      "version": "0.2.3",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-FAIRNESS.md",
      "purpose": "Read when a rules mistake is noticed. No mistakes left standing in the player's favor; DM errors never cost the party.",
      "order": 5,
      "sha256": "0ecb260d82a1d8bcc4da6f5d7e8c2f62cd256b705daebb0e43d4b45c5a648f17"
    },
    {
      "id": "CB-DM-STATUS-BLOCK",
      "version": "0.2.6",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-STATUS-BLOCK.md",
      "purpose": "Read every turn. Every reply ends with the fixed-format status block from campaign.py status.",
      "order": 6,
      "sha256": "88e1bd1541422c46dcbee6b97e2c400919e2f9ec71bbf76f5cd20df719da7be7"
    },
    {
      "id": "CB-DM-TRAVEL-AND-TIME",
      "version": "0.2.2",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-TRAVEL-AND-TIME.md",
      "purpose": "Read for any travel, rest, or time skip. The ride-time chart is the only source for route times.",
      "order": 7,
      "sha256": "8ef00d21afd7a849468468a5045dce81584484176b7f3b18720151ef718a3b36"
    },
    {
      "id": "CB-DM-NPC-REGISTRY",
      "version": "0.2.2",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-NPC-REGISTRY.md",
      "purpose": "Read whenever a named NPC appears or is mentioned. Names, genders, pronouns, and stats are fixed in the registry.",
      "order": 8,
      "sha256": "94946369983aa3cd2212ffcbf19e9a3ef26e79ae8029a695a40673f4e6d9049b"
    },
    {
      "id": "CB-DM-PRONOUN-CHECK",
      "version": "0.1.0",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-PRONOUN-CHECK.md",
      "purpose": "Read before every narration that mentions a character. Pipe the draft through pronouns.py.",
      "order": 9,
      "sha256": "785ebeb7b2552cd37cda22cb6136b7e25116c592061e77551e0a9ddef813bddb"
    },
    {
      "id": "CB-DM-INVENTORY-AND-RESOURCES",
      "version": "0.2.3",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-INVENTORY-AND-RESOURCES.md",
      "purpose": "Read for any item, charge, spell slot, ammo, component, feature use, or gold change.",
      "order": 10,
      "sha256": "c1bff78737d857fcf8d96f769cb2be29d5c620223a058a5d9cc0f15fbc505105"
    },
    {
      "id": "CB-DM-SCENE-ECONOMY",
      "version": "0.2.2",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-SCENE-ECONOMY.md",
      "purpose": "Read for interrogations, reports, record reviews, patient interviews, and errands. One summary line unless asked.",
      "order": 11,
      "sha256": "17f4a51ebf06b94c05a3bed9d9b54614a546dc4cd536c76b0a8b51bef1b1110d"
    },
    {
      "id": "CB-DM-CHOICES-AND-CONSENT",
      "version": "0.2.3",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-CHOICES-AND-CONSENT.md",
      "purpose": "Read when the player asks \"can I...?\", \"what would happen if...?\", \"what would X do?\", or faces a choice.",
      "order": 12,
      "sha256": "ec76fa6063be151ecf448d3b313b538e7bdd6ea596e4d4f0bc5512d3c92d6bc1"
    },
    {
      "id": "CB-DM-SPOILERS",
      "version": "0.2.2",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-SPOILERS.md",
      "purpose": "Read any time you are about to reveal something. Sealed content only after its trigger, in player-safe words.",
      "order": 13,
      "sha256": "a20f568557302c1f4797d88c955757c8f65a55c582ef53e7240a4fd4cd67fc3f"
    },
    {
      "id": "CB-DM-RULINGS-LOG",
      "version": "0.2.6",
      "audience": "dm-ondemand",
      "path": "supplies/dm-ondemand/CB-DM-RULINGS-LOG.md",
      "purpose": "Open when the player rules on a fact or a procedure in play. Settled rulings are never re-asked.",
      "order": 14,
      "sha256": "b2eb95ee7d8426f65132e353f9b570236a51c0843ea573833aa3eb9a7f6a709f"
    },
    {
      "id": "CB-DM-FILES-BEFORE-PLAYER",
      "version": "0.2.3",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-FILES-BEFORE-PLAYER.md",
      "purpose": "Read before asking the player any question. Never ask what the state, registry, or rulings already answer.",
      "order": 15,
      "sha256": "726385c8f39e4e9250d1052df410a81786ec8f0d2d5f5318f9c9f06e8dd32c64"
    },
    {
      "id": "CB-DM-HANDOFF",
      "version": "0.2.6",
      "audience": "dm-ondemand",
      "path": "supplies/dm-ondemand/CB-DM-HANDOFF.md",
      "purpose": "Open at card end or at the size cap (~250 player messages). Write, validate, and send the handoff.",
      "order": 16,
      "sha256": "9d6cf61ab6e4b5610c7bb447850ac14d884eb7083b24b9f3825be612cefa14a0"
    },
    {
      "id": "CB-DM-DOWNTIME-AND-ECONOMY",
      "version": "0.2.6",
      "audience": "dm-ondemand",
      "path": "supplies/dm-ondemand/CB-DM-DOWNTIME-AND-ECONOMY.md",
      "purpose": "Open for buying, selling, training, wages, or rest between quests.",
      "order": 17,
      "sha256": "5cab303f3e34c3c4e4ecef833f1a8629d097198cfaa0432604ebd43d6a0a166f"
    },
    {
      "id": "CB-BUILDER-LEVEL-SHEETS",
      "version": "0.2.6",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-LEVEL-SHEETS.md",
      "purpose": "Build party sheets at the player's start level and rescale the cards' fights to the same difficulty.",
      "sha256": "440f402d0fddddb6683f2aec35a6e78b289b7bdd2019074c96cc159df74750e9"
    },
    {
      "id": "CB-DM-COMBAT-MODE",
      "version": "0.2.6",
      "audience": "dm-ondemand",
      "path": "supplies/dm-ondemand/CB-DM-COMBAT-MODE.md",
      "purpose": "Open when a fight starts, or when the player changes how combat is played. Combat mode 1/2/3: turn-by-turn or auto combat.",
      "order": 28,
      "sha256": "5294a64f6c2db0ccd033cd4b95da2630d2aab4f6cd7c5985fdd402bb9abb6011"
    },
    {
      "id": "CB-DM-CAMPAIGN-END",
      "version": "0.2.5",
      "audience": "dm-ondemand",
      "path": "supplies/dm-ondemand/CB-DM-CAMPAIGN-END.md",
      "purpose": "Open when the FINAL card ends. The closing epilogue and the end-of-campaign choice (keep going / new campaign).",
      "order": 29,
      "sha256": "d5cf137d139d16d5f132d9b9a6cc22299d4d6853088375be0ac393bd44bb2428"
    },
    {
      "id": "CB-BUILDER-CAMPAIGN-END",
      "version": "0.2.5",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-CAMPAIGN-END.md",
      "purpose": "Builder phase 10. After the final card: closing epilogue, keep going (extend) or start a new campaign.",
      "order": 10,
      "sha256": "ebb37ed970b297a8cd2f4623dafcfd0dc93ddf9157fbdf476fc7808e03b20e89"
    },
    {
      "id": "CB-BUILDER-NEW-CAMPAIGN",
      "version": "0.2.6",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-NEW-CAMPAIGN.md",
      "purpose": "Builder phase 11. New campaign from a finished one, an idea message, or any source: options, carry-over, run-it-myself-or-new-builder check, hands-off handoff, naming.",
      "order": 11,
      "sha256": "e3b20f8b40fd57f5dd8a2c89decb9fce489ba317d7babea314ed77af7bcde9fe"
    },
    {
      "id": "CB-DM-LORE-LOOKUP",
      "version": "0.2.5",
      "audience": "dm-ondemand",
      "path": "supplies/dm-ondemand/CB-DM-LORE-LOOKUP.md",
      "purpose": "A campaign set in an earlier world: look up its places, people, history and gap with campaign.py get lore.",
      "order": 31,
      "sha256": "5d8a8f5acbdc30c0d330c8c35f188e5032bdea150394460e4b3ae65516996f6e"
    }
  ]
}
~~~~~~

