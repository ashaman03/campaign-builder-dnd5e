---
name: campaign-scripts-16
description: Packed source of the Campaign Builder scripts, part 16 of 20. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 16 of 20)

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

<!-- FILE: scripts/rescale.py sha256=6c8944fafeab0daa6e3baa42e89af4f0582a0ffe2b73b80c0a9ce7e94882d9f1 -->
~~~~~~python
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
~~~~~~

<!-- FILE: scripts/rules_profile.py sha256=38129c000e2bc2499a618b95339f1d4fd78505cfca1851d45f5e3dabb1946d2c -->
~~~~~~python
#!/usr/bin/env python3
"""Rules profile: the player's standing table rules and preferences, carried into a new campaign with where each came from.

  rules_profile.py --root NEW build [--source-root OLD] [--source-folder DIR] [--interview-from OLD]
        Writes NEW/shared/rules_profile.json (every rule with provenance) and NEW/shared/rules_profile.md (short; the DMs of the
        new campaign get it in their kit as CB-DM-RULES-PROFILE). Reads the source READ-ONLY. Sources, in order:
          1. the player's interview answers (NEW's own, or OLD's builder/interview.json)
          2. the source campaign's rule files: shared/rulings.md (builder campaigns) or RULES.md, rulings.md, rules/*.md and the
             player-established facts of canon.md (a campaign the builder did not make, e.g. starter)
          3. standing preferences the builder adds with `add` (each with the player's words and date)
  rules_profile.py --root NEW add --topic T --text "rule" --source "who said it, when"
  rules_profile.py --root NEW show

Each rule: id, topic, text, provenance [{kind, where}], found_in_source (true when the source's own files state it). A rule that the
source files do not mention is still listed when the player's interview or a recorded preference supports it, and is marked so.
Source lines that match no known topic are counted as unmapped, not guessed.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_json, atomic_write_text, campaign_root, now_iso, paths, read_json  # noqa: E402

MAX_MD_BYTES = 3600
TOPICS = [
    # (topic, regex over the source text, generic rule text used when the source states it)
    ("crits", r"nat(?:ural)?\s*20|\bcrit", "A natural 20 is a critical hit for everyone, player and foes alike; a crit doubles the damage dice."),
    ("damage_rolls", r"every damage|own roll|separate roll|damage[^.\n]{0,40}(?:its own|each|own) roll|roll[^.\n]{0,30}damage", "Every damage number comes from its own logged roll; never type a number from memory."),
    ("npc_names", r"fresh[- ]name|distinct|unique name|name_check|duplicate name|uncommon name", "NPC names are distinct: no two characters share an uncommon name; check every new name before using it."),
    ("pronouns", r"pronoun", "Pronouns are locked to the sheets and the NPC registry; scan every he/she/his/her before each send."),
    ("corrections", r"(?:correct|fix)[^.\n]{0,60}(?:favor|mistake|error)|cheat|DM-error|self[- ]correct", "A rules mistake that favors the player is corrected, not kept."),
    ("spoilers", r"spoiler|sealed|GM-only", "No spoilers: sealed material is opened only through the lookup the card names, one heading at a time."),
    ("travel", r"ride[- ]time|travel time|mile matrix|travel chart", "Travel times come from the ride-time chart only and stay consistent; partial legs are prorated."),
    ("files_first", r"files before|never ask[^.\n]{0,40}files", "Check the files before asking the player something the files answer."),
    ("status_block", r"status block", "Every reply ends with the status block (day, time, place, HP, gold, party)."),
]
INTERVIEW_RULES = [
    ("who_rolls", "rolls", "Who rolls: {v}."), ("address", "address", "Address the player as: {v}."), ("tone", "tone", "Tone: {v}."),
    ("enemies", "enemies", "Enemies: {v}."), ("lethality", "lethality", "Lethality: {v}."), ("hard_lines", "hard_lines", "Hard lines (never include): {v}."),
    ("self_correct", "corrections", "Self-correct DM errors that favored the player: {v}."), ("retcons", "other", "Retcons: {v}."),
    ("crits", "crits", "Crits: {v}."), ("status_block", "status_block", "Status block: {v}."), ("recommendations", "other", "Recommendations when stuck: {v}."), ("bookkeeping", "other", "Shops, downtime and bookkeeping: {v}."), ("narration", "other", "Narration: {v}."),
    ("house_rules", "other", "House rules: {v}."), ("banned", "other", "Banned or forced: {v}."), ("humor", "tone", "Humor: {v}."),
]
SKIP_VALUES = {"none", "none stated", "default", "", "default status block"}


def read(p):
    p = Path(p)
    return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""


def source_texts(root=None, folder=None):
    """[(label, text)] of the source's own rule files. Never reads state, logs, sealed or backup files."""
    out = []
    if root:
        out.append(("shared/rulings.md", read(Path(root) / "shared" / "rulings.md")))
    if folder:
        f = Path(folder)
        for n in ("RULES.md", "rulings.md"):
            out.append((n, read(f / n)))
        for p in sorted((f / "rules").glob("*.md")) if (f / "rules").is_dir() else []:
            if ".bak" not in p.name:
                out.append((f"rules/{p.name}", read(p)))
        canon = read(f / "canon.md")
        m = re.search(r"^## [A-Za-z][\w. '-]*-established facts.*?$(.*?)(?=^## |\Z)", canon, re.M | re.S)
        if m:
            out.append(("canon.md#player-established-facts", m.group(1)))
    return [(k, v) for k, v in out if v]


