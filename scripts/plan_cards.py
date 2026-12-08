#!/usr/bin/env python3
"""Builder: install a written plan and cards, validate card format and fight budgets, and do the
mechanical part of revising card N+1 from handoff N (exact start place and clock, change note).
Writing the story itself is the builder's own work; this script checks it.

  plan_cards.py install --source DIR [--level N] [--cards 01,02]
        plan.md, cards/, sealed/, npc_registry.json, map_times.md. --level N: a card written for that start level, if the source has
        one in DIR/levelN/ (for example DIR/level5/cards and DIR/level5/sealed), replaces the base card. --cards: install only these cards (plan.md is left alone);
        what is replaced is archived first, never deleted.
  plan_cards.py validate --card 01              format, size <= 6 KB, GM-only pointers, registry, fight budget
  plan_cards.py revise --card 02 --handoff handoffs/handoff_01.json
  plan_cards.py budget --card 02                prints the fight budget math
  plan_cards.py tier-check                      (0.2.6) at least half of the regular fights sit in the difficulty tier's main band
Difficulty (0.2.6): settings.json difficulty_tier (difficulty.py) sets which DMG band each fight may use; set pieces are marked
"set_piece": true (or "boss": true) on the fight line. Every sealed fight lists "Clever-play levers:" and "Winnable path:".
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_json, atomic_write_text, campaign_root, ensure_layout, now_iso, paths, read_json  # noqa: E402

MAX_CARD_BYTES = 6 * 1024
FRONT = ["card_id", "title", "arc_role", "party_level", "status", "length_target_player_messages", "schema_version"]
SECTIONS = ["Goal and end condition", "Start (player-safe)", "Party goal (player-safe)", "Scenes", "Fights", "People", "Clues and choices",
            "Travel legs", "State seeds", "Rewards", "Do not invent", "Continuity", "Next card"]
# DMG 2014 per-character XP thresholds (easy, medium, hard, deadly), levels 1-10
THRESH = {1: (25, 50, 75, 100), 2: (50, 100, 150, 200), 3: (75, 150, 225, 400), 4: (125, 250, 375, 500),
          5: (250, 500, 750, 1100), 6: (300, 600, 900, 1400), 7: (350, 750, 1100, 1700), 8: (450, 900, 1400, 2100),
          9: (550, 1100, 1600, 2400), 10: (600, 1200, 1900, 2800)}
CR_XP = {"0": 10, "1/8": 25, "1/4": 50, "1/2": 100, "1": 200, "2": 450, "3": 700, "4": 1100, "5": 1800, "6": 2300,
         "7": 2900, "8": 3900, "9": 5000, "10": 5900}
PRE_024_CAMPAIGNS = {"legacy-test-01"}  # pre-0.2.4 test campaign whose cards are kept as they are
NOTES = []  # non-blocking notes from the last validate() call (0.2.4)
DEADLY_CEILING = 1.3  # a Deadly set piece may go up to 30% over the Deadly threshold


def multiplier(n):
    return 1 if n == 1 else 1.5 if n == 2 else 2 if n <= 6 else 2.5 if n <= 10 else 3 if n <= 14 else 4


def front_matter(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return None
    out = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip().strip('"')
    return out


def sealed_sections(text):
    return {m.group(1): m.group(2).strip() for m in re.finditer(r"^## ([A-Z0-9_]+)\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)}


def fight_budget(fight, level, size):
    e, m, h, d = (x * size for x in THRESH[level])
    count = sum(x["count"] for x in fight["monsters"])
    raw = sum(CR_XP[str(x["cr"])] * x["count"] for x in fight["monsters"])
    adj = raw * multiplier(count)
    band = "trivial" if adj < e else "easy" if adj < m else "medium" if adj < h else "hard" if adj < d else "deadly"
    want = fight["difficulty"]
    if want == "hard":
        ok = h <= adj < d
    elif want == "deadly":
        ok = d <= adj <= d * DEADLY_CEILING
    else:
        ok = band == want
    return {"raw_xp": raw, "monsters": count, "adjusted_xp": adj, "band": band, "wanted": want, "ok": ok,
            "thresholds": {"easy": e, "medium": m, "hard": h, "deadly": d}}


def validate_card(card_text, sealed_text, canon, party_size=4, tier=None):
    errs = []
    if len(card_text.encode("utf-8")) > MAX_CARD_BYTES:
        errs.append(f"card is {len(card_text.encode())} bytes; hard cap is {MAX_CARD_BYTES}")
    fm = front_matter(card_text)
    if fm is None:
        return ["missing front matter"]
    for k in FRONT:
        if k not in fm:
            errs.append(f"front matter missing {k}")
    for s in SECTIONS:
        if not re.search(rf"^## {re.escape(s)}", card_text, re.M):
            errs.append(f"missing section: {s}")
    sealed = sealed_sections(sealed_text)
    for line in card_text.splitlines():
        if "GM-only:" in line and ("Reveal when:" not in line or "lookup gm" not in line):
            errs.append(f"GM-only line without trigger or sealed pointer: {line.strip()[:80]}")
    for h in re.findall(r"lookup gm ([A-Z0-9_]+)", card_text):
        if h not in sealed:
            errs.append(f"pointer to missing sealed heading {h}")
    reg = {n["id"]: n for n in canon["npcs"]}
    for m in re.finditer(r"(NPC-\d+) ([^(]+?) \((\w+/\w+)\)", card_text):
        nid, name, pron = m.group(1), m.group(2).strip(), m.group(3)
        if nid not in reg:
            errs.append(f"{nid} not in the canon registry")
        elif reg[nid]["name"] != name or reg[nid]["pronouns"] != pron:
            errs.append(f"{nid} on card is '{name} ({pron})' but registry says '{reg[nid]['name']} ({reg[nid]['pronouns']})'")
    level = int(fm.get("party_level", 0) or 0)
    for h, body in sealed.items():
        if h.startswith("FIGHT_"):
            m = re.search(r"^fight: (\{.*\})\s*$", body, re.M)
            if not m:
                errs.append(f"{h}: no machine-readable fight line")
                continue
            fight = json.loads(m.group(1))
            b = fight_budget(fight, level, party_size)
            t_ = b["thresholds"]
            if not b["ok"]:
                if b["wanted"] == "deadly" and b["adjusted_xp"] > t_["deadly"] * DEADLY_CEILING:
                    errs.append(f"{h}: adjusted XP {b['adjusted_xp']:g} is above the Deadly ceiling "
                                f"({t_['deadly'] * DEADLY_CEILING:g} = 1.3 x Deadly {t_['deadly']}); too strong to stay winnable. Cut foes or stage them")
                else:
                    errs.append(f"{h}: adjusted XP {b['adjusted_xp']:g} is {b['band']}, card wants {b['wanted']} "
                                f"(thresholds {b['thresholds']})")
            if tier:
                from difficulty import allowed, is_set_piece
                ok_bands = allowed(tier, fight)
                if b["band"] not in ok_bands:
                    kind = "set piece" if is_set_piece(fight) else "regular fight"
                    errs.append(f"{h}: {b['band']} ({b['adjusted_xp']:g} XP) does not fit difficulty '{tier}': a {kind} must be "
                                f"{' or '.join(ok_bands)}")
                for label, rx in (("Clever-play levers", r"^Clever-play levers[^:\n]*:\s*\S"), ("Winnable path", r"^Winnable path:\s*\S")):
                    if not re.search(rx, body, re.M):
                        errs.append(f"{h}: no '{label}:' line (0.2.6: every sealed fight lists its clever-play levers and a winnable path)")
    return errs


def card_paths(root, card):
    P = paths(root)
    return P["cards"] / f"card_{card}.md", P["sealed"] / f"card_{card}.md"


def party_size(root):
    st = read_json(paths(root)["state"], None)
    return len(st["party"]) if st else 4


# 0.2.4 (player request): fights per card scale from the interview's story_fight_ratio.
RATIO_FIGHTS = {"story-heavy": (1, 1), "balanced": (1, 2), "fight-heavy": (2, 3)}


def ratio_bucket(text):
    """0.2.6: natural wording too ('story mode', 'half and half', 'lots of fights', 'combat heavy', '1|2|3'). None = unreadable."""
    s = " ".join(str(text or "").lower().replace("’", "'").split())
    if s in ("1", "2", "3"):
        return {"1": "story-heavy", "2": "balanced", "3": "fight-heavy"}[s]
    if s in RATIO_FIGHTS:
        return s
    # a negated fight word ("not too fight heavy", "no combat heavy") must not pick fight-heavy
    s2 = re.sub(r"\b(not|no|never|without|less)\b(?: too| so| very)? (fight|combat|battle)[- ]?(heavy|focused)?", " ", s)
    story_rx = r"story|narrative|roleplay|role-play|rp[- ]heavy|talk|mostly plot|plot[- ]heavy|few(?:er)? (?:fights|battles|combat)|light on (?:fights|combat)"
    story = re.search(story_rx, s2)
    fight = re.search(r"fight|combat|battle|action|smash|hack|kick in doors", re.sub(story_rx, " ", s2))
    even = re.search(r"even|balance|half|50|mix|both|equal|split|some of each|middle", s2)
    if even and not re.search(r"(fight|combat|battle|story)[- ]heavy|mostly|lots of", s2):
        return "balanced"
    if story and not fight:
        return "story-heavy"
    if fight and not story:
        return "fight-heavy"
    if story and fight:
        return "balanced" if even else None
    return None


def campaign_ratio(root):
    iv = read_json(paths(root)["builder"] / "interview.json", None)
    if not iv:
        return None
    a = (iv.get("answers") or {}).get("story_fight_ratio")
    if not a:
        return None
    b = ratio_bucket(a["value"])
    if b is None:  # 0.2.6: never switch the check off silently; default visibly
        NOTES.append(f"story_fight_ratio '{a['value']}' is not understood; checking fights per card as 'balanced' (1-2). "
                     "Ask the player (1 story-heavy, 2 even split, 3 fight-heavy) and re-record")
        return "balanced"
    return b


def fight_mix_problems(card_text, sealed_text, ratio, level, size):
    """Number of fights on the card vs the ratio, and (2+ fights) not all at the top band."""
    if ratio not in RATIO_FIGHTS:
        return []
    lo, hi = RATIO_FIGHTS[ratio]
    fights = []
    for h, body in sealed_sections(sealed_text).items():
        if h.startswith("FIGHT_"):
            m = re.search(r"^fight: (\{.*\})\s*$", body, re.M)
            fights.append((h, json.loads(m.group(1)) if m else {}))
    listed = len(set(re.findall(r"lookup gm (FIGHT_[A-Z0-9_]+)", card_text)))
    n = max(len(fights), listed)
    probs = []
    want = f"{lo}" if lo == hi else f"{lo}-{hi}"
    if not lo <= n <= hi:
        probs.append(f"fights per card: {n} fight(s) on this card, but story_fight_ratio '{ratio}' wants {want}")
    if n >= 2:
        bands = []
        for h, f in fights:
            if f.get("monsters"):
                bands.append(fight_budget(f, level, size)["band"])
        if bands and all(b == "deadly" for b in bands):
            probs.append("fights per card: every fight is Deadly; vary the bands (for example one Medium or Hard, one Deadly set piece)")
    return probs


def validate(root, card):
    NOTES.clear()
    c, s = card_paths(root, card)
    canon = read_json(paths(root)["canon"] / "npc_registry.json", {"npcs": []})
    sealed_text = s.read_text(encoding="utf-8") if s.exists() else ""
    from difficulty import get_tier
    errs = validate_card(c.read_text(encoding="utf-8"), sealed_text, canon, party_size(root), get_tier(root))
    # Cards written before 0.2.4 have no Party goal section (the live legacy-test-01 cards, left as they are).
    # For those, the Party goal requirement and the fights-per-card rule are reported as NOTEs, not PROBLEMS.
    lc = read_json(paths(root)["lifecycle"], None) or {}
    legacy = lc.get("campaign_id") in PRE_024_CAMPAIGNS or (front_matter(c.read_text(encoding="utf-8")) or {}).get("pre_024") == "true"
    if legacy:
        errs = [e for e in errs if e != "missing section: Party goal (player-safe)"]
        NOTES.append("missing section: Party goal (player-safe) (card written before 0.2.4; the opening hook is not scored)")
    ratio = campaign_ratio(root)
    if ratio and legacy:
        fm = front_matter(c.read_text(encoding="utf-8")) or {}
        NOTES.extend(fight_mix_problems(c.read_text(encoding="utf-8"), sealed_text, ratio, int(fm.get("party_level", 1) or 1),
                                        party_size(root)))
        ratio = None
    if ratio:
        fm = front_matter(c.read_text(encoding="utf-8")) or {}
        errs += fight_mix_problems(c.read_text(encoding="utf-8"), sealed_text, ratio, int(fm.get("party_level", 1) or 1),
                                   party_size(root))
    return errs


def tier_mix_problems(root):
    """0.2.6 tolerance check across every installed card: at least half of the regular fights sit in the tier's main band."""
    from difficulty import get_tier, TIERS, is_set_piece
    tier = get_tier(root)
    if not tier:
        return []
    P = paths(root)
    size = party_size(root)
    regular = []
    for s in sorted(P["sealed"].glob("card_*.md")):
        c = P["cards"] / s.name
        level = int((front_matter(c.read_text(encoding="utf-8")) or {}).get("party_level", 1) or 1) if c.exists() else 1
        for h, body in sealed_sections(s.read_text(encoding="utf-8")).items():
            m = re.search(r"^fight: (\{.*\})\s*$", body, re.M)
            if h.startswith("FIGHT_") and m:
                f = json.loads(m.group(1))
                if not is_set_piece(f):
                    regular.append((h, fight_budget(f, level, size)["band"]))
    if not regular:
        return []
    main = TIERS[tier]["main"]
    n = sum(1 for _, b in regular if b in main)
    if n * 2 < len(regular):
        return [f"campaign: difficulty '{tier}' wants at least half of the regular fights at {' or '.join(main)}; "
                f"only {n} of {len(regular)} are ({', '.join(f'{h}={b}' for h, b in regular)})"]
    return []


