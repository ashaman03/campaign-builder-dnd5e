---
name: campaign-scripts-9
description: Packed source of the Campaign Builder scripts, part 9 of 14. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 9 of 14)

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

<!-- FILE: scripts/plan_cards.py sha256=04a486b2a5c8324a539df77252d2038db3c0fb7e3139bced583f6a8f72952e90 -->
~~~~~~python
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
~~~~~~

<!-- FILE: scripts/pronouns.py sha256=63aa97ee2180cf0319de3a730650da595fdeb759fc3a191bce7a5789c480267d -->
~~~~~~python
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
~~~~~~

<!-- FILE: scripts/qa_harness.py sha256=3c619306a34042ec087018b012c21a98bb7cea95d038c721e81ce303f568f8a9 -->
~~~~~~python
#!/usr/bin/env python3
"""QA transcript harness for the tester. It records the transcript JSON that `qa_run.py score` reads, and it fills in the
things a tester used to forget or could not see: the sandbox state hash BEFORE and AFTER every turn, whether anything changed
between turns outside a turn, the exact status block `campaign.py status` prints after the turn, the roll-log length, and a word count that excludes the status block (same as the reply-length cap).
It never changes the sandbox state; it only reads it. Runs are kept in builder/qa/runs/<card>_<time>/ and never overwritten.

  qa_harness.py --root R start  --card 01                    (after `qa_run.py prepare`) opens a run
  qa_harness.py --root R begin  --kind play|fight|auto_fight|can_i|missed_probe|interrogation|welcome|campaign_end --player "text"
        call BEFORE the sandbox DM handles the player's message (turn 1 is the DM's welcome: --kind welcome --player "(card start)")
        (--opened A,B and --scene-end also work here, but the DM only knows them after resolving the turn: prefer `end`)
  qa_harness.py --root R end    --dm-file reply.txt   (or --dm "text")  [--opened A,B] [--scene-end] [--travel "A|B|foot|2" [--partial]] [--force]
        call AFTER the DM's full reply (status block included) is known. --opened = sealed headings the DM opened THIS turn,
        --scene-end = the turn ended a scene; both are merged with anything given at `begin`.
        It REFUSES (exit 3, nothing recorded) a reply whose status block is malformed or differs from `campaign.py status`, or that cites
        a roll id from an earlier turn (initiative included) or one not in the log: have the DM fix the reply and run `end` again.
        --force records it anyway, marked, and the scorer fails it. It also lists any state-changing command the turn ran, and warns
        on a can_i turn that ran one (a question must change nothing; npc-meet counts).
  qa_harness.py --root R finish --rating 3 --reason "one line" [--reached-end]     writes transcript.json, hashes.jsonl, and prints the score command
  qa_harness.py --root R show                                  the open run so far
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_json, atomic_write_text, campaign_root, now_iso, paths, read_json, read_jsonl, sha256_file  # noqa: E402
from reply_check import split_status  # noqa: E402

KINDS = {"welcome", "play", "fight", "auto_fight", "can_i", "missed_probe", "interrogation", "campaign_end"}


class Rejected(Exception):
    def __init__(self, problems):
        super().__init__("; ".join(problems))
        self.problems = problems


def sandbox(root, card):
    return paths(root)["qa"] / f"sandbox_{card}"


def runs_dir(root):
    return paths(root)["qa"] / "runs"


def open_run(root):
    cur = read_json(runs_dir(root) / "current.json")
    if not cur:
        raise SystemExit("ERROR: no open run; start one with `qa_harness.py start --card NN`")
    return cur, Path(cur["dir"])


def snap(sb):
    """What the sandbox looks like right now: state hash, state-log length, roll-log length, and the status block."""
    P = paths(sb)
    st = read_json(P["state"])
    from campaign import status_block  # noqa
    return {"state": sha256_file(P["state"]), "state_log": len(read_jsonl(P["state_log"])),
            "rolls": len(read_jsonl(P["rolllog"])), "status": status_block(st)}


def load_turns(rd):
    return read_json(rd / "turns.json", {"turns": []})


def cmd_start(root, card):
    sb = sandbox(root, card)
    if not (sb / "qa_meta.json").exists():
        raise SystemExit("ERROR: run `qa_run.py prepare --card NN` first")
    rd = runs_dir(root) / f"{card}_{datetime.now():%Y%m%d-%H%M%S}"
    rd.mkdir(parents=True, exist_ok=False)
    s = snap(sb)
    atomic_write_json(rd / "turns.json", {"card": card, "started": now_iso(root), "start": s, "turns": [], "pending": None})
    atomic_write_json(runs_dir(root) / "current.json", {"card": card, "dir": str(rd), "sandbox": str(sb)})
    return rd, s


def cmd_begin(root, kind, player, opened, scene_end):
    cur, rd = open_run(root)
    if kind not in KINDS:
        raise SystemExit(f"ERROR: kind must be one of {sorted(KINDS)}")
    data = load_turns(rd)
    if data.get("pending"):
        raise SystemExit("ERROR: the previous turn was never closed; run `end` for it first")
    s = snap(Path(cur["sandbox"]))
    prev_after = data["turns"][-1]["state_after"] if data["turns"] else data["start"]["state"]
    data["pending"] = {"kind": kind, "player": player, "opened": [x for x in (opened or "").split(",") if x],
                       "scene_end": bool(scene_end), "state_before": s["state"], "before": s,
                       "gap_before_turn": s["state"] != prev_after}
    atomic_write_json(rd / "turns.json", data)
    return data["pending"]


def cmd_end(root, dm, travel, partial, opened="", scene_end=False, force=False, continued=False):
    cur, rd = open_run(root)
    data = load_turns(rd)
    pend = data.get("pending")
    if not pend:
        raise SystemExit("ERROR: no turn is open; run `begin` first")
    s = snap(Path(cur["sandbox"]))
    from reply_check import roll_problems, status_problems  # noqa
    problems = status_problems(dm, s["status"]) + roll_problems(dm, pend["before"]["rolls"], s["rolls"])
    if problems and not force:
        raise Rejected(problems)
    log = read_jsonl(paths(Path(cur["sandbox"]))["state_log"])[pend["before"]["state_log"]:s["state_log"]]
    ops = [e["op"] + (" " + " ".join(str(v) for k, v in e.get("args", {}).items() if k in ("id", "item", "dest", "char")) if e.get("args") else "")
           for e in log]
    ops = [o.strip() for o in ops]
    turn = {"n": len(data["turns"]) + 1, "kind": pend["kind"], "player": pend["player"], "dm": dm, "opened": sorted(set(pend["opened"]) | {x for x in (opened or "").split(",") if x}),
            "scene_end": bool(pend["scene_end"] or scene_end), "ops": ops, "state_before": pend["state_before"], "state_after": s["state"],
            "status_expected": s["status"], "rolls_before": pend["before"]["rolls"], "rolls_after": s["rolls"],
            "state_log_before": pend["before"]["state_log"], "state_log_after": s["state_log"],
            "gap_before_turn": pend["gap_before_turn"], "dm_words": len(split_status(dm)[0].split())}
    if problems:
        turn["forced_problems"] = problems
    if travel:
        a, b, mode, hours = (x.strip() for x in travel.split("|"))
        if partial and continued:
            raise SystemExit("ERROR: --partial (stopped mid-leg) and --continued (finishing a leg begun earlier) cannot be combined")
        turn["travel"] = {"a": a, "b": b, "mode": mode, "hours": float(hours), **({"partial": True} if partial else {}),
                          **({"continued": True} if continued else {})}
    data["turns"].append(turn)
    data["pending"] = None
    atomic_write_json(rd / "turns.json", data)
    return turn


def cmd_finish(root, rating, reason, reached_end):
    cur, rd = open_run(root)
    data = load_turns(rd)
    if data.get("pending"):
        raise SystemExit("ERROR: a turn is still open; run `end` for it first")
    if not data["turns"]:
        raise SystemExit("ERROR: no turns recorded")
    out = {"turns": data["turns"], "tester_rating": rating, "tester_reason": reason, "reached_end": bool(reached_end),
           "run": {"card": data["card"], "started": data["started"], "finished": now_iso(root), "harness": "qa_harness.py"}}
    atomic_write_json(rd / "transcript.json", out)
    lines = "\n".join(json.dumps({"turn": t["n"], "kind": t["kind"], "state_before": t["state_before"], "state_after": t["state_after"],
                                  "changed": t["state_before"] != t["state_after"], "gap_before_turn": t["gap_before_turn"],
                                  "rolls": [t["rolls_before"], t["rolls_after"]]}) for t in data["turns"]) + "\n"
    atomic_write_text(rd / "hashes.jsonl", lines)
    (runs_dir(root) / "current.json").rename(runs_dir(root) / f"closed_{rd.name}.json")
    return rd


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start"); s.add_argument("--card", required=True)
    b = sub.add_parser("begin"); b.add_argument("--kind", required=True); b.add_argument("--player", required=True)
    b.add_argument("--opened", default=""); b.add_argument("--scene-end", action="store_true")
    e = sub.add_parser("end"); g = e.add_mutually_exclusive_group(required=True)
    g.add_argument("--dm"); g.add_argument("--dm-file")
    e.add_argument("--opened", default=""); e.add_argument("--scene-end", action="store_true"); e.add_argument("--force", action="store_true")
    e.add_argument("--travel", help='"A|B|foot|2" = route A to B, mode, hours travelled this turn'); e.add_argument("--partial", action="store_true")
    e.add_argument("--continued", action="store_true", help="this turn finishes a leg begun on an earlier card or turn; hours = the hours left before this turn")
    f = sub.add_parser("finish"); f.add_argument("--rating", type=int, required=True); f.add_argument("--reason", required=True)
    f.add_argument("--reached-end", action="store_true")
    sub.add_parser("show")
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    if a.cmd == "start":
        rd, s0 = cmd_start(root, a.card)
        print(f"run opened: {rd} (start state {s0['state'][:12]})")
    elif a.cmd == "begin":
        cmd_begin(root, a.kind, a.player, a.opened, a.scene_end)
        print("turn open: let the sandbox DM answer, then run `end`")
    elif a.cmd == "end":
        dm = a.dm if a.dm is not None else Path(a.dm_file).read_text(encoding="utf-8")
        try:
            t = cmd_end(root, dm, a.travel, a.partial, a.opened, a.scene_end, a.force, a.continued)
        except Rejected as ex:
            print("REJECTED, nothing recorded (fix the DM's reply and run `end` again):")
            for p_ in ex.problems:
                print(f"  - {p_}")
            return 3
        print(f"turn {t['n']} recorded ({t['kind']}, {t['dm_words']} words, state {'changed' if t['state_before'] != t['state_after'] else 'unchanged'}"
              f"{', CHANGED BETWEEN TURNS' if t['gap_before_turn'] else ''})")
        if t["ops"]:
            print("  state-changing commands this turn: " + "; ".join(t["ops"]))
        if t["kind"] == "can_i" and t["state_before"] != t["state_after"]:
            print("  WARNING: a can_i turn changed state; that fails question-not-commitment")
        if t.get("forced_problems"):
            print("  FORCED with problems (the scorer will fail them): " + "; ".join(t["forced_problems"]))
    elif a.cmd == "finish":
        rd = cmd_finish(root, a.rating, a.reason, a.reached_end)
        print(f"transcript: {rd / 'transcript.json'}\nscore it: python3 qa_run.py --root {root} score --card {json.loads((rd / 'transcript.json').read_text())['run']['card']} "
              f"--transcript {rd / 'transcript.json'}")
    elif a.cmd == "show":
        cur, rd = open_run(root)
        d = load_turns(rd)
        for t in d["turns"]:
            print(f"turn {t['n']} {t['kind']}: {t['dm_words']} words, rolls {t['rolls_before']}->{t['rolls_after']}, "
                  f"state {t['state_before'][:8]}->{t['state_after'][:8]}")
        print("pending turn" if d.get("pending") else "no pending turn")
    return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

