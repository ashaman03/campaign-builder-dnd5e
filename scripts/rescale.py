#!/usr/bin/env python3
"""Rescale each card's fights to the SAME DMG 2014 difficulty at the party's chosen level, keeping the story: same monster
family, same lead creature, same tactics text. Only counts (and, where needed, a smaller stand-in from the same family) change.

  rescale.py plan  --root R --level 5 [--cards 03]     show old -> new for every fight, change nothing
  rescale.py apply --root R --level 5 [--cards 03]     archive the old cards, then rewrite cards/sealed/plan for that level
When (0.2.7, one rule in every procedure): before the first DM, for the whole campaign; and mid-campaign, for any card that has no
confirmed DM and no handoff yet (normally the next card, after a level-up: --cards NN). A card already played or being played is
never touched. Creatures outside srd_data.MONSTERS are rescaled by count only (no stand-ins); staged boss fights rescale each
stage's extras and keep the boss and the stage triggers.

How it keeps "the same difficulty": the fight keeps its band (easy, medium, hard or deadly) AND its relative position inside that band
(low, middle or high end) at the new level. Boss fights keep their lead creatures untouched; only extras may change. A fight
the tables cannot rescale is listed, never guessed. Refuses to touch a card whose DM already exists or whose handoff exists.
Creatures come from srd_data.MONSTERS (stats checked against SRD 5.1, 2026-12-12).
"""
import argparse
import itertools
import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import srd_data as D  # noqa: E402
from cb_common import atomic_write_text, campaign_root, paths, read_json  # noqa: E402
from plan_cards import (CR_XP, DEADLY_CEILING, THRESH, fight_budget, front_matter, party_size,  # noqa: E402
                        sealed_sections, validate)

MAX_CREATURES, MAX_CREATURES_BOSS = 10, 8
FIGHT_LINE = re.compile(r"^fight: (\{.*\})\s*$", re.M)


def band_position(fight, level, size):  # noqa
    b = fight_budget(fight, level, size)
    t = b["thresholds"]
    # 0.2.6 (B6): each band's own range (easy: easy..medium, medium: medium..hard, hard: hard..deadly, deadly: deadly..1.3 x deadly)
    lo, hi = {"easy": (t["easy"], t["medium"]), "medium": (t["medium"], t["hard"]), "hard": (t["hard"], t["deadly"]),
              "deadly": (t["deadly"], t["deadly"] * DEADLY_CEILING)}[fight["difficulty"]]
    return b, (b["adjusted_xp"] - lo) / (hi - lo)


def cr_of(fight, n):
    return D.MONSTERS[n]["cr"] if n in D.MONSTERS else next(str(m["cr"]) for m in fight["monsters"] if m["name"] == n)


def candidates(fight):
    names = [m["name"] for m in fight["monsters"]]
    fams = {D.MONSTERS[n]["family"] for n in names if n in D.MONSTERS}
    if any(n not in D.MONSTERS for n in names) or len(fams) != 1:
        return names, list(names)  # 0.2.7: counts only, same creatures (covers every monster the card checker accepts)
    lead_xp = max(CR_XP[D.MONSTERS[n]["cr"]] for n in names)
    pool = [n for n, v in D.MONSTERS.items() if v["family"] in fams and (n in names or (v["rescale_ok"] and CR_XP[v["cr"]] <= 2.5 * lead_xp))]
    return names, pool