def source_cards(src, level=None, only=None):
    """(cards, sealed) source files to install: the base cards, with any card written for `level` (src/'level N'/...) replacing its
    base version. `only` limits to those card numbers."""
    src = Path(src)
    cards = {f.name: f for f in sorted((src / "cards").glob("card_*.md"))}
    sealed = {f.name: f for f in sorted((src / "sealed").glob("card_*.md"))}
    if level:
        lv = src / f"level{level}"
        for kind, dst in (("cards", cards), ("sealed", sealed)):
            for f in sorted((lv / kind).glob("card_*.md")) if (lv / kind).is_dir() else []:
                dst[f.name] = f
    if only:
        keep = {f"card_{int(c):02d}.md" for c in only}
        cards = {k: v for k, v in cards.items() if k in keep}
        sealed = {k: v for k, v in sealed.items() if k in keep}
        missing = keep - set(cards)
        if missing:
            raise SystemExit(f"ERROR: the source has no card(s) {sorted(missing)}")
    return cards, sealed


def install(root, src, level=None, only=None):
    src = Path(src)
    P = ensure_layout(root)
    cards, sealed = source_cards(src, level, only)
    # never lose a card: anything this install would overwrite is first copied to archive/install_replaced_<time>/
    olds = [P["cards"] / n for n in cards if (P["cards"] / n).exists()] + [P["sealed"] / n for n in sealed if (P["sealed"] / n).exists()]
    if not only:
        olds += [f for f in (P["builder"] / "plan.md",) if f.exists()]
    if olds:
        from datetime import datetime
        ar = P["archive"] / f"install_replaced_{datetime.now():%Y%m%d-%H%M%S}"
        n = 1
        while ar.exists():
            n += 1; ar = P["archive"] / f"install_replaced_{datetime.now():%Y%m%d-%H%M%S}_{n}"
        ar.mkdir(parents=True, exist_ok=True)
        for f in olds:
            shutil.copyfile(f, ar / f"{f.parent.name}_{f.name}")
    if not only:
        shutil.copyfile(src / "plan.md", P["builder"] / "plan.md")
    for n, f in cards.items():
        shutil.copyfile(f, P["cards"] / n)
    for n, f in sealed.items():
        shutil.copyfile(f, P["sealed"] / n)
    canon = json.loads((src / "npc_registry.json").read_text(encoding="utf-8"))
    from name_check import check_name  # noqa
    names = [n["name"] for n in canon["npcs"]]
    pty = json.loads((src / "party.json").read_text(encoding="utf-8")) if (src / "party.json").exists() else {"party": []}
    pnames = [c["name"] for c in pty["party"]]
    lore = read_json(P["shared"] / "lore.json")  # a campaign set in an earlier world: new names must stay distinct from its names
    if lore:
        pnames += [n["name"] for n in lore.get("names", []) if n.get("name")]
    problems = []
    for i, n in enumerate(names):
        problems += check_name(n, names[:i] + pnames)
    if problems:
        raise SystemExit("ERROR: canon names refused: " + "; ".join(problems))
    if not only:  # a card-only install never rewrites the canon registry
        atomic_write_json(P["canon"] / "npc_registry.json", canon)
    if not P["map_times"].exists():
        shutil.copyfile(src / "map_times.md", P["map_times"])
    results = {}
    for f in sorted(P["cards"].glob("card_*.md")):
        card = f.stem.split("_")[1]
        results[card] = validate(root, card)
    mix = tier_mix_problems(root)
    if mix:
        results["campaign"] = mix
    return results


