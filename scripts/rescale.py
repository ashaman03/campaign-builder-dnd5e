#!/usr/bin/env python3
"""Rescale each card's fights to the SAME DMG 2014 difficulty at the party's chosen level, keeping the story: same monster
family, same lead creature, same tactics text. Only counts (and, where needed, a smaller stand-in from the same family) change.

  rescale.py plan  --root R --level 5      show old -> new for every fight, change nothing
  rescale.py apply --root R --level 5      archive the old cards, then rewrite cards/sealed/plan for that level

How it keeps "the same difficulty": the fight keeps its band (easy, medium, hard or deadly) AND its relative position inside that band
(low, middle or high end) at the new level. Boss fights keep their lead creatures untouched; only extras may change. A fight
the tables cannot rescale is listed, never guessed. Refuses to touch a card whose DM already exists or whose handoff exists.
Creatures come from srd_data.MONSTERS (UNVERIFIED stat numbers: spot-check them).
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


def band_position(fight, level, size):
    b = fight_budget(fight, level, size)
    t = b["thresholds"]
    # 0.2.6 (B6): each band's own range (easy: easy..medium, medium: medium..hard, hard: hard..deadly, deadly: deadly..1.3 x deadly)
    lo, hi = {"easy": (t["easy"], t["medium"]), "medium": (t["medium"], t["hard"]), "hard": (t["hard"], t["deadly"]),
              "deadly": (t["deadly"], t["deadly"] * DEADLY_CEILING)}[fight["difficulty"]]
    return b, (b["adjusted_xp"] - lo) / (hi - lo)


def candidates(fight):
    names = [m["name"] for m in fight["monsters"]]
    for n in names:
        if n not in D.MONSTERS:
            raise ValueError(f"'{n}' is not in the monster table (srd_data.MONSTERS); add it or rescale by hand")
    fams = {D.MONSTERS[n]["family"] for n in names}
    if len(fams) != 1:
        raise ValueError(f"mixed families {sorted(fams)}; rescale by hand")
    lead_xp = max(CR_XP[D.MONSTERS[n]["cr"]] for n in names)
    pool = [n for n, v in D.MONSTERS.items() if v["family"] in fams and (n in names or (v["rescale_ok"] and CR_XP[v["cr"]] <= 2.5 * lead_xp))]
    return names, pool


def rescale_fight(fight, old_level, new_level, size):
    if old_level == new_level:
        return fight, "unchanged (already at this level)"
    b0, frac = band_position(fight, old_level, size)
    if not b0["ok"]:
        raise ValueError(f"fight is not valid at its own level {old_level} ({b0['band']}, wanted {b0['wanted']})")
    names, pool = candidates(fight)
    boss = bool(fight.get("boss"))
    lead = max(names, key=lambda n: CR_XP[D.MONSTERS[n]["cr"]])
    orig = {m["name"]: m["count"] for m in fight["monsters"]}
    free = [n for n in pool if not (boss and n in names and CR_XP[D.MONSTERS[n]["cr"]] == CR_XP[D.MONSTERS[lead]["cr"]])]
    fixed = {n: orig[n] for n in pool if n not in free and n in orig}
    cap = MAX_CREATURES_BOSS if boss else MAX_CREATURES
    best = None
    for combo in itertools.product(range(0, cap + 1), repeat=len(free)):
        counts = dict(fixed); counts.update({n: c for n, c in zip(free, combo) if c})
        total = sum(counts.values())
        if total == 0 or total > cap or (lead not in counts):
            continue
        cand = {"monsters": [{"name": n, "cr": D.MONSTERS[n]["cr"], "count": c} for n, c in counts.items()],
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
    note = (f"{fight['difficulty']} at level {old_level} (position {frac:.2f} in band) -> level {new_level}: "
            f"adjusted XP {b['adjusted_xp']:g} ({pos:.2f} in band)")
    return cand, note


def label(fight):
    return " + ".join(f"{m['count']} {m['name']}" for m in fight["monsters"])


def stat_line(fight):
    parts = []
    for m in fight["monsters"]:
        d = D.MONSTERS[m["name"]]
        parts.append(f"{m['count']}x SRD {m['name']} (AC {d['ac']}, HP {d['hp']}, {d['stat']})")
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


def run(root, level, apply):
    P = paths(root)
    size = party_size(root)
    cards = sorted(P["cards"].glob("card_*.md"))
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
                nf, note = rescale_fight(fight, old, level, size)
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
    a = ap.parse_args(argv)
    lo, hi = D.LEVEL_RANGE
    if not lo <= a.level <= hi:
        raise SystemExit(f"ERROR: level {a.level} outside the tables ({lo}-{hi})")
    txt, rc = run(campaign_root(a.root), a.level, a.cmd == "apply")
    print(txt)
    return rc


if __name__ == "__main__":
    sys.exit(main())