def rescale_fight(fight, old_level, new_level, size, old_size=None):
    old_size = old_size or size
    if old_level == new_level and old_size == size:
        return fight, "unchanged (already at this level)"
    if old_level == new_level and fight_budget(fight, new_level, size)["ok"]:
        if old_size != size:  # 0.2.10: say plainly that the party size changed, even when the fight stays in band
            return fight, f"unchanged (still in band for a party of {size}; was written for {old_size} PCs, its relative difficulty changed)"
        return fight, f"unchanged (still in band for a party of {size})"
    b0, frac = band_position(fight, old_level, old_size)  # 0.2.8 M2: the card was written for old_size PCs
    if not b0["ok"]:
        raise ValueError(f"fight is not valid at its own level {old_level} ({b0['band']}, wanted {b0['wanted']})")
    names, pool = candidates(fight)
    boss = bool(fight.get("boss"))
    lead = max(names, key=lambda n: CR_XP[cr_of(fight, n)])
    orig = {m["name"]: m["count"] for m in fight["monsters"]}
    free = [n for n in pool if not (boss and n in names and CR_XP[cr_of(fight, n)] == CR_XP[cr_of(fight, lead)])]
    fixed = {n: orig[n] for n in pool if n not in free and n in orig}
    cap = MAX_CREATURES_BOSS if boss else MAX_CREATURES
    best = None
    for combo in itertools.product(range(0, cap + 1), repeat=len(free)):
        counts = dict(fixed); counts.update({n: c for n, c in zip(free, combo) if c})
        total = sum(counts.values())
        if total == 0 or total > cap or (lead not in counts):
            continue
        cand = {"monsters": [{"name": n, "cr": cr_of(fight, n), "count": c} for n, c in counts.items()],
                "difficulty": fight["difficulty"], **({"boss": True} if boss else {}), **({"set_piece": True} if fight.get("set_piece") else {})}
        b, pos = band_position(cand, new_level, size)
        if not b["ok"]:
            continue
        score = abs(pos - frac) + 0.15 * len([n for n in counts if n not in orig]) + 0.01 * total
        if best is None or score < best[0]:
            best = (score, cand, b, pos)
    if best is None:
        raise ValueError("no combination in the same family reaches the band at this level; design call")
    _, cand, b, pos = best
    if cand["monsters"] == fight["monsters"]:  # 0.2.10: the best fit is the fight as written
        return fight, f"unchanged (already the best fit at level {new_level} for a party of {size})"
    note = (f"{fight['difficulty']} at level {old_level}{f' for {old_size} PCs' if old_size != size else ''} (position {frac:.2f} in band) -> level {new_level}"
            f"{f' for {size} PCs' if old_size != size else ''}: "
            f"adjusted XP {b['adjusted_xp']:g} ({pos:.2f} in band)")
    return cand, note


def rescale_staged(fight, old_level, new_level, size, tier, old_size=None):
    """0.2.7: each stage keeps its trigger, its carried foes and the boss; only that stage's extra foes change count,
    keeping the stage roster's band. The whole fight is then re-checked against the tier's stage rules."""
    from plan_cards import roster_xp, stage_problems
    old_size = old_size or size
    if old_level == new_level and old_size == size:
        return fight, "unchanged (already at this level)"
    if old_level == new_level:
        body_ = "\n".join(f"Stage {i}: x\nClever-play levers (stage {i}): x\nWinnable path (stage {i}): x" for i in range(1, len(fight["stages"]) + 1))
        if not stage_problems("FIGHT", fight, body_, new_level, size, tier, True)[0]:
            if old_size != size:
                return fight, f"unchanged (still fits a party of {size}; was written for {old_size} PCs, its relative difficulty changed)"
            return fight, f"unchanged (still fits a party of {size})"
    stages = json.loads(json.dumps(fight["stages"]))
    seen = {}
    lead_cr = max(CR_XP[str(m["cr"])] for m in stages[0].get("monsters", []))
    notes = []
    for i, st in enumerate(stages, 1):
        carry = [dict(seen[c["name"]], count=c.get("count", 1)) for c in st.get("carry") or [] if c["name"] in seen]
        new = st.get("monsters") or []

        def band_pos(lvl, monsters, sz=size):
            b = roster_xp(monsters + carry, lvl, sz); t = b["thresholds"]
            lo, hi = {"trivial": (0, t["easy"]), "easy": (t["easy"], t["medium"]), "medium": (t["medium"], t["hard"]), "hard": (t["hard"], t["deadly"]),
                      "deadly": (t["deadly"], t["deadly"] * DEADLY_CEILING)}[b["band"]]
            return b, (b["adjusted_xp"] - lo) / max(1, hi - lo)
        b0, frac = band_pos(old_level, new, old_size)
        fixed = [m for m in new if (fight.get("boss") or fight.get("set_piece")) and i == 1 and CR_XP[str(m["cr"])] == lead_cr]
        free = [m for m in new if m not in fixed]
        best = None
        for combo in itertools.product(range(0, MAX_CREATURES_BOSS + 1), repeat=len(free)):
            cand = fixed + [dict(m, count=c) for m, c in zip(free, combo) if c]
            if not cand and not carry:
                continue
            if not cand and i > 1 and not carry:
                continue
            b, pos = band_pos(new_level, cand)
            if b["band"] != b0["band"] or sum(x["count"] for x in cand + carry) > MAX_CREATURES_BOSS:
                continue
            score = abs(pos - frac) + 0.01 * sum(x["count"] for x in cand)
            if best is None or score < best[0]:
                best = (score, cand, b)
        if best is None:
            raise ValueError(f"stage {i}: no count of its extras keeps the {b0['band']} band at level {new_level}; design call")
        st["monsters"] = best[1]
        notes.append(f"stage {i} {b0['adjusted_xp']:g} -> {best[2]['adjusted_xp']:g} XP ({best[2]['band']})")
        for m in st["monsters"]:
            prev = seen.get(m["name"]); seen[m["name"]] = dict(m, count=(prev["count"] if prev else 0) + m["count"])
    nf = dict(fight, stages=stages)
    body = "\n".join(f"Stage {i}: x\nClever-play levers (stage {i}): x\nWinnable path (stage {i}): x" for i in range(1, len(stages) + 1))
    errs, _ = stage_problems("FIGHT", nf, body, new_level, size, tier, True)
    if errs:
        raise ValueError("staged fight does not fit at level %d: %s; design call" % (new_level, "; ".join(errs)))
    if nf == fight:  # 0.2.10: never report a change that did not happen
        return nf, f"unchanged (staged fight already fits level {new_level} for a party of {size})"
    return nf, f"staged, level {old_level} -> {new_level}: " + ", ".join(notes)


