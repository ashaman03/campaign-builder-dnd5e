#!/usr/bin/env python3
"""Opening-hook check for the DM's first reply of a card (turn 1, the welcome). Read-only.

The welcome must orient the player, in a few lines, from the card's `## Party goal (player-safe)` section:
  - Why here: why the party is there
  - What they want: the job, the payoff or personal stake
  - Party thoughts: what one or two party members are thinking or suspect (in character, no spoilers)
  - First moves: one or two obvious first moves
then "Your call.", then the status block. Word cap for the welcome: 300 (status block not counted).

  hook_check.py --root SANDBOX --card 01 --file welcome.txt
Exit 0 = hook present, 3 = missing parts (listed). The QA scorer uses the same function.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reply_check import split_status  # noqa: E402

FIELDS = ["Why here", "What they want", "Party thoughts", "First moves"]
STOP = set("""a an the and or of to in on at for with from by is are was were be been it its this that these those you your yours they them
their he she his her him we our us as but if than then so not no nor do does did have has had will would can could should may might
what which who whom whose there here into over under about after before again more most some any all each every one two three four
only just very too also up down out off own same such other another when where why how while because until""".split())
THOUGHT = re.compile(r"\b(think\w*|suspect\w*|wonder\w*|reckon\w*|doubt\w*|mistrust\w*|uneas\w*|worr\w*|doesn'?t like|does not like|"
                     r"has a bad feeling|bad feeling|eyes narrow|narrows? (his|her|their) eyes|frown\w*|gut|hunch|feels?|feeling)\b", re.I)
MOVES = re.compile(r"\b(you (can|could|might)|options?:|first moves?|pay|lean on|talk to|ask|walk|keep walking|confront|go down|"
                   r"head|look|follow|approach)\b", re.I)
WELCOME_CAP = 300


def party_goal(card_text):
    m = re.search(r"^## Party goal \(player-safe\)\s*$(.*?)(?=^## |\Z)", card_text, re.M | re.S)
    if not m:
        return None
    out = {}
    for line in m.group(1).splitlines():
        mm = re.match(r"^\s*-\s*(Why here|What they want|Party thoughts|First moves):\s*(.+)$", line)
        if mm:
            out[mm.group(1)] = mm.group(2).strip()
    return out


# 0.2.8 m10: a clear goal also reads as end / stop / bring back / recover / rescue / defeat / find / save / protect / escape
WANT = re.compile(r"\b(want\w*|after|looking for|seek\w*|hoping|hope|goal|job|pay|paid|reward|coin|gold|work|earn|stake|end|ends|ending|stop\w*|"
                  r"bring\w* back|recover\w*|rescu\w*|defeat\w*|find|finding|save|saving|protect\w*|escape\w*|free|reclaim\w*|avenge\w*|"
                  r"destroy\w*|break\w*|deliver\w*|retriev\w*|track\w* down|hunt\w* down|clear\w*)\b", re.I)


def want_problems(goal):
    """0.2.8 m10: run by plan_cards.py validate, so a card whose goal hook_check would reject never passes the builder's gate."""
    if not goal or "What they want" not in goal:
        return []
    if not WANT.search(goal["What they want"]):
        return [f"Party goal 'What they want' has no clear goal word (want, job, reward, stop, rescue, recover, defeat...): '{goal['What they want'][:60]}'"]
    return []


def words(text):
    return {w for w in re.findall(r"[a-z][a-z'-]{3,}", text.lower()) if w not in STOP}


def hook_problems(welcome, card_text, party_names):
    """[] when the welcome has the hook. Each problem names the missing part."""
    body = split_status(welcome)[0]
    probs = []
    goal = party_goal(card_text)
    if goal is None:
        return ["the card has no '## Party goal (player-safe)' section (builder: add one)"]
    low = body.lower()
    # why here: share content words with the card's own line.
    # what they want: the same, AND a stated want (a want/goal word), since scene words alone (gate, road) are not a goal.
    if "What they want" in goal and not WANT.search(body):
        probs.append("opening hook: 'What they want' missing (no stated goal, job, payoff or stake)")
    for field, need in (("Why here", 2), ("What they want", 1)):
        if field not in goal:
            probs.append(f"card's Party goal has no '{field}:' line")
            continue
        hit = words(goal[field]) & words(body)
        if len(hit) < need:
            probs.append(f"opening hook: '{field}' missing (the welcome shares {len(hit)} content word(s) with the card's line; needs {need})")
    # party thoughts: a party member named in the same sentence as a thinking/suspecting verb
    named = False
    for sent in re.split(r"(?<=[.!?])\s+|\n", body):
        if THOUGHT.search(sent) and any(re.search(rf"\b{re.escape(n)}\b", sent) for n in party_names):
            named = True
            break
    if not named:
        probs.append("opening hook: no party member's thought or suspicion (name one or two party members and what they think or suspect)")
    # first moves: a list, or an invitation with at least two action words
    bullets = len(re.findall(r"^\s*[-*] ", body, re.M))
    if bullets < 1 and len(set(m.group(0).lower() for m in MOVES.finditer(body))) < 2:
        probs.append("opening hook: no obvious first moves (offer one or two)")
    lines = [l.strip() for l in body.rstrip().splitlines() if l.strip()]
    if not lines or lines[-1] != "Your call.":
        probs.append("opening hook: the welcome must end with 'Your call.' (then the status block)")
    n = len(body.split())
    if n > WELCOME_CAP:
        probs.append(f"welcome is {n} words; cap {WELCOME_CAP} (status block not counted)")
    return probs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", required=True, help="campaign root or QA sandbox")
    ap.add_argument("--card", required=True)
    ap.add_argument("--file", required=True)
    a = ap.parse_args(argv)
    root = Path(a.root)
    card = root / "dm" / f"dm{a.card}" / "card.md"
    from cb_common import read_json
    st = read_json(root / "shared" / "state.json")
    names = [c["name"] for c in st["party"]]
    probs = hook_problems(Path(a.file).read_text(encoding="utf-8"), card.read_text(encoding="utf-8"), names)
    if probs:
        print("PROBLEMS:\n  " + "\n  ".join(probs))
        return 3
    print("opening hook OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