def interview_answers(root):
    iv = read_json(Path(root) / "builder" / "interview.json") if root else None
    return {k: v for k, v in ((iv or {}).get("answers") or {}).items()}


def locked_pronouns(texts):
    for label, t in texts:
        m = re.search(r"((?:[A-Z][a-z]+(?:, | and )?)+) are (?:ALL|all) \*\*(he/him|she/her|they/them)\*\*", t)
        if m:
            return [n for n in re.findall(r"[A-Z][a-z]+", m.group(1))], m.group(2), label
    return [], None, None


def build(new, source_root=None, source_folder=None, interview_from=None):
    new = Path(new)
    texts = source_texts(source_root, source_folder)
    rules, n = [], 0
    def add(topic, text, prov, found):
        nonlocal n
        n += 1
        rules.append({"id": f"R-{n:02d}", "topic": topic, "text": text, "provenance": prov, "found_in_source": found})
    for topic, rx, generic in TOPICS:
        hits = []
        for label, t in texts:
            c = len(re.findall(rx, t, re.I))
            if c:
                hits.append({"kind": "source file", "where": label, "matching_lines": c})
        if hits:
            add(topic, generic, hits, True)
    names, pr, where = locked_pronouns(texts)
    if names:
        add("pronoun_locks", f"{', '.join(names)}: all {pr}. Never use another pronoun for them.", [{"kind": "source file", "where": where}], True)
    ans = {}
    for r in (interview_from, new):
        if r:
            ans.update(interview_answers(r))
    for qid, topic, tmpl in INTERVIEW_RULES:
        v = ans.get(qid)
        if v and str(v["value"]).strip().lower() not in SKIP_VALUES:
            add(topic, tmpl.format(v=v["value"]), [{"kind": "interview answer", "where": qid, "from": v.get("source", "player")}], False)
    from difficulty import get_tier, DESCRIBE
    tier = get_tier(new)
    if tier:  # 0.2.6: the campaign's fight difficulty reaches every DM
        add("difficulty", f"Fight difficulty: {tier}. {DESCRIBE[tier]}. Run each sealed fight exactly as written.",
            [{"kind": "setting", "where": "difficulty_tier"}], False)
    for r in (new, ):
        extra = read_json(paths(r)["shared"] / "rules_profile_added.json", []) or []
        for e in extra:
            add(e["topic"], e["text"], [{"kind": "player said", "where": e["source"]}], False)
    covered = {r["topic"] for r in rules}
    unmapped = 0
    for label, t in texts:
        for line in t.splitlines():
            if line.startswith("- ") and not any(re.search(rx, line, re.I) for _, rx, _ in TOPICS) and not re.search(r"pronoun", line, re.I):
                unmapped += 1
    prof = {"schema": 1, "built_at": now_iso(new), "rules": rules, "topics_covered": sorted(covered),
            "source_files_read": [k for k, _ in texts], "unmapped_source_lines": unmapped,
            "note": "unmapped source lines were not carried; they stay in the source folder (read-only)"}
    return prof


KIT_CAP = 16000