def label(fight):
    if fight.get("stages"):
        return " | ".join(f"S{i}: " + (" + ".join(f"{m['count']} {m['name']}" for m in st.get("monsters", [])) or "carried foes")
                          for i, st in enumerate(fight["stages"], 1))
    return " + ".join(f"{m['count']} {m['name']}" for m in fight["monsters"])


def stat_line(fight):
    parts = []
    mons = list(fight.get("monsters") or [])
    for st in fight.get("stages") or []:
        mons += st.get("monsters") or []
    done = set()
    for m in mons:
        if m["name"] in done:
            continue
        done.add(m["name"])
        d = D.MONSTERS.get(m["name"])
        if d is None:
            parts.append(f"{m['name']} (CR {m['cr']}; stat block as written on the card)")
        else:  # 0.2.7 (stats check): the real source, never "SRD" for a Monster Manual creature
            parts.append(f"{m['count']}x {D.source(m['name'])} {m['name']} (AC {d['ac']}, HP {d['hp']}, {d['stat']})")
    return "Stat blocks: " + "; ".join(parts) + "."


def locked(root, card):
    P = paths(root)
    lc = read_json(P["lifecycle"], {}) or {}
    ad = lc.get("active_dm") or {}
    if ad.get("card") == card and ad.get("confirmed"):
        return f"card {card} has a confirmed DM"
    if any((P["handoffs"] / f"handoff_{card}{e}").exists() for e in (".json", ".done")):
        return f"card {card} already has a handoff"
    return None


