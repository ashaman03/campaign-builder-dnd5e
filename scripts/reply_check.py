#!/usr/bin/env python3
"""Check a DM reply BEFORE it is sent (or recorded): the status block and the roll ids it cites. Read-only except `--commit`.

  reply_check.py --root R check --file reply.txt [--kind play|talk|fight-round|fight-auto|epilogue|...] [--commit]
      0.2.8: warns when narration names a time of day the clock does not show, or a night passed with no rest/clock (M5);
      --kind epilogue refuses a dead PC written as a survivor (M7) and warns outside 200-400 words (m33).
      0.2.7: also refuses sealed heading ids (FIGHT_02_C, SCENE_01_1) or the word "sealed" in the player text, and roll ids that
      were voided (dice.py void). Word caps per kind are WARNINGS: play 300, talk 120, fight-round 450, fight-auto 900.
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
             re.compile(rf"^([A-Z][\w' -]* \d+/\d+( \(drained \d+\))?( \(\+\d+ temp\))?( \(dead\)| \(dying\)| \(stable\))?( HD \d+/\d+)? · )+{COIN}$"),  # 0.2.8 M1/m21/m22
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


SEALED_ID = re.compile(r"\b(?:FIGHT|SCENE|CLUE|SECRET|NPC_SECRET|TWIST|REVEAL|STAGE)_[0-9]{2}(?:_[A-Z0-9]+)*\b")
WORD_CAPS = {"play": 300, "talk": 120, "can_i": 120, "fight-round": 450, "fight": 450, "fight-auto": 900, "epilogue": 400}
WORD_MIN = {"epilogue": 200}  # 0.2.8 m33: an epilogue (a TPK ending too) is 200-400 words
TIME_WORDS = [  # 0.2.8 M5: narration that names a time of day the clock does not show. 0.2.9: (label, words, clock labels that fit)
    ("dawn", r"\b(at dawn|dawn breaks|first light|sunrise|the sun rises|the sky (?:turns|goes|greys|grays|pales)(?: \w+)?(?: gr[ae]y)?)\b", {"dawn", "morning"}),
    ("before dawn", r"\b(before dawn|just before dawn|the small hours)\b", {"night", "dawn"}),
    ("night", r"\b(midnight|long after dark|in the dead of night|under the stars|moonlit)\b", {"night"}),
    ("dusk", r"\b(at dusk|dusk falls|sunset|the sun sets|twilight falls)\b", {"dusk"}),
    ("midday", r"\b(noon|midday sun|high noon)\b", {"midday"}),
    # 0.2.12 (easy M5 misses): an hour window (start, end) on the 24 h clock instead of clock labels
    ("near midday", r"\b(close to (?:midday|noon)|nearly (?:midday|noon)|almost (?:midday|noon)|near(?:ly)? noon|towards? (?:midday|noon))\b", [(10.0, 12.5)]),
    ("a low sun", r"\b(the sun (?:hangs |sits |is |was |rides |sinks |hung |sat )?low|sun low|low sun|low and red|lengthening shadows|long shadows)\b", [(5.0, 7.5), (16.5, 20.0)]),
]


def _fits(fits, hour, now):
    """0.2.12: a clock-label set, or a list of (start, end) hour windows."""
    if isinstance(fits, (set, frozenset)):
        return now in fits
    h = hour % 24
    return any(a <= h < b for a, b in fits)


# 0.2.12 (easy M5): "Sunset is about two hours off" / "dawn is still hours away" talk about later, not now
LATER = re.compile(r"^\W*(?:is|are|was|lies|sits)?\s*(?:still\s+)?(?:about\s+|around\s+|maybe\s+|some\s+|nearly\s+|at least\s+)?"
                   r"(?:(?:an?|one|two|three|four|five|six|\d+|a few|a couple of|several|half an?)\s+(?:hours?|days?)|hours|far|a long way)\s+"
                   r"(?:off|away|from now|out|to go|yet)\b", re.I)
# 0.2.12 (easy B3): explaining a rule ("those come back after a long rest") is not narration of a night passing
GENERIC = re.compile(r"\b(after (?:a|your|their) (?:long|short) rest|comes? back|recovers?|regains?|once you|if you|when you|until you|"
                     r"needs? (?:a|to)|requires?|you'?ll need|that'?s what)\b", re.I)
# 0.2.9 (easy M5): a time word about the future or a habit ("the fair opens at dusk", "bees settle at dusk") is not narration of now
FUTURE = re.compile(r"\b(will|'ll|shall|going to|plan(?:s|ned)? to|until|till|by|tonight|tomorrow|opens?|starts?|begins?|settles?|"
                    r"would|could|should|might|if|once|let'?s|wants? to|ready to|intends? to|first|rest first|"  # 0.2.12 (N5): plans and orders

                    r"every|each|usually|always|expects?|wait(?:s|ing)? for|meet(?:s)? (?:you|them|us)?)\b", re.I)
NEGATION = re.compile(r"\b(not|no|never|isn'?t|aren'?t|wasn'?t|can'?t|cannot|won'?t|without|yet)\b|n't\b", re.I)
OVERNIGHT = re.compile(r"\b(next morning|the morning after|wake (?:at|to|with) (?:dawn|first light)|after (?:a|the) night'?s? (?:sleep|rest)|"
                       r"sleep through the night|well[- ]rested|a full night'?s? (?:sleep|rest)|they make camp for the night|"
                       r"the (?:rest of the )?night passes|the night wears on|by morning)\b", re.I)  # 0.2.9: + "the rest of the night passes"
SURVIVOR = re.compile(r"\b(leave|leaves|left together|ride|rides|rode|walk|walks|walked|return|returns|returned|home|survive|survives|survived|"
                      r"goes on|go on|lives on|settles?|together)\b", re.I)
FALLEN = re.compile(r"\b(dead|died|fallen|fell|killed|grave|buried|burial|mourn\w*|memory|remember\w*|ashes|body|cairn|lost|"
                    r"plaque|carved|engraved|inscribed|statue|shrine|toasts?|honou?r\w*|memorial|tomb|epitaph|monument|candle|lament|elegy)\b", re.I)  # 0.2.12 (easy B2)
MEMORIAL_OF = r"'s\s+(?:name|grave|memory|honou?r|plaque|stone|cairn|ashes|blade|sword|shield|staff|bow|cloak|ring|tomb|statue|song)"


def spoiler_problems(reply):
    """0.2.7 (playtest brutal B10): DM-side ids and the word 'sealed' never reach the player."""
    body, _ = split_status(reply)
    out = [f"'{m}' is a sealed heading id: describe what the player sees instead" for m in sorted(set(SEALED_ID.findall(body)))]
    # 0.2.9 (easy N10): "sealed with the guild's mark" is fine; only DM-side uses are refused
    if re.search(r"\bsealed\s+(block|heading|section|card|notes?|text|files?|lines?|ids?|lore|fight|stage|secret)s?\b|\b(?:the|in|from) sealed\b(?!\s+(?:with|by|in|shut|tight|behind|away|up|off))", body, re.I):
        out.append("the word 'sealed' is DM-side wording here: say what happens in the story instead")
    return out


def void_problems(root, reply):
    from dice import voided  # noqa
    vd = voided(root)
    return [f"R-{n:04d} was voided ({vd[f'R-{n:04d}']}); cite the new roll" for n in cited_ids(reply) if f"R-{n:04d}" in vd]


def word_count(reply):
    """0.2.9: words of the reply body (status block left out when present; the Rolls line never counts)."""
    body, sl = split_status(reply)
    if not (len(sl) == 3 and STATUS_RE[0].match(sl[0].rstrip())):
        body = reply  # no status block: count everything (N-R3-9: it said 0 words)
    body = "\n".join(l for l in body.splitlines() if not re.match(r"^\s*\**Rolls?\b", l, re.I))
    return len(re.findall(r"[A-Za-z0-9']+", re.sub(r"\bR-\d{4}\b", "", body)))


def word_warnings(reply, kind):
    n = word_count(reply)  # roll ids and the Rolls line never count (0.2.8 m32; 0.2.9)
    cap = WORD_CAPS.get(kind)
    out = [f"WARNING: {n} words; the cap for '{kind}' replies is {cap} (cut recaps, keep every roll cited)"] if cap and n > cap else []
    if kind in WORD_MIN and n < WORD_MIN[kind]:
        out.append(f"WARNING: {n} words; an epilogue is {WORD_MIN[kind]}-{cap} words (CB-DM-CAMPAIGN-END), a party wipe too")
    return out


def _sentence_start(text, i):
    j = max(text.rfind(".", 0, i), text.rfind("!", 0, i), text.rfind("?", 0, i), text.rfind("\n", 0, i))
    return j + 1


def _sentence(text, i):
    a = _sentence_start(text, i)
    ends = [k for k in (text.find(".", i), text.find("!", i), text.find("?", i), text.find("\n", i)) if k != -1]
    return text[a:min(ends) if ends else len(text)]


TRAVEL_WORDS = re.compile(r"\b(half a day|a full day|a day|an hour|half an hour|a couple of hours|a few hours|(\d+|two|three|four|five|six|seven|eight|nine|ten|twelve) (hours?|days?))'?s?\s+"
                          r"(walk|ride|march|journey|travel|trek|drive|hike|sail|on the road|by cart|on foot|in the saddle)\b", re.I)
WORD_N = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12}


def travel_hours(phrase):
    """(low, high) hours a duration phrase means."""
    p = phrase.lower()
    if p.startswith("half a day"):
        return 4, 7
    if p.startswith(("a full day", "a day")):
        return 7, 12
    if p.startswith("half an hour"):
        return 0.4, 0.6
    if p.startswith("an hour"):
        return 0.75, 1.5
    if p.startswith("a couple of hours"):
        return 1.5, 2.5
    if p.startswith("a few hours"):
        return 2, 5
    m = re.match(r"(\d+|\w+) (hours?|days?)", p)
    n = int(m.group(1)) if m.group(1).isdigit() else WORD_N.get(m.group(1), 0)
    return (n * 0.8, n * 1.25) if m.group(2).startswith("hour") else (n * 7, n * 12)


def travel_warnings(root, reply):
    """0.2.9 (easy N12): a travel duration in the prose must match the ride-time chart leg being travelled (or just finished)."""
    body, _ = split_status(reply)
    loc = ((read_json(paths(root)["state"], {}) or {}).get("location") or {})
    leg = loc.get("travel_position") or loc.get("last_leg")
    try:
        import traveltime as TT
        chart = TT.rows(root)
    except Exception:  # noqa: BLE001
        chart = []
    if not leg and not chart:
        return []
    here = str(loc.get("place") or "")
    out = []
    for m in TRAVEL_WORDS.finditer(body):
        lo, hi = travel_hours(m.group(0))
        sent = _sentence(body, m.start()).lower()
        modes = [md for md, rx in (("foot", r"\b(on foot|walk|march|hike|trek)"), ("horse", r"\b(ride|in the saddle|horse)"), ("cart", r"\b(cart|drive|wagon)"))
                 if re.search(rx, m.group(0).lower())] or ["foot", "horse", "cart"]
        # 0.2.12 (easy B1 / hard / normal): match the leg the sentence is about: a chart place it names, else any leg from here
        named = sorted({p for r_ in chart for p in r_[:2] if re.search(rf"\b{re.escape(p.lower())}\b", sent)})
        cands = []
        for r_ in chart:
            ends = {r_[0].lower(), r_[1].lower()}
            if named:
                hit = [p for p in named if p.lower() in ends]
                if hit and (here.lower() in ends or len(hit) == 2):
                    cands.append(r_)
            elif here.lower() in ends:
                cands.append(r_)
        def hrs(r_):
            return [TT.to_hours(r_[2 + TT.MODES.index(md)]) for md in modes if r_[2 + TT.MODES.index(md)] != "-"]
        if cands:
            if any(lo <= h <= hi for r_ in cands for h in hrs(r_)):
                continue
            if not named and leg and lo <= leg["hours_total"] <= hi:
                continue
            r0 = cands[0]
            out.append(f"WARNING: the reply says '{m.group(0)}' but the chart has {r0[0]} <-> {r0[1]} at "
                       f"{', '.join(f'{md} {r0[2 + TT.MODES.index(md)]}' for md in modes if r0[2 + TT.MODES.index(md)] != '-')}; use the chart's time")
        elif leg and not named:
            want = leg["hours_total"]
            if not (lo <= want <= hi):
                out.append(f"WARNING: the reply says '{m.group(0)}' but the leg {leg['route']} is {want:g} h on the ride-time chart; use the chart's time")
    return out


def clock_warnings(root, reply, kind="play"):
    """0.2.8 M5: the story and the clock must agree. Warnings, not refusals (a character may talk about dawn)."""
    body, _ = split_status(reply)
    st = read_json(paths(root)["state"], {}) or {}
    loc = st.get("location") or {}
    if not loc:
        return []
    from campaign import time_label  # noqa
    now = time_label(loc.get("hour", 12))
    out = []
    for label, rx, fits in TIME_WORDS:
        if _fits(fits, loc.get("hour", 12), now):
            continue
        hit = None
        for m in re.finditer(rx, body, re.I):
            sent = _sentence(body, m.start())
            before = sent[:m.start() - _sentence_start(body, m.start())]
            if FUTURE.search(before) or NEGATION.search(before):
                continue  # 0.2.9: future, habit or negated
            if LATER.search(sent[m.end() - _sentence_start(body, m.start()):]):
                continue  # 0.2.12: "sunset is about two hours off"
            if re.search(rf"\b{now}\b", body[m.end():], re.I):
                continue  # 0.2.9 (hard N10): a recap that ends at the clock's time ("before noon ... arrive in the afternoon")
            hit = m; break
        if hit:
            out.append(f"WARNING: the reply narrates {label} but the clock says {now}; advance the clock (clock / rest) or change the words")
            break
    ov = next((m for m in OVERNIGHT.finditer(body) if not NEGATION.search(_sentence(body, m.start()))
               and not GENERIC.search(_sentence(body, m.start()))
               and not FUTURE.search(body[_sentence_start(body, m.start()):m.start()])), None)
    if ov:
        led = read_jsonl(ledger_path(root))
        prev = next((x.get("clock_hours") for x in reversed(led) if x.get("clock_hours") is not None), None)
        if prev is None or loc.get("clock_hours", 0) - prev < 6:
            if kind != "epilogue":  # 0.2.9 (normal N4/N5): negated text skips the overnight check
                out.append("WARNING: the reply says a night passed (or they rested), but the clock has not moved a night's worth: "
                           "run campaign.py rest long (or clock) first; if the rest was refused, narrate no overnight")
            else:  # 0.2.12 (easy B4): an epilogue's time words are compared with the clock too
                out.append(f"WARNING: the epilogue says '{ov.group(0)}' but the clock still says Day {loc.get('day')} {now}; advance the clock first "
                           "(campaign.py clock HOURS) or keep the epilogue to the same day")
    return out


def epilogue_problems(root, reply):
    """0.2.8 M7: an epilogue never sends a dead PC home with the survivors."""
    body, _ = split_status(reply)
    st = read_json(paths(root)["state"], {}) or {}
    dead = [c["name"] for c in st.get("party", []) if any(str(x).strip().lower() == "dead" for x in c.get("conditions", []))]
    dead += [f["name"] for f in st.get("fallen", []) if f.get("dead", True)]
    living_first = {c["name"].split()[0] for c in st.get("party", []) if c["name"] not in dead}
    dead += [n.split()[0] for n in list(dead) if " " in n and n.split()[0] not in living_first]  # 0.2.9 (easy M7): the first name alone
    out = []
    for c in st.get("party", []):  # 0.2.12 (normal W5 / M7): a PC dying at 0 HP can't act in the epilogue
        conds = [str(x).strip().lower() for x in c.get("conditions", [])]
        if c.get("hp", {}).get("cur", 1) <= 0 and "dead" not in conds and "stable" not in conds:
            out.append(f"{c['name']} is dying (0 HP, death saves still running): roll the death saves (campaign.py death-save) or stabilize "
                       f"{c['name']} before the epilogue, then write what really happened")
    for sent in re.split(r"(?<=[.!?])\s+|\n+", body):
        for n in dead:
            if re.search(rf"\b{re.escape(n)}{MEMORIAL_OF}", sent, re.I):
                continue  # 0.2.12 (easy B2): "a plaque with Tamsin's name" is a memorial, not a survivor
            if re.search(rf"\b{re.escape(n)}\b", sent) and SURVIVOR.search(sent) and not FALLEN.search(sent):
                out.append(f"{n} is dead but this sentence reads as a survivor: '{sent.strip()[:100]}' (say fallen, or leave the name out)")
    return sorted(set(out))


def check_reply(root, reply):
    from campaign import status_block  # noqa
    npcs = (read_json(paths(root)["npc_shared"], {"npcs": []}) or {"npcs": []})["npcs"]
    expected = status_block(read_json(paths(root)["state"]), npcs)
    lo, hi = window(root)
    return status_problems(reply, expected) + roll_problems(reply, lo, hi) + spoiler_problems(reply) + void_problems(root, reply), hi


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
    for w_ in word_warnings(reply, a.kind) + clock_warnings(root, reply, a.kind) + travel_warnings(root, reply):
        print(w_)
    if a.kind == "epilogue":
        problems = problems + epilogue_problems(root, reply)
        if word_count(reply) < WORD_MIN["epilogue"]:  # 0.2.9 (N-R3-9): a short epilogue is a problem, not only a warning
            problems.append(f"the epilogue is {word_count(reply)} words; it must be {WORD_MIN['epilogue']}-{WORD_CAPS['epilogue']} (CB-DM-CAMPAIGN-END)")
    if problems:
        print("PROBLEMS (fix the reply, do not send it):")
        for p in problems:
            print(f"  - {p}")
        return 3
    if a.commit:
        st_ = read_json(paths(root)["state"], {}) or {}
        append_jsonl(ledger_path(root), {"at": now_iso(root), "rolls_upto": hi, "kind": a.kind, "cited": cited_ids(reply),
                                         "clock_hours": (st_.get("location") or {}).get("clock_hours")})
    print(f"reply OK ({len(cited_ids(reply))} fresh roll ids){'; committed' if a.commit else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