def room(root=None):
    """0.2.6: bytes left for the rules profile in the DM's always-read kit = 16,000 - dm-all (the campaign's pinned version when
    pinned, else the installed supplies), capped at MAX_MD_BYTES."""
    from cb_common import cb_home
    base = None
    if root:
        P = paths(root)
        ver = (read_json(P["lifecycle"], {}) or {}).get("supplies_version")
        snap = P["supplies_pinned"] / ver if ver else None
        if snap and (snap / "manifest.json").exists():
            base = sum((snap / i["path"].split("/", 1)[1]).stat().st_size for i in read_json(snap / "manifest.json")["items"] if i["audience"] == "dm-all")
    if base is None:
        m = read_json(cb_home() / "supplies" / "manifest.json") or {"items": []}
        base = sum((cb_home() / i["path"]).stat().st_size for i in m["items"] if i["audience"] == "dm-all")
    return max(0, min(MAX_MD_BYTES, KIT_CAP - base))


HEAD = ["# Rules profile (this player's standing table rules; read every session)", "",
        "Where this file and a kit rule agree, they agree; where it adds, follow it. Full answers: shared/rules_profile.json.", ""]


def render_md(prof, max_bytes=MAX_MD_BYTES):
    """Every rule gets a line; NO rule is ever dropped (0.2.6). If the text is over max_bytes, the longest rule texts are shortened
    (ending with '...') until it fits; the full text stays in rules_profile.json. Raises if even short lines cannot fit."""
    rules = [(r["text"], r["provenance"][0]["where"]) for r in prof["rules"]]
    def build(texts):
        return "\n".join(HEAD + [f"- {tx} (from {w})" for tx, (_, w) in zip(texts, rules)]) + "\n"
    texts = [tx for tx, _ in rules]
    out = build(texts)
    MIN = 60  # a shortened rule keeps at least 60 characters plus "..."
    while len(out.encode()) > max_bytes:
        # hard lines, pronoun locks, address and difficulty are shortened last
        prot = {k for k, r in enumerate(prof["rules"]) if r["topic"] in ("hard_lines", "pronoun_locks", "address", "difficulty")}
        can = [k for k in range(len(texts)) if len(texts[k]) > MIN + 3]
        cand = [k for k in can if k not in prot] or can
        if not cand:
            raise SystemExit(f"ERROR: the rules profile ({len(rules)} rules) cannot fit in {max_bytes} bytes even shortened; "
                             "trim the kit supplies (never raise the cap, never drop a rule)")
        i = max(cand, key=lambda k: len(texts[k]))
        over = len(out.encode()) - max_bytes
        cut = max(MIN, len(texts[i]) - max(20, over + 4))
        texts[i] = texts[i][:cut].rstrip(" ,.;") + "..."
        out = build(texts)
    return out


def write(new, prof):
    P = paths(new)
    P["shared"].mkdir(parents=True, exist_ok=True)
    md = render_md(prof, room(new))
    prof["kit_bytes"] = len(md.encode())
    prof["shortened"] = sum(1 for line in md.splitlines() if line.startswith("- ") and "... (from " in line)
    atomic_write_json(P["shared"] / "rules_profile.json", prof)
    atomic_write_text(P["shared"] / "rules_profile.md", md)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build"); b.add_argument("--source-root"); b.add_argument("--source-folder"); b.add_argument("--interview-from")
    ad = sub.add_parser("add"); ad.add_argument("--topic", required=True); ad.add_argument("--text", required=True); ad.add_argument("--source", required=True)
    sub.add_parser("show")
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    if a.cmd == "add":
        f = paths(root)["shared"] / "rules_profile_added.json"
        cur = read_json(f, []) or []
        cur.append({"topic": a.topic, "text": a.text, "source": a.source, "at": now_iso(root)})
        paths(root)["shared"].mkdir(parents=True, exist_ok=True)
        atomic_write_json(f, cur)
        print("added; run `build` again to regenerate the profile"); return 0
    if a.cmd == "build":
        prof = build(root, a.source_root, a.source_folder, a.interview_from)
        write(root, prof)
        print(f"rules profile: {len(prof['rules'])} rules ({prof.get('kit_bytes')} bytes, {prof.get('shortened', 0)} shortened, none dropped), topics {prof['topics_covered']}, source files read {len(prof['source_files_read'])}, "
              f"unmapped source lines {prof['unmapped_source_lines']}")
        return 0
    print(read(paths(root)["shared"] / "rules_profile.md") or "no rules profile"); return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