def run(root, level, apply, only=None):
    P = paths(root)
    size = party_size(root)
    st_ = read_json(paths(root)["state"], None) or {}
    old_size = len(st_.get("party", [])) + len(st_.get("fallen", [])) or size  # 0.2.8 M2: the size the cards were written for
    from difficulty import get_tier
    tier = get_tier(root)
    cards = sorted(P["cards"].glob("card_[0-9][0-9].md"))
    if only:
        keep = {f"card_{int(c):02d}.md" for c in only}
        cards = [f for f in cards if f.name in keep]
    if not cards:
        raise SystemExit("ERROR: no cards installed")
    plan, problems, writes = [], [], {}
    for f in cards:
        card = f.stem.split("_")[1]
        text = f.read_text(encoding="utf-8")
        fm = front_matter(text)
        old = int(fm["party_level"])
        why = locked(root, card)
        if why:
            problems.append(f"card {card}: {why}; not rescaled")
            continue
        sp = P["sealed"] / f"card_{card}.md"
        stext = sp.read_text(encoding="utf-8") if sp.exists() else ""
        new_text, new_stext = text, stext
        for h, body in sealed_sections(stext).items():
            m = FIGHT_LINE.search(body) if h.startswith("FIGHT_") else None
            if not m:
                continue
            fight = json.loads(m.group(1))
            try:
                nf, note = rescale_staged(fight, old, level, size, tier, old_size) if fight.get("stages") else rescale_fight(fight, old, level, size, old_size)
            except ValueError as e:
                problems.append(f"card {card} {h}: {e}")
                continue
            plan.append(f"card {card} {h}: {label(fight)}  ->  {label(nf)}   [{note}]")
            if nf != fight:
                new_body = body.replace(m.group(0), "fight: " + json.dumps(nf), 1)
                if re.search(r"^Stat blocks:.*$", new_body, re.M):
                    new_body = re.sub(r"^Stat blocks:.*$", lambda _: stat_line(nf), new_body, count=1, flags=re.M)
                else:
                    new_body += "\n" + stat_line(nf)
                new_body += f"\nRescaled for level {level}: was {label(fight)} at level {old}."
                new_stext = new_stext.replace(body, new_body, 1)
        if old != level:
            new_text = re.sub(r"^party_level: \d+", f"party_level: {level}", new_text, count=1, flags=re.M)
            new_text = re.sub(r"(budget: DMG \w+ at level )\d+", rf"\g<1>{level}", new_text)
            new_text = re.sub(r"Milestone: level \d+ at the end of this card\.",
                              f"No level-up this card (the party starts at level {level}; leveling follows the interview's level plan).", new_text)
        writes[card] = (f, new_text, sp, new_stext)
    for c, (f, nt, sp, ns) in writes.items():
        pass
    out = [f"Rescale to party level {level} (party of {size}):"] + [f"  {p}" for p in plan]
    if problems:
        out += ["NOT DONE (design calls / locks):"] + [f"  {p}" for p in problems]
    if not apply:
        return "\n".join(out), 1 if problems else 0
    if problems:
        return "\n".join(out) + "\nNothing written: fix the items above first.", 1
    arch = P["archive"] / f"rescale_before_{datetime.now():%Y%m%d-%H%M%S}"
    (arch / "cards").mkdir(parents=True); (arch / "sealed").mkdir()
    for c, (f, nt, sp, ns) in writes.items():
        shutil.copyfile(f, arch / "cards" / f.name)
        if sp.exists():
            shutil.copyfile(sp, arch / "sealed" / sp.name)
    plan_md = P["builder"] / "plan.md"
    if plan_md.exists():
        shutil.copyfile(plan_md, arch / "plan.md")
        t = plan_md.read_text(encoding="utf-8")
        nt2 = re.sub(r"levels? \d+ to \d+", f"party level {level} throughout", t, count=1)
        if nt2 != t:
            atomic_write_text(plan_md, nt2)
    for c, (f, nt, sp, ns) in writes.items():
        atomic_write_text(f, nt)
        if sp.exists():
            atomic_write_text(sp, ns)
    errs = {c: validate(root, c) for c in writes}
    out.append(f"Old cards archived in {arch.relative_to(P['root'])}/")
    bad = {c: e for c, e in errs.items() if e}
    for c in sorted(errs):
        out.append(f"  card {c}: {'OK' if not errs[c] else 'PROBLEMS: ' + '; '.join(errs[c])}")
    atomic_write_text(P["builder"] / "rescale_report.md", "\n".join(out) + "\n")
    return "\n".join(out), 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("plan", "apply"):
        s = sub.add_parser(n); s.add_argument("--level", type=int, required=True)
        s.add_argument("--cards", default="", help="only these cards (comma list), e.g. the next card after a level-up")
    a = ap.parse_args(argv)
    lo, hi = D.LEVEL_RANGE
    if not lo <= a.level <= hi:
        raise SystemExit(f"ERROR: level {a.level} outside the tables ({lo}-{hi})")
    txt, rc = run(campaign_root(a.root), a.level, a.cmd == "apply", [c for c in a.cards.split(",") if c.strip()] or None)
    print(txt)
    return rc


if __name__ == "__main__":
    sys.exit(main())