def sync_shared_registry(root, upto_card):
    """DM-visible registry: NPCs referenced by cards 01..upto_card, never the 'secret' field.
    Runtime fields (stance, location, alive) already in the shared registry are kept."""
    P = paths(root)
    canon = read_json(P["canon"] / "npc_registry.json", {"npcs": []})
    shared = read_json(P["npc_shared"], {"npcs": []})
    have = {n["id"]: n for n in shared["npcs"]}
    wanted = set()
    for i in range(1, int(upto_card) + 1):
        f = P["cards"] / f"card_{i:02d}.md"
        if f.exists():
            wanted |= set(re.findall(r"NPC-\d+", f.read_text(encoding="utf-8")))
    for n in canon["npcs"]:
        if n["id"] in wanted and n["id"] not in have:
            shared["npcs"].append({k: v for k, v in n.items() if k != "secret"})
    atomic_write_json(P["npc_shared"], shared)
    return [n["id"] for n in shared["npcs"]]


def revise(root, card, handoff_path):
    c, _ = card_paths(root, card)
    h = read_json(handoff_path)
    text = c.read_text(encoding="utf-8")
    loc = h["location"]
    start = f"Starts Day {loc['day']}, {loc['time']}, at {loc['place']} ({loc['region']})."
    tp = loc.get("travel_position")
    if tp:
        start += f" On the road {tp['route']}: {tp['hours_total'] - tp['hours_elapsed']:g} h of {tp['hours_total']:g} h left {tp['mode']}."
    new = re.sub(r"(## Start \(player-safe\)\n)Day/time/place come from state\.json\.", rf"\1{start}", text)
    if new == text:
        new = re.sub(r"(## Start \(player-safe\)\n)Starts Day [^\n]*?\.(?: On the road[^\n]*?\.)?", rf"\1{start}", text)
    new = re.sub(r'^status: \w+', "status: revised", new, flags=re.M)
    atomic_write_text(c, new)
    note = [f"# Change note card {card} (from handoff {h['card']}, {now_iso(root)})",
            f"- Start set to: {start}"]
    note += [f"- Deviation to honor: {d}" for d in h.get("deviations_from_card", [])]
    note += [f"- Player decision to honor: {d['text']}" for d in h.get("player_decisions", [])]
    note += [f"- Ruling carried forward: {r['text']}" for r in h.get("rulings", [])]
    note += [f"- NPC stance now: {n['name']} = {n['stance']}" for n in h.get("npcs_met", [])]
    note.append("- Fights re-checked against the party's actual level by `plan_cards.py validate`.")
    atomic_write_text(paths(root)["qa"] / f"change_{card}.md", "\n".join(note) + "\n")
    return validate(root, card)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("install"); i.add_argument("--source", required=True)
    i.add_argument("--level", type=int, help="use the cards written for this start level where the source has them")
    i.add_argument("--cards", default="", help="comma-separated card numbers to install (default: all)")
    v = sub.add_parser("validate"); v.add_argument("--card", required=True)
    r = sub.add_parser("revise"); r.add_argument("--card", required=True); r.add_argument("--handoff", required=True)
    b = sub.add_parser("budget"); b.add_argument("--card", required=True)
    sub.add_parser("tier-check")
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    if a.cmd == "install":
        res = install(root, a.source, a.level, [c for c in a.cards.split(",") if c.strip()] or None)
        bad = {k: v for k, v in res.items() if v}
        for k, v in res.items():
            print(f"card {k}: {'OK' if not v else 'PROBLEMS: ' + '; '.join(v)}")
        return 1 if bad else 0
    if a.cmd == "tier-check":
        from difficulty import get_tier
        probs = tier_mix_problems(root)
        print("\n".join(probs) if probs else f"difficulty mix OK ({get_tier(root) or 'no tier: campaign made before 0.2.6'})")
        return 1 if probs else 0
    if a.cmd == "budget":
        c, s = card_paths(root, a.card)
        fm = front_matter(c.read_text(encoding="utf-8"))
        for h, body in sealed_sections(s.read_text(encoding="utf-8")).items():
            m = re.search(r"^fight: (\{.*\})\s*$", body, re.M)
            if m:
                print(h, json.dumps(fight_budget(json.loads(m.group(1)), int(fm["party_level"]), party_size(root))))
        return 0
    NOTES.clear()
    errs = validate(root, a.card) if a.cmd == "validate" else revise(root, a.card, a.handoff)
    note = ("\nNOTES (not blocking):\n  " + "\n  ".join(NOTES)) if NOTES and a.cmd == "validate" else ""
    if errs:
        print("PROBLEMS:\n  " + "\n  ".join(errs) + note); return 1
    print(f"card {a.card} OK" + note); return 0


if __name__ == "__main__":
    sys.exit(main())