<!-- FILE: scripts/spawn_dm.py sha256=1096a3bf466ed1df0491d810c4b9bd62e7c1b5f766e4de82d080e2d8be32567f -->
~~~~~~python
#!/usr/bin/env python3
"""Builder: set up DM(n) for one card, in two steps, so the journal never claims a bot exists before it does.

  spawn_dm.py prepare --card 02
      Requires QA_PASSED for that card and pinned supplies. Builds dm/dmNN/ (card.md, sealed.md with only this card's
      sections, kit/ = that DM's supply files copied per the pinned manifest and sha256-checked, startup.md). Writes NO
      journal entry. Idempotent: never overwrites an existing startup.md. Prints the path of the bot request.
  spawn_dm.py confirm-created --card 02 --bot-id ID
      Run AFTER the bot has actually been created. Verifies the folder and kit, then journals SPAWNING and DM_ACTIVE
      (bot id recorded as confirmed), resets the card notes, and prints the START line to send to the DM.

If the bot was never created (or a journal shows DM_ACTIVE without confirmation): lifecycle.py rollback --to QA ...
"""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_text, campaign_root, paths, read_json, settings  # noqa: E402
from lifecycle import add_step, last, load  # noqa: E402
from plan_cards import front_matter, sync_shared_registry  # noqa: E402
from supplies import kit as make_kit, kit_verify  # noqa: E402

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "dm_startup.md"


def _difficulty_line(root):
    from difficulty import DESCRIBE, DEFAULT, get_tier
    t = get_tier(root)
    return f"{t} ({DESCRIBE[t]})" if t else f"{DEFAULT}, the default for campaigns made before 0.2.6 ({DESCRIBE[DEFAULT]})"


def build_folder(real_root, card, dest_root, template=TEMPLATE):
    """Build dm/dmNN under dest_root for the card: card, sealed sections, kit (from real_root's pinned supplies), startup.md.
    Used by `prepare` (dest_root == real_root) and by qa_run.py (dest_root == the QA sandbox), so QA grades a DM that is
    instructed exactly as the real one will be."""
    P = paths(real_root)
    lc = load(real_root)
    if not lc.get("supplies_version"):
        raise SystemExit("ERROR: supplies are not pinned; run `supplies.py --root R pin` first")
    d = paths(dest_root)["dm"] / f"dm{card}"
    d.mkdir(parents=True, exist_ok=True)
    created = "recorded existing"
    if not (d / "startup.md").exists():
        shutil.copyfile(P["cards"] / f"card_{card}.md", d / "card.md")
        shutil.copyfile(P["sealed"] / f"card_{card}.md", d / "sealed.md")
        fm = front_matter((d / "card.md").read_text(encoding="utf-8"))
        s = settings(real_root)
        text = Path(template).read_text(encoding="utf-8")
        for k, v in {"{{CARD}}": card, "{{TITLE}}": fm["title"], "{{CAMPAIGN_ID}}": lc["campaign_id"],
                     "{{KIT_VERSION}}": lc["supplies_version"], "{{KIT_DIR}}": str(d / "kit"), "{{ROOT}}": str(dest_root),
                     "{{DM}}": f"dm{card}", "{{CAP}}": str(s["dm_message_cap"]),
                     "{{SCRIPTS}}": s.get("scripts_dir") or str(Path(__file__).resolve().parent),
                     "{{DICE_COMPANION}}": s.get("dice_companion_url") or "(not chosen)",
                     "{{DIFFICULTY}}": _difficulty_line(real_root)}.items():
            text = text.replace(k, v)
        atomic_write_text(d / "startup.md", text)
        created = "created"
    if kit_verify(d / "kit"):  # missing or damaged kit (first time, or an interrupted earlier run)
        make_kit(real_root, card, d / "kit")
    return d, created


def prepare(root, card):
    lc = load(root)
    ad = lc.get("active_dm") or {}
    if ad.get("card") == card and ad.get("confirmed"):
        return paths(root)["dm"] / f"dm{card}", "exists", f"dm{card} already active (bot {ad.get('bot')}); nothing created"
    j = last(lc)
    if j is None or j["card"] != card or j["step"] not in ("QA_PASSED", "SPAWNING"):
        raise SystemExit(f"ERROR: card {card} has not passed QA (last step: {j and j['step']} card {j and j['card']})")
    d, created = build_folder(root, card, root)
    sync_shared_registry(root, card)
    return d, created, f"folder ready: {d} (no bot yet, nothing journaled)"


def _seed_threads(root, card):
    """0.2.8 m14: the card's 'Thread T-NN (main|side): "text"' seeds become open threads when the DM starts (never twice)."""
    import re as _re
    c = paths(root)["cards"] / f"card_{card}.md"
    st = read_json(paths(root)["state"], None)
    if not c.exists() or not st:
        return []
    have = {t["id"] for t in st.get("open_threads", [])}
    have_text = {t["text"].strip().lower() for t in st.get("open_threads", [])}  # 0.2.12 (N-R4-7): never the same thread twice
    added = []
    for tid, typ, text in _re.findall(r"Thread (T-\d+) \((main|side)\):\s*\"?([^\"\n]+)\"?", c.read_text(encoding="utf-8")):
        if tid in have or text.strip().lower() in have_text:
            continue
        r = subprocess.run([sys.executable, str(Path(__file__).with_name("campaign.py")), "--root", str(root), "thread-add", tid, text.strip(),
                            "--type", typ], capture_output=True, text=True)
        if r.returncode == 0:
            added.append(tid)
    return added


def confirm_created(root, card, bot_id):
    if not (bot_id or "").strip():
        raise SystemExit("ERROR: --bot-id is required: confirm only after the bot really exists")
    P = paths(root)
    lc = load(root)
    ad = lc.get("active_dm") or {}
    if ad.get("card") == card and ad.get("confirmed"):
        if ad.get("bot") != bot_id:
            raise SystemExit(f"ERROR: card {card} already has confirmed bot {ad.get('bot')}; not recording {bot_id}")
        return "already confirmed", _start_line(lc, card, P)
    j = last(lc)
    if j is None or j["card"] != card or j["step"] not in ("QA_PASSED", "SPAWNING"):
        raise SystemExit(f"ERROR: card {card} is not ready to confirm (last step: {j and j['step']} card {j and j['card']})")
    if (P["handoffs"] / f"handoff_{card}.done").exists():  # 0.2.7 (playtest easy B12): never after the card was already handed off
        raise SystemExit(f"ERROR: card {card} already has a handoff; confirm-created comes before play, never after (it would reset the card notes)")
    d = P["dm"] / f"dm{card}"
    if not (d / "startup.md").exists() or kit_verify(d / "kit"):
        raise SystemExit(f"ERROR: dm/dm{card} is not prepared (startup.md or kit missing/damaged); run `spawn_dm.py prepare` first")
    if j["step"] == "QA_PASSED":
        add_step(root, "SPAWNING", card)
    add_step(root, "DM_ACTIVE", card, bot=bot_id, confirmed=True)
    _seed_threads(root, card)  # 0.2.8 m14
    subprocess.run([sys.executable, str(Path(__file__).with_name("campaign.py")), "--root", str(root), "notes-reset"],
                   check=True, capture_output=True)
    return "confirmed", _start_line(load(root), card, P)


def _start_line(lc, card, P):
    return f"START campaign={lc['campaign_id']} card={card} state={P['state']} supplies={lc['supplies_version']}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare"); p.add_argument("--card", required=True)
    c = sub.add_parser("confirm-created"); c.add_argument("--card", required=True); c.add_argument("--bot-id", required=True)
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    if a.cmd == "prepare":
        d, created, msg = prepare(root, a.card)
        print(f"{created}: {d}")
        print(msg)
        if created != "exists":
            try:  # 0.2.7 (playtest m13): the name CB-BUILDER-SPAWN-DM gives, "DM NN: <card title>"
                from plan_cards import front_matter as _fm
                _title = (_fm((paths(root)["cards"] / f"card_{a.card}.md").read_text(encoding="utf-8")) or {}).get("title", "")
            except Exception:
                _title = ""
            print(f"BOT REQUEST: create one DM bot named 'DM {a.card}{': ' + _title if _title else ''}' whose instructions are {d / 'startup.md'}; "
                  f"then run: spawn_dm.py --root {root} confirm-created --card {a.card} --bot-id <id>")
        return 0
    status, start = confirm_created(root, a.card, a.bot_id)
    print(f"{status}: bot {a.bot_id} for card {a.card}")
    print(start)
    return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

