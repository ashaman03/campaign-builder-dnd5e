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
  plan_cards.py install ... [--force]            (0.2.7) refuses to write cards that fail validation unless --force (then says so)
Staged bosses (0.2.7): a set piece / boss fight line carries "stages": [{"trigger": "start", "monsters": [...]},
  {"trigger": "Gharz at or below half HP (33)", "monsters": [new foes], "carry": [{"name": "Gharz", "count": 1}], "fresh_hp": [],
   "changes": "lair action: the bridge burns"}, ...]. 2 stages on easy/normal, 3 on hard/brutal (difficulty.py). The sealed block has,
  for every stage N, a line "Stage N (...): what changes", "Clever-play levers (stage N): ..." and "Winnable path (stage N): ...".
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
PRE_024_CAMPAIGNS = {"legacy-test-01"}  # live test campaign whose cards the owner keeps as they are (1:25 PM)
NOTES = []  # non-blocking notes from the last validate() call (0.2.4)
INSTALL_NOTES = {}  # 0.2.9: notes per card from the last install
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


def roster_xp(monsters, level, size):
    """Adjusted XP and band for a list of monsters fighting together."""
    return fight_budget({"monsters": monsters, "difficulty": "easy"}, level, size)


LONE_BOSS_NOTE = ("{h}: {name} fights alone. A lone boss loses the action economy and can fold in a round or two to a crit and "
                  "Action Surge (playtest easy #14); give it minions, a lair action or a later stage")


def trigger_hp(trig):
    """The boss HP number in a stage trigger ("Gharz at or below half HP (33)" -> 33), or None (start / round trigger)."""
    trig = str(trig or "")
    if re.search(r"round", trig, re.I) or trig.strip().lower() == "start":
        return None
    m = re.search(r"\((\d+)\s*(?:hp|HP)?\)", trig) or re.search(r"(\d+)\s*HP", trig)
    return int(m.group(1)) if m else None


def boss_of(fight):
    """0.2.9: the boss of a staged fight: the creature named in a later stage's HP trigger, else the highest-CR foe of stage 1.
    Returns the monster dict (name, cr, count, maybe hp) or None."""
    stages = fight.get("stages") or []
    first = list((stages[0].get("monsters") if stages else None) or fight.get("monsters") or [])
    pool = first + [m for st in stages for m in (st.get("monsters") or [])]
    for st in stages[1:]:
        t = str(st.get("trigger", ""))
        for m in sorted(pool, key=lambda x: -len(x["name"])):
            if re.search(rf"\b{re.escape(m['name'])}\b", t, re.I):
                return m
    return max(first, key=lambda x: CR_XP[str(x["cr"])]) if first else None


def boss_max_hp(m):
    """The boss's HP maximum: "hp" on the fight line, else srd_data.MONSTERS, else None."""
    if not m:
        return None
    if m.get("hp"):
        return int(m["hp"])
    import srd_data as D
    return (D.MONSTERS.get(m["name"]) or {}).get("hp")


def guard_xp(fight, level):
    """0.2.9 (playtest N1 / N-R3-1): the first-full-round guard throws away at most GUARD_HP_PER_LEVEL x level damage before each
    HP-triggered stage change. That guarded HP is real boss HP, so it is counted like a fresh pool: boss XP x guarded HP / boss max HP
    x the multiplier of the stage it protects. Returns (xp, guarded_hp_total)."""
    from difficulty import GUARD_HP_PER_LEVEL
    stages = fight.get("stages") or []
    b = boss_of(fight)
    if not b or len(stages) < 2:
        return 0, 0
    mhp = boss_max_hp(b)
    g = GUARD_HP_PER_LEVEL * max(1, level)
    xp, hp_, seen = 0, 0, {}
    for i, st in enumerate(stages):
        new = list(st.get("monsters") or [])
        roster = new + [dict(seen[c["name"]], count=c.get("count", 1)) for c in (st.get("carry") or []) if c["name"] in seen]
        for m in new:
            prev = seen.get(m["name"]); seen[m["name"]] = dict(m, count=(prev["count"] if prev else 0) + m["count"])
        if i + 1 < len(stages) and trigger_hp(stages[i + 1].get("trigger")) is not None:
            share = min(1.0, g / mhp) if mhp else 0.10
            xp += CR_XP[str(b["cr"])] * share * multiplier(sum(x["count"] for x in roster) or 1)
            hp_ += g
    return round(xp), hp_


def floor_heal_hp(fight, level):
    """0.2.12 (owner: the top-up heal fires only when the party is smashing the boss; count it in the build-time math): the most the
    boss can heal at its stage changes, assuming it arrives at each trigger exactly (boss-stage heals up to the next trigger + 8 x level,
    capped at its max HP). Returns (hp_total, xp_total). Counted against the power-up room, like any boost."""
    from difficulty import STAGE_WINDOW_MIN_HP_PER_LEVEL
    stages = fight.get("stages") or []
    b = boss_of(fight)
    mhp = boss_max_hp(b)
    if not b or not mhp or len(stages) < 2:
        return 0, 0
    trig = [trigger_hp(s.get("trigger")) for s in stages]
    hp_, xp = 0, 0.0
    for i in range(1, len(stages)):
        if trig[i] is None or b["name"] in (stages[i].get("fresh_hp") or []):
            continue
        nxt = trig[i + 1] if i + 1 < len(stages) else 0
        if nxt is None:
            continue
        want = min(mhp, nxt + STAGE_WINDOW_MIN_HP_PER_LEVEL * max(1, level))
        heal = max(0, want - trig[i])
        if heal:
            roster = list(stages[i].get("monsters") or []) + list(stages[i].get("carry") or [])
            xp += CR_XP[str(b["cr"])] * multiplier(sum(x.get("count", 1) for x in roster) or 1) * heal / mhp
            hp_ += heal
    return hp_, round(xp)


LEGACY_GUARD = {"on": False}  # 0.2.12 (item 8): set by validate() for campaigns pinned before 0.2.9 (cards built before the guard was counted)
LEGACY_CEILING = {"on": False}  # 0.2.12 (item 7): set by validate() for campaigns pinned before 0.2.12 (brutal cards built for the 2.6 ceiling)


def ceiling_factor(tier, legacy=None):
    """0.2.12: the whole-fight ceiling (x Deadly) for a tier; a campaign pinned before 0.2.12 keeps the old brutal 2.6."""
    from difficulty import LEGACY_TOTAL_CEILING, TOTAL_CEILING
    legacy = LEGACY_CEILING["on"] if legacy is None else legacy
    return LEGACY_TOTAL_CEILING[tier] if legacy and tier in LEGACY_TOTAL_CEILING else TOTAL_CEILING[tier]


def stage_problems(h, fight, body, level, size, tier, required):
    """0.2.7 staged boss fights. Returns (errors, notes)."""
    from difficulty import (EASY_MAX_HARD_STAGES, STAGE1_BANDS, STAGE1_MAX, STAGE_WINDOW_MIN_HP_PER_LEVEL, STAGES, STAGE_BANDS,  # noqa
                            TOTAL_CEILING, TOTAL_FLOOR)
    errs, notes = [], []
    hard_stages = 0
    trig_hp = []
    stages = fight.get("stages")
    need = STAGES.get(tier, 2) if tier else 2
    if not stages:
        if required:
            errs.append(f"{h}: a boss / set piece needs {need} stages on '{tier}' (0.2.7): write \"stages\" in the fight line, "
                        "each with its trigger, and a Stage N / Clever-play levers (stage N) / Winnable path (stage N) line per stage")
        return errs, notes
    if len(stages) < need:
        errs.append(f"{h}: {len(stages)} stage(s); difficulty '{tier}' needs at least {need} for a boss or set piece")
    t_ = fight_budget({"monsters": [{"name": "x", "cr": "0", "count": 1}], "difficulty": "easy"}, level, size)["thresholds"]
    cap = t_["deadly"] * DEADLY_CEILING
    seen = {}
    total = 0
    for i, st in enumerate(stages, 1):
        trig = str(st.get("trigger", "")).strip()
        if not trig:
            errs.append(f"{h} stage {i}: no trigger (stage 1 is \"start\"; later stages: a boss HP threshold or a round number)")
        elif i > 1 and not re.search(r"\d|half|quarter|bloodied|round|dies|falls|drops", trig, re.I):
            errs.append(f"{h} stage {i}: trigger '{trig}' is not a clear condition (use a boss HP threshold or a round number)")
        new = list(st.get("monsters") or [])
        carry = list(st.get("carry") or [])
        for cm in carry:
            if cm["name"] not in seen:
                errs.append(f"{h} stage {i}: carries '{cm['name']}', who is not in an earlier stage")
            elif cm.get("count", 1) > seen[cm["name"]]["count"]:
                errs.append(f"{h} stage {i}: carries {cm.get('count', 1)} {cm['name']}, more than came before")
        roster = new + [dict(seen[cm["name"]], count=cm.get("count", 1)) for cm in carry if cm["name"] in seen]
        if not roster:
            errs.append(f"{h} stage {i}: no foes"); continue
        b = roster_xp(roster, level, size)
        ok_bands = STAGE_BANDS.get(tier, ("easy", "medium", "hard", "deadly")) if tier else ("easy", "medium", "hard", "deadly")
        if i == 1 and tier in STAGE1_BANDS:  # 0.2.12 (item 7)
            ok_bands = STAGE1_BANDS[tier]
        if b["band"] not in ok_bands:
            errs.append(f"{h} stage {i}: roster {b['adjusted_xp']:g} XP is {b['band']}; on '{tier}' each stage must be {' or '.join(ok_bands)}")
        if b["adjusted_xp"] > cap:
            errs.append(f"{h} stage {i}: roster {b['adjusted_xp']:g} XP is above the Deadly ceiling ({cap:g}); too strong to stay winnable")
        if i == 1 and tier in STAGE1_MAX and b["adjusted_xp"] > t_["deadly"] * STAGE1_MAX[tier]:  # 0.2.8 D2
            errs.append(f"{h} stage 1: roster {b['adjusted_xp']:g} XP; on '{tier}' stage 1 alone is at most {t_['deadly'] * STAGE1_MAX[tier]:g} "
                        f"({STAGE1_MAX[tier]:g} x Deadly {t_['deadly']}) so a straight-in party is not wiped before stage 2. Move foes to a later stage")
        if b["band"] == "hard":
            hard_stages += 1
        mhp = re.search(r"\((\d+)\s*(?:hp|HP)?\)", trig) or re.search(r"(\d+)\s*HP", trig)
        trig_hp.append(int(mhp.group(1)) if (mhp and i > 1 and not re.search(r"round", trig, re.I)) else None)
        fresh = [dict(seen[n], count=1) for n in (st.get("fresh_hp") or []) if n in seen]
        counted = new + fresh
        if counted:
            raw = sum(CR_XP[str(x["cr"])] * x["count"] for x in counted)
            total += raw * multiplier(sum(x["count"] for x in roster))
        for m in new:
            prev = seen.get(m["name"])
            seen[m["name"]] = dict(m, count=(prev["count"] if prev else 0) + m["count"])
        lab = rf"\(stage {i}\)"
        if not re.search(rf"^Stage {i}\b[^:\n]*:\s*\S", body, re.M):
            errs.append(f"{h}: no 'Stage {i} (...): what changes' line in the sealed block")
        if not re.search(rf"^Clever-play levers {lab}:\s*\S", body, re.M | re.I):
            errs.append(f"{h}: no 'Clever-play levers (stage {i}):' line")
        if not re.search(rf"^Winnable path {lab}:\s*\S", body, re.M | re.I):
            errs.append(f"{h}: no 'Winnable path (stage {i}):' line")
        lead = max(roster, key=lambda x: CR_XP[str(x["cr"])])
        if sum(x["count"] for x in roster) == 1:
            notes.append(LONE_BOSS_NOTE.format(h=f"{h} stage {i}", name=lead["name"]))
        if CR_XP[str(lead["cr"])] > CR_XP.get(str(level), 99999):
            notes.append(f"{h} stage {i}: {lead['name']} (CR {lead['cr']}) is above the party level; check its best round (crit + riders) "
                         "against the lowest PC max HP, and give the party a lever against it")
    if tier == "easy" and hard_stages > EASY_MAX_HARD_STAGES:  # 0.2.8 D1; 0.2.9 (easy playtest): an error, was a note
        errs.append(f"{h}: {hard_stages} stages sit in the Hard band; on 'easy' at most {EASY_MAX_HARD_STAGES} stage may be Hard (make the other Easy or Medium)")
    gxp, ghp = guard_xp(fight, level)  # 0.2.9: the stage guard's HP is in the budget
    total += gxp
    # 0.2.8 D3: the window between two HP triggers is the HP the party must chew through in that stage
    need_hp = STAGE_WINDOW_MIN_HP_PER_LEVEL * max(1, level)
    for i in range(1, len(trig_hp)):
        a_, b_ = trig_hp[i - 1] if i - 1 > 0 else None, trig_hp[i]
        if a_ is not None and b_ is not None and a_ - b_ < need_hp and not (stages[i - 1].get("fresh_hp")):
            notes.append(f"{h} stage {i}: only {a_ - b_} boss HP between its trigger ({a_}) and the next ({b_}); stage {i} may last under a "
                         f"round. Aim for at least {need_hp} HP ({STAGE_WINDOW_MIN_HP_PER_LEVEL} x level): move the trigger earlier or give a fresh_hp pool"
                         + ("" if tier in ("easy",) else "; at the stage change the boss heals up to the minimum (0.2.9, a logged boost)"))
    # 0.2.9 (normal N3): the first window (full HP -> first trigger) and the last (final trigger -> 0) are checked too, so 2-stage
    # bosses get the note as well
    boss_ = boss_of(fight); mhp_ = boss_max_hp(boss_)
    if mhp_ and len(trig_hp) > 1 and trig_hp[1] is not None and mhp_ - trig_hp[1] < need_hp:
        notes.append(f"{h} stage 1: only {mhp_ - trig_hp[1]} boss HP from full ({mhp_}) to the stage-2 trigger ({trig_hp[1]}); aim for at least {need_hp}")
    last_t = trig_hp[-1] if trig_hp else None
    boss_fresh_last = boss_ and boss_["name"] in (stages[-1].get("fresh_hp") or [])
    if last_t is not None and len(stages) > 1 and not boss_fresh_last and last_t < need_hp:
        notes.append(f"{h} stage {len(stages)}: only {last_t} boss HP from its trigger ({last_t}) to 0; the final stage may end at once. Aim for at "
                     f"least {need_hp}" + ("" if tier == "easy" else " (at the stage change the boss heals up to that, a logged boost)"))
    # 0.2.8 D4: a morale line that ends the fight when the boss drops empties the later stages
    final = len(stages)
    for mline in re.findall(r"Morale[^:\n]*:([^\n]*)", body, re.I):
        if re.search(r"\b(flee|flees|scatter|scatters|rout|routs|break|breaks|surrender|surrenders|run|runs)\b", mline, re.I) and \
                re.search(r"\b(drops?|falls?|dies|killed|slain|down)\b", mline, re.I):
            if not re.search(rf"^Morale \(stage {final}\)\s*:\s*\S", body, re.M | re.I) and \
                    not re.search(rf"\b(stage {final}|final stage|last stage)\b", mline, re.I):  # 0.2.9 (N-R3-8): a line naming the final stage is fine
                errs.append(f"{h}: a morale line sends foes away when the boss drops, which empties the later stages (playtest D4). "
                            f"Add a 'Morale (stage {final}):' line saying what the stage-{final} foes do if the boss is already down")
            break
    if tier:
        ceil = t_["deadly"] * ceiling_factor(tier)
        if ceiling_factor(tier) != TOTAL_CEILING[tier] and total > t_["deadly"] * TOTAL_CEILING[tier]:
            notes.append(f"{h}: campaign built before 0.2.12: checked against the old '{tier}' ceiling ({ceiling_factor(tier)} x Deadly); "
                         f"new builds use {TOTAL_CEILING[tier]} x Deadly ({t_['deadly'] * TOTAL_CEILING[tier]:g} XP). Trim this fight when you next rewrite it")
        fl_name, fl_x = TOTAL_FLOOR[tier]
        floor = t_[fl_name] * fl_x
        legacy_ok = LEGACY_GUARD["on"] and total > ceil and total - gxp <= ceil
        if legacy_ok:  # 0.2.12 (item 8): a card built before 0.2.9 that only goes over because the guard is now counted
            notes.append(f"{h}: built before 0.2.9: with the stage guard counted ({gxp:g} XP) it is {total - ceil:g} XP over the '{tier}' ceiling {ceil:g}. "
                         "Migrated, not refused: the guard's XP comes out of the power-up room instead (fewer or no boosts in this fight). "
                         "Trim a foe when you next rewrite this fight to get the full room back")
        elif total > ceil:
            errs.append(f"{h}: the whole staged fight is {total:g} XP of foes; '{tier}' allows at most {ceil:g} "
                        f"({ceiling_factor(tier)} x Deadly {t_['deadly']}) so it stays winnable with no rest between stages")
        if total < floor:
            errs.append(f"{h}: the whole staged fight is only {total:g} XP; '{tier}' wants at least {floor:g} ({fl_x:g} x the {fl_name} threshold) so the staged fight is longer than one set piece")
        if gxp:
            notes.append(f"{h}: the whole fight counts {gxp:g} XP for the first-round stage guard ({ghp} boss HP that damage can't take off)")
        from difficulty import POWERUP_CEILING_ROOM, POWERUP_OFF_TIERS, POWERUP_TABLE
        if (total <= ceil or legacy_ok) and tier not in POWERUP_OFF_TIERS:  # 0.2.8 D11; 0.2.9: boosts may go 20% over the ceiling
            room = ceil * (1 + POWERUP_CEILING_ROOM) - total
            rosters_ = [r_["roster_xp"] for r_ in stage_report(fight, level, size)[0]]
            smallest = min(p_["xp_pct"] for p_ in POWERUP_TABLE) * (min(rosters_[1:]) if len(rosters_) > 1 else 0)
            fh_hp, fh_xp = floor_heal_hp(fight, level)  # 0.2.12: the top-up heal (smashing only) is counted at build time
            notes.append(f"{h}: power-up room {room:g} XP (up to {POWERUP_CEILING_ROOM:.0%} over the '{tier}' ceiling {ceil:g}); boosts that would pass it are not rolled"
                         + (f". The top-up heal (only when the party is smashing the boss) can take up to {fh_hp} HP = {fh_xp:g} XP of it, "
                            f"leaving {max(0, room - fh_xp):g} XP for a random boost" if fh_hp else "")
                         + (f". NO power-up can fire: the smallest boost costs {smallest:g} XP. Lower the base fight" if room < smallest else ""))
    return errs, notes


def fight_headroom(root, card, fight_id):
    """0.2.8 D11: (ceiling_xp, base_total_xp, [stage roster XP]) for a staged fight on an installed card, or None when unknown."""
    from difficulty import TOTAL_CEILING, get_tier
    try:
        c, s = card_paths(root, card)
        fm = front_matter(c.read_text(encoding="utf-8")) or {}
        body = sealed_sections(s.read_text(encoding="utf-8")).get(fight_id)
        m = re.search(r"^fight: (\{.*\})\s*$", body or "", re.M)
        tier = get_tier(root)
        if not m or not tier:
            return None
        f = json.loads(m.group(1))
        level = int(fm.get("party_level", 0) or 0) or (party_level(root) or 1)
        rep, total = stage_report(f, level, budget_size(root))  # 0.2.10 M2: as written for the full party
        deadly = fight_budget({"monsters": [{"name": "x", "cr": "0", "count": 1}], "difficulty": "easy"}, level, budget_size(root))["thresholds"]["deadly"]
        return deadly * ceiling_factor(tier, _pinned_before(root, (0, 2, 12))), total, [r["roster_xp"] for r in rep]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def fight_stage_info(root, card, fight_id):
    """0.2.9: everything boss-stage needs about a staged fight on an installed card, or an error string.
    {tier, level, size, ceiling, base, stages: [stage_report rows], boss: {name, cr, max_hp}}"""
    from difficulty import TOTAL_CEILING, get_tier
    c, s = card_paths(root, card)
    if not c.exists() or not s.exists():
        return f"card {card} is not installed"
    body = sealed_sections(s.read_text(encoding="utf-8")).get(fight_id)
    if body is None:
        fights = sorted(h for h in sealed_sections(s.read_text(encoding="utf-8")) if h.startswith("FIGHT_"))
        return f"{fight_id} is not a fight on card {card} (fights there: {', '.join(fights) or 'none'})"
    m = re.search(r"^fight: (\{.*\})\s*$", body, re.M)
    if not m:
        return f"{fight_id} on card {card} has no fight line"
    f = json.loads(m.group(1))
    if not f.get("stages"):
        return f"{fight_id} on card {card} has no stages (boss-stage is for staged boss fights)"
    fm = front_matter(c.read_text(encoding="utf-8")) or {}
    level = int(fm.get("party_level", 0) or 0) or (party_level(root) or 1)
    size = budget_size(root)  # 0.2.10 M2
    rep_, total = stage_report(f, level, size)
    tier = get_tier(root)
    deadly = fight_budget({"monsters": [{"name": "x", "cr": "0", "count": 1}], "difficulty": "easy"}, level, size)["thresholds"]["deadly"]
    b = boss_of(f)
    return {"tier": tier, "level": level, "size": size, "ceiling": deadly * ceiling_factor(tier, _pinned_before(root, (0, 2, 12))) if tier else None, "base": total,
            "stages": rep_, "boss": {"name": b["name"], "cr": b["cr"], "max_hp": boss_max_hp(b)} if b else None}


def stage_report(fight, level, size):
    """Per-stage roster XP and the whole-fight total (for plan_cards budget and the sample-build tables)."""
    out, seen, total = [], {}, 0
    for i, st in enumerate(fight.get("stages") or [], 1):
        new = list(st.get("monsters") or [])
        roster = new + [dict(seen[c["name"]], count=c.get("count", 1)) for c in (st.get("carry") or []) if c["name"] in seen]
        b = roster_xp(roster, level, size)
        fresh = [dict(seen[n], count=1) for n in (st.get("fresh_hp") or []) if n in seen]
        add = sum(CR_XP[str(x["cr"])] * x["count"] for x in new + fresh) * multiplier(sum(x["count"] for x in roster))
        total += add
        for m in new:
            prev = seen.get(m["name"]); seen[m["name"]] = dict(m, count=(prev["count"] if prev else 0) + m["count"])
        out.append({"stage": i, "trigger": st.get("trigger"), "roster_xp": b["adjusted_xp"], "band": b["band"], "new_xp": add,
                    "creatures": sum(x["count"] for x in roster), "trigger_hp": trigger_hp(st.get("trigger")), "fresh_hp": list(st.get("fresh_hp") or [])})
    total += guard_xp(fight, level)[0]  # 0.2.9: the stage guard's HP
    return out, total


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


LEVER_RULES = [  # 0.2.7 (playtest brutal B6): common items whose numbers come from the 2014 PHB, not from the card
    (r"\boil\b", r"\b(\d+d\d+|\d+)\s*fire", r"5 fire", "oil: a thrown flask coats the target; if it takes any fire damage before the oil dries (1 minute) it takes an extra 5 fire damage. Poured oil covers a 5-ft square and, if lit, burns for 2 rounds, dealing 5 fire damage to a creature that enters or ends its turn there (PHB / SRD 5.1)"),
    (r"\bcaltrops\b", r"\b\d+d\d+|\b\d+\s*(?:piercing|damage)", r"1 piercing|DC 15", "caltrops: DC 15 DEX save or stop moving and take 1 piercing damage (PHB)"),
    (r"\bball bearings\b", r"\b\d+d\d+", r"DC 10", "ball bearings: DC 10 DEX save or fall prone (PHB)"),
    (r"\bnet\b", r"\bDC\s*\d+", r"DC 10", "net: restrained; DC 10 STR check (or 5 slashing damage to the net) to escape (PHB)"),
    (r"\bholy water\b", r"\b\d+d\d+", r"2d6", "holy water: 2d6 radiant to a fiend or undead on a hit (PHB)"),
    (r"\balchemist'?s fire\b", r"\b\d+d\d+", r"1d4", "alchemist's fire: 1d4 fire at the start of each of its turns until DC 10 DEX to put out (PHB)"),
]


def lever_problems(h, body):
    out = []
    for line in body.splitlines():
        if not re.match(r"^Clever-play levers", line, re.I):
            continue
        for item, num_rx, good_rx, rule in LEVER_RULES:
            for seg in re.split(r"[;.]", line):
                if re.search(item, seg, re.I) and re.search(num_rx, seg, re.I) and not re.search(good_rx, seg, re.I):
                    out.append(f"{h}: lever numbers differ from the PHB for {rule.split(':')[0]}: '{seg.strip()[:80]}' (rule: {rule})")
    return out


def offers_long_rest(text):
    """0.2.9 (N-R3-4): the card offers a long rest; "There is no long rest before the attack" does not count."""
    for m in re.finditer(r"long rest", text, re.I):
        clause = re.split(r"[.;:!?\n]", text[:m.start()])[-1]
        if not re.search(r"\b(no|not|never|without|isn'?t|can'?t|cannot|won'?t|denied|refused)\b", clause, re.I):
            return True
    return False


def validate_card(card_text, sealed_text, canon, party_size=4, tier=None, staged=False, level_override=None):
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
    level = int(level_override or fm.get("party_level", 0) or 0)
    fights_ = [(h_, json.loads(m_.group(1))) for h_, b_ in sealed.items() if h_.startswith("FIGHT_")
               for m_ in [re.search(r"^fight: (\{.*\})\s*$", b_, re.M)] if m_]
    from difficulty import is_set_piece as _isp0
    if any(_isp0(f_) for _, f_ in fights_) and len(fights_) >= 2 and not offers_long_rest(card_text):
        # 0.2.8 D5: a staged set piece after another fight with no long-rest chance stacks the day
        NOTES.append("card: a boss / set piece shares the card with another fight and the card offers no long rest between them; "
                     "the day may total about 1.5x a staged boss (playtest D5). Offer a long-rest chance, or keep the earlier fight Medium")
    for h, body in sealed.items():
        if re.search(r"\belves? (?:are )?immune\b", body, re.I):  # 0.2.8 W2
            errs.append(f"{h}: 'elves immune' is wrong for ghouls: write 'elves can't be paralysed by the claws' (SRD 5.1)")
        if h.startswith("FIGHT_"):
            m = re.search(r"^fight: (\{.*\})\s*$", body, re.M)
            if not m:
                errs.append(f"{h}: no machine-readable fight line")
                continue
            fight = json.loads(m.group(1))
            from difficulty import is_set_piece as _isp
            errs += lever_problems(h, body)
            if fight.get("stages") or (staged and _isp(fight)):
                e_, n_ = stage_problems(h, fight, body, level, party_size, tier, staged)
                errs += e_; NOTES.extend(n_)
                continue
            if not _isp(fight):  # 0.2.8 D7: a regular fight's morale that ends it when one creature falls
                for mline in re.findall(r"Morale[^:\n]*:([^\n]*)", body, re.I):
                    if re.search(r"\bwhen (?:the|its|their) \w+(?: \w+)? (?:drops|falls|dies|is killed)\b[^.]*\b(flee|scatter|rout|break|run)", mline, re.I) \
                            and sum(x.get("count", 1) for x in fight.get("monsters", [])) > 1:
                        NOTES.append(f"{h}: morale ends the fight when one creature falls; the fight may last 1-2 rounds (playtest D7). "
                                     "Let the rest fight on for a round, or tie morale to half the group down")
                        break
            if _isp(fight) and sum(x.get("count", 1) for x in fight.get("monsters", [])) == 1:
                NOTES.append(LONE_BOSS_NOTE.format(h=h, name=fight["monsters"][0]["name"]))
            if any(x.get("arrives") for x in fight.get("monsters", [])):
                errs.append(f"{h}: staggered groups (\"arrives\") are written as stages, so each wave is checked on its own (0.2.7)")
            b = fight_budget(fight, level, party_size)
            t_ = b["thresholds"]
            if not b["ok"]:
                if b["wanted"] == "deadly" and b["adjusted_xp"] > t_["deadly"] * DEADLY_CEILING:
                    errs.append(f"{h}: adjusted XP {b['adjusted_xp']:g} is above the Deadly ceiling "
                                f"({t_['deadly'] * DEADLY_CEILING:g} = 1.3 x Deadly {t_['deadly']}); too strong to stay winnable. Cut foes or stage them")
                else:
                    errs.append(f"{h}: adjusted XP {b['adjusted_xp']:g} is {b['band']}, card wants {b['wanted']} "
                                f"(thresholds {b['thresholds']})")
            if tier == "hard" and not _isp(fight) and b["band"] == "hard" and \
                    (b["adjusted_xp"] - t_["hard"]) < 0.5 * (t_["deadly"] - t_["hard"]):  # 0.2.8 D8
                NOTES.append(f"{h}: {b['adjusted_xp']:g} XP sits in the lower half of Hard; on 'hard' regular fights were walkovers in "
                             f"playtests (84 of 84 won): aim at the top of Hard (about {t_['hard'] + 0.75 * (t_['deadly'] - t_['hard']):g}) or add a second group or a lever")
            if tier:
                from difficulty import allowed, is_set_piece
                ok_bands = allowed(tier, fight)
                if b["band"] not in ok_bands:
                    kind = "set piece" if is_set_piece(fight) else "regular fight"
                    errs.append(f"{h}: {b['band']} ({b['adjusted_xp']:g} XP) does not fit difficulty '{tier}': a {kind} must be "
                                f"{' or '.join(ok_bands)}")
                for label, rx in (("Clever-play levers", r"^Clever-play levers[^:\n]*:\s*\S"), ("Winnable path", r"^Winnable path[^:\n]*:\s*\S")):
                    if not re.search(rx, body, re.M):
                        errs.append(f"{h}: no '{label}:' line (0.2.6: every sealed fight lists its clever-play levers and a winnable path)")
    return errs


def _pinned_before(root, ver):
    """0.2.12: True when the campaign's lifecycle pinned a supplies version older than ver (a tuple), e.g. a campaign built on 0.2.8."""
    lc = read_json(paths(root)["lifecycle"], None) or {}
    v = lc.get("supplies_version")
    try:
        return v is not None and tuple(int(x) for x in str(v).split(".")[:3]) < ver
    except ValueError:
        return False


def built_for_size(root):
    """0.2.10 M2 (owner, 2026-12-12: "Keep them as written ... let them play as is if they want"): the party size the cards
    were written for = living and dead PCs on the sheet + dead PCs moved to 'fallen'. None when there is no state."""
    st = read_json(paths(root)["state"], None)
    if not st:
        return None
    return party_slots(st)


def party_slots(st):
    """0.2.12 (N-R4-1): each party slot counts once. A replacement (pc-add) fills the slot of the PC it replaces, so a death plus a
    replacement never inflates the size the cards were built for. state["party_slots"] is written at init and kept by pc-add;
    campaigns from before 0.2.12 fall back to: sheet + dead fallen - replacements recorded by pc-add (never below the sheet)."""
    if st.get("party_slots"):
        return int(st["party_slots"])
    n_sheet = len(st.get("party", []))
    legacy = n_sheet + sum(1 for f in st.get("fallen", []) if f.get("dead", True)) - len(st.get("pc_adds", []))
    return max(n_sheet, legacy)


def budget_size(root):
    """0.2.10 M2: fight budgets are checked for the size the cards were written for, so a PC death never turns a card
    into a failure. Equal to party_size(root) while nobody has died."""
    b = built_for_size(root)
    n = party_size(root)
    return max(b, n) if b else n


def undersized_warning(root):
    """0.2.10 M2: the warning shown (never a refusal) while fewer PCs live than the cards were written for."""
    b = built_for_size(root)
    n = party_size(root)
    if not b or n >= b:
        return None
    return (f"WARNING: the party is undersized ({n} of {b} PCs). The remaining cards and fights were built for the full party of {b} "
            "and stay as written (no rescale). The party can recruit a replacement character (campaign.py pc-add --sheet FILE --reason \"...\") "
            "or seek resurrection services (paid in game coin, per 5e: e.g. raise dead, or revivify where the setting allows), "
            "or continue as is if they want. The DM offers these options once, in character, then follows the player's choice.")


def card_paths(root, card):
    P = paths(root)
    return P["cards"] / f"card_{card}.md", P["sealed"] / f"card_{card}.md"


def party_size(root):
    """Living PCs (0.2.8 M2: a dead PC still on the sheet no longer counts toward the fight budget)."""
    st = read_json(paths(root)["state"], None)
    if not st:
        return 4
    alive = [c for c in st["party"] if "dead" not in [str(x).strip().lower() for x in c.get("conditions", [])]]
    return len(alive) or len(st["party"])


# 0.2.4 (owner, 1:25 PM): fights per card scale from the interview's story_fight_ratio.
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


def party_level(root):
    """The party's real level from state.json (living members; the lowest if they differ), or None before init."""
    st = read_json(paths(root)["state"], None)
    if not st:
        return None
    lv = [int(c["level"]) for c in st["party"] if c.get("level") and "dead" not in [str(x).lower() for x in c.get("conditions", [])]]
    if not lv:
        lv = [int(m.group(1)) for c in st["party"] for m in [re.match(r"^\s*[A-Za-z]+\s+(\d+)", str(c.get("class", "")))] if m]
    return min(lv) if lv else None


def level_problems(root, card):
    """0.2.7 (playtest M2/B2): before a DM starts, the card's party_level must equal the party's real level."""
    c, _ = card_paths(root, card)
    fm = front_matter(c.read_text(encoding="utf-8")) or {}
    want = int(fm.get("party_level", 0) or 0)
    real = party_level(root)
    if real is None or not want or want == real:
        return []
    return [f"card {card} is written for party level {want}, but the party is level {real} (state.json): run "
            f"`plan_cards.py revise --card {card} --handoff ...` (it sets party_level from the state and re-checks every fight) "
            f"or `rescale.py apply --level {real} --cards {card}`"]


def _crit_option(seg, avg=False):
    """One attack option: dice before a 'save' rider are doubled on a crit, a saving-throw rider's dice are not."""
    tot = 0
    parts = re.split(r"\bsave\b", seg, maxsplit=1, flags=re.I)
    for k, part in enumerate(parts):
        for n, x, m in re.findall(r"(\d+)d(\d+)(?:\s*([+-]\s*\d+))?", part):
            die = (int(x) + 1) / 2 if avg else int(x)
            tot += (2 if k == 0 else 1) * int(n) * die + (int(m.replace(" ", "")) if m else 0)
    return tot


def crit_max(stat, avg=False):
    """0.2.8 D1: the most one hit can do on a crit: every damage die doubled plus modifiers, per attack (riders like 'plus 2d6 poison'
    count). 0.2.9 (easy N2): 'A or B' options are compared, never added; a saving-throw rider ('then save DC 11 CON vs 2d6 poison')
    is not doubled. avg=True gives the average crit instead of the maximum. stat is the srd_data stat line."""
    best = 0
    # 0.2.12 (N-R4-6): "2d6 piercing (1d6 at half HP or less)" is an alternative, never added on top
    stat = re.sub(r"\(([^()]*\b(?:half|bloodied|or less|or fewer|instead)\b[^()]*)\)", r" or \1", str(stat))
    for seg in re.split(r";", str(stat)):
        for opt in re.split(r"\bor\b", seg):
            best = max(best, _crit_option(opt, avg))
    return round(best, 1) if avg else int(best)


def crit_notes(root, sealed_text):
    """0.2.8 D1; 0.2.9 (N-R3-10): one note per fight. Easy/normal: a foe's MAX crit >= the frailest PC's max HP (it can kill a downed
    PC outright). Hard/brutal (experienced players): only when its AVERAGE crit is that big."""
    import srd_data as D
    from difficulty import get_tier
    st = read_json(paths(root)["state"], None)
    if not st:
        return []
    alive = [c for c in st["party"] if "dead" not in [str(x).strip().lower() for x in c.get("conditions", [])]]
    if not alive:
        return []
    frail = min(alive, key=lambda c: c["hp"]["max"])
    use_avg = get_tier(root) in ("hard", "brutal")
    out = []
    for h, body in sealed_sections(sealed_text).items():
        m = re.search(r"^fight: (\{.*\})\s*$", body, re.M)
        if not (h.startswith("FIGHT_") and m):
            continue
        f = json.loads(m.group(1))
        names = {x["name"] for x in f.get("monsters", [])} | {x["name"] for s_ in f.get("stages") or [] for x in s_.get("monsters", [])}
        hits = []
        for n in sorted(names):
            mon = D.MONSTERS.get(n)
            if mon and crit_max(mon.get("stat", ""), use_avg) >= frail["hp"]["max"]:
                hits.append(f"{n} ({'average' if use_avg else 'up to'} {crit_max(mon['stat'], use_avg):g})")
        if hits:
            out.append(f"{h}: one crit from {', '.join(hits)} is at least {frail['name']}'s max HP ({frail['hp']['max']}); a downed PC can die "
                       "outright. Give the party a lever against it or swap it on this difficulty (playtest D1)")
    return out


def named_foe_problems(sealed_text, canon):
    """0.2.8 m13: a named foe in a fight line ("named": "Grall") needs a registry id ("id": "NPC-07") so the DM marks the right one dead."""
    reg = {n["id"] for n in canon.get("npcs", [])}
    out = []
    for h, body in sealed_sections(sealed_text).items():
        m = re.search(r"^fight: (\{.*\})\s*$", body, re.M)
        if not (h.startswith("FIGHT_") and m):
            continue
        f = json.loads(m.group(1))
        for x in list(f.get("monsters", [])) + [y for s_ in f.get("stages") or [] for y in s_.get("monsters", [])]:
            if x.get("named") and x.get("id") not in reg:
                out.append(f"{h}: named foe {x['named']} ({x['name']}) has no registry id; add it to npc_registry.json and put \"id\" on the fight line")
    return sorted(set(out))


def party_thought_problems(card_text, state):
    """0.2.9 (M4 / brutal N3): a 'Party thoughts' line naming a dead or departed PC fails validate (and so the gate), not only revise."""
    if not state:
        return []
    gone = {f_.get("name") for f_ in state.get("fallen", []) if f_.get("name")}
    gone |= {c["name"] for c in state.get("party", []) if "dead" in [str(x).strip().lower() for x in c.get("conditions", [])]}
    living = {c["name"] for c in state.get("party", [])} - gone
    tl = re.search(r"^\s*-?\s*Party thoughts:[^\n]*$", card_text, re.M)
    if not tl or not gone:
        return []
    named = sorted(n_ for n_ in gone if re.search(rf"\b{re.escape(n_)}\b", tl.group(0))
                   or re.search(rf"\b{re.escape(n_.split()[0])}\b", tl.group(0)) and n_.split()[0] not in {x.split()[0] for x in living})
    if not named:
        return []
    return [f"'Party thoughts' names {', '.join(named)} (dead or gone); rewrite it for {', '.join(sorted(living)) or 'the living party'}"]


def validate(root, card, level_override=None):
    NOTES.clear()
    c, s = card_paths(root, card)
    if not c.exists():  # 0.2.8 m3: one line, no traceback
        raise SystemExit(f"ERROR: card {card} is not installed ({c}); install it first (plan_cards.py install --source DIR --cards {card})")
    canon = read_json(paths(root)["canon"] / "npc_registry.json", {"npcs": []})
    sealed_text = s.read_text(encoding="utf-8") if s.exists() else ""
    from difficulty import get_tier, staged_required
    LEGACY_GUARD["on"] = _pinned_before(root, (0, 2, 9))  # 0.2.12 (item 8)
    LEGACY_CEILING["on"] = _pinned_before(root, (0, 2, 12))  # 0.2.12 (item 7)
    errs = validate_card(c.read_text(encoding="utf-8"), sealed_text, canon, budget_size(root), get_tier(root),
                         staged_required(root), level_override)
    errs += travel_problems(root, c.read_text(encoding="utf-8"))
    errs += leak_problems(root, card)
    errs += named_foe_problems(sealed_text, canon)
    NOTES.extend(crit_notes(root, sealed_text))
    st_ = read_json(paths(root)["state"], None) or {}
    errs += party_thought_problems(c.read_text(encoding="utf-8"), st_)
    uw_ = undersized_warning(root)  # 0.2.10 M2 (the owner): a warning, never a refusal; the cards stay as written
    if uw_:
        NOTES.append(uw_)
    try:  # 0.2.8 m10: the welcome hook rules are checked at validate time too (same regex as hook_check.py)
        from hook_check import party_goal, want_problems
        errs += want_problems(party_goal(c.read_text(encoding="utf-8")))
    except ImportError:
        pass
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
                                        budget_size(root)))
        ratio = None
    if ratio:
        fm = front_matter(c.read_text(encoding="utf-8")) or {}
        errs += fight_mix_problems(c.read_text(encoding="utf-8"), sealed_text, ratio, int(fm.get("party_level", 1) or 1),
                                   budget_size(root))
    return errs


def travel_problems(root, card_text):
    """0.2.7 (playtest easy B1): every travel leg on the card resolves on the ride-time chart."""
    import traveltime as TT
    out = []
    sec = re.search(r"^## Travel legs\s*$(.*?)(?=^## |\Z)", card_text, re.M | re.S)
    if not sec or not paths(root)["map_times"].exists():
        return out
    place = r"([A-Z][\w'’]*(?:[ -](?:of |the |on |upon )?[A-Z][\w'’]*)*)"
    for a_, b_ in re.findall(place + r"\s*(?:<->|->|→)\s*" + place, sec.group(1)):
        if TT.route_modes(root, a_, b_) is None:
            out.append(f"travel leg '{a_} -> {b_}' is not on the ride-time chart (shared/map_times.md); add the row "
                       "(traveltime.py add; leave out modes with no route)")
    return out


def leak_problems(root, card):
    """0.2.7 (playtest easy B16): an earlier card's text must not name a later card's fight creatures (the boss type leaked)."""
    P = paths(root)
    me = int(card)
    mine_c, mine_s = card_paths(root, card)
    # 0.2.8 m8: only the player-safe card text is scanned (GM-only sealed text is never shown), and a creature fought on any card up to
    # this one is this card's own (a Worg met on card 01 may be mentioned on card 02)
    text = mine_c.read_text(encoding="utf-8") if mine_c.exists() else ""
    text = "\n".join(l for l in text.splitlines() if "GM-only:" not in l)
    own = set()
    for s0 in sorted(P["sealed"].glob("card_[0-9][0-9].md")):
        if int(s0.stem.split("_")[1]) <= me:
            for body in sealed_sections(s0.read_text(encoding="utf-8")).values():
                own |= fight_names(body)
    out = []
    for s in sorted(P["sealed"].glob("card_[0-9][0-9].md")):
        n = int(s.stem.split("_")[1])
        if n <= me:
            continue
        for body in sealed_sections(s.read_text(encoding="utf-8")).values():
            for name in fight_names(body) - own:
                if re.search(rf"\b{re.escape(name)}s?\b", text, re.I):
                    out.append(f"card {card} names '{name}', a creature first fought on card {n:02d}: that leaks a later card's secret")
    return sorted(set(out))


def fight_names(body):
    m = re.search(r"^fight: (\{.*\})\s*$", body, re.M)
    if not m:
        return set()
    f = json.loads(m.group(1))
    names = {x["name"] for x in f.get("monsters", [])}
    for st in f.get("stages") or []:
        names |= {x["name"] for x in st.get("monsters", [])}
    return names


def tier_mix_problems(root):
    """0.2.6 tolerance check across every installed card: at least half of the regular fights sit in the tier's main band."""
    from difficulty import get_tier, TIERS, is_set_piece
    tier = get_tier(root)
    if not tier:
        return []
    P = paths(root)
    size = budget_size(root)  # 0.2.10 M2
    regular = []
    for s in sorted(P["sealed"].glob("card_[0-9][0-9].md")):
        c = P["cards"] / s.name
        level = int((front_matter(c.read_text(encoding="utf-8")) or {}).get("party_level", 1) or 1) if c.exists() else 1
        for h, body in sealed_sections(s.read_text(encoding="utf-8")).items():
            m = re.search(r"^fight: (\{.*\})\s*$", body, re.M)
            if h.startswith("FIGHT_") and m:
                f = json.loads(m.group(1))
                if not is_set_piece(f) and f.get("monsters") and not f.get("stages"):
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
    cards = {f.name: f for f in sorted((src / "cards").glob("card_[0-9][0-9].md"))}
    sealed = {f.name: f for f in sorted((src / "sealed").glob("card_[0-9][0-9].md"))}
    if level:
        lv = src / f"level{level}"
        for kind, dst in (("cards", cards), ("sealed", sealed)):
            for f in sorted((lv / kind).glob("card_[0-9][0-9].md")) if (lv / kind).is_dir() else []:
                dst[f.name] = f
    if only:
        keep = {f"card_{int(c):02d}.md" for c in only}
        cards = {k: v for k, v in cards.items() if k in keep}
        sealed = {k: v for k, v in sealed.items() if k in keep}
        missing = keep - set(cards)
        if missing:
            raise SystemExit(f"ERROR: the source has no card(s) {sorted(missing)}")
    return cards, sealed


def precheck(root, src, level=None, only=None):
    """0.2.7 (playtest brutal B12): validate the source cards in a scratch copy BEFORE anything is written."""
    import tempfile
    root = Path(root)
    with tempfile.TemporaryDirectory() as td:
        tr = Path(td) / "c"
        if root.exists():
            shutil.copytree(root, tr, ignore=shutil.ignore_patterns("archive", "dm", "qa", "export"), dirs_exist_ok=True)
        return install(tr, src, level, only, force=True)


def install(root, src, level=None, only=None, force=False):
    src = Path(src)
    if not force:
        pre = precheck(root, src, level, only)
        if any(v for v in pre.values()):
            out = {k: (v + ["NOT INSTALLED: fix the source and install again (or --force to install anyway)"] if v else v) for k, v in pre.items()}
            out["_refused"] = True
            return out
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
    names = list(canon["npcs"])
    pty = json.loads((src / "party.json").read_text(encoding="utf-8")) if (src / "party.json").exists() else {"party": []}
    pnames = [c["name"] for c in pty["party"]]
    lore = read_json(P["shared"] / "lore.json")  # a campaign set in an earlier world: new names must stay distinct from its names
    if lore:
        pnames += [n["name"] for n in lore.get("names", []) if n.get("name")]
    problems = []
    for i, n in enumerate(names):
        problems += check_name(n["name"], names[:i] + pnames, family=n.get("family"))
    if problems:
        raise SystemExit("ERROR: canon names refused: " + "; ".join(problems))
    if not only:  # a card-only install never rewrites the canon registry
        atomic_write_json(P["canon"] / "npc_registry.json", canon)
    if not P["map_times"].exists():
        shutil.copyfile(src / "map_times.md", P["map_times"])
    results = {}
    INSTALL_NOTES.clear()
    for f in sorted(P["cards"].glob("card_[0-9][0-9].md")):
        card = f.stem.split("_")[1]
        results[card] = validate(root, card)
        INSTALL_NOTES[card] = list(NOTES)  # 0.2.9 (N-R3-11): install prints the notes too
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
            t_ = f.read_text(encoding="utf-8")
            wanted |= set(re.findall(r"NPC-\d+", t_))
            for n_ in canon["npcs"]:  # 0.2.9 (normal N10): a canon NPC named in the card text (the quest-giver) is on the list too
                if re.search(rf"\b{re.escape(n_['name'])}\b", t_):
                    wanted.add(n_["id"])
    byname = {n["name"].strip().lower(): n for n in shared["npcs"]}
    for n in canon["npcs"]:
        if n["id"] in wanted and n["id"] not in have:
            twin = byname.get(n["name"].strip().lower())
            if twin is not None:  # 0.2.7 (playtest easy B2): a DM registered this canon NPC early under another id; adopt the canon id
                twin.setdefault("aliases", []).append(twin["id"])
                twin["id"] = n["id"]
                for k, v in n.items():
                    if k != "secret" and k not in ("stance", "location", "alive"):
                        twin[k] = v
                continue
            shared["npcs"].append({k: v for k, v in n.items() if k != "secret"})
    atomic_write_json(P["npc_shared"], shared)
    return [n["id"] for n in shared["npcs"]]


def revise(root, card, handoff_path):
    c, _ = card_paths(root, card)
    if not c.exists():
        raise SystemExit(f"ERROR: card {card} is not installed ({c})")
    lc_ = read_json(paths(root)["lifecycle"], None)  # 0.2.8 m6: revise only while the journal says REVISING for this card
    if lc_ and lc_.get("journal"):
        last_ = lc_["journal"][-1]
        if not (last_.get("step") == "REVISING" and last_.get("card") == card):
            raise SystemExit(f"ERROR: revise needs the journal at REVISING for card {card} (now {last_.get('step')} card {last_.get('card')}); "
                             f"run lifecycle.py step REVISING --card {card} first")
    hp_ = Path(handoff_path)
    if not hp_.is_absolute() and not hp_.exists():  # 0.2.7 (playtest easy B5): the documented relative path is under --root
        hp_ = Path(root) / hp_
    h = read_json(hp_)
    if h is None:
        raise SystemExit(f"ERROR: cannot read the handoff {handoff_path} (looked in the current folder and under {root})")
    text = c.read_text(encoding="utf-8")
    loc = h["location"]
    start = f"Starts Day {loc['day']}, {loc['time']}, at {loc['place']} ({loc['region']})."
    tp = loc.get("travel_position")
    if tp:  # 0.2.8 m29: while travelling the start says "on the road", not the town they left
        src_, dst_ = [x.strip() for x in tp["route"].split("->")[:2]] if "->" in tp["route"] else (loc["place"], tp["route"])
        start = (f"Starts Day {loc['day']}, {loc['time']}, on the road from {src_} to {dst_} ({loc['region']}): "
                 f"{round(tp['hours_total'] - tp['hours_elapsed'], 2):g} h of {tp['hours_total']:g} h left {tp['mode']}.")
    new = re.sub(r"(## Start \(player-safe\)\n)Day/time/place come from state\.json\.", rf"\1{start}", text)
    if new == text:
        new = re.sub(r"(## Start \(player-safe\)\n)Starts Day [^\n]*?\.(?: On the road[^\n]*?\.)?(?=\n|$)", lambda m_: m_.group(1) + start, text)
    new = re.sub(r'^status: \w+', "status: revised", new, flags=re.M)
    # 0.2.7 (playtest normal m20): a "Why here" line must not contradict the new start
    new = re.sub(r"^(Why here:)[^\n]*$", rf"\1 the party is at {loc['place']} after the last chapter (see Start).", new, flags=re.M)
    # 0.2.7 (playtest M2/B2): the card's party_level follows the party's real level (state.json)
    real = party_level(root)
    old_level = int((front_matter(new) or {}).get("party_level", 0) or 0)
    if real and old_level and real != old_level:
        new = re.sub(r"^party_level: \d+", f"party_level: {real}", new, count=1, flags=re.M)
    atomic_write_text(c, new)
    note = [f"# Change note card {card} (from handoff {h['card']}, {now_iso(root)})",
            f"- Start set to: {start}"]
    note += [f"- Deviation to honor: {d}" for d in h.get("deviations_from_card", [])]
    note += [f"- Player decision to honor: {d['text']}" for d in h.get("player_decisions", [])]
    note += [f"- Ruling carried forward: {r['text']}" for r in h.get("rulings", [])]
    note += [f"- NPC stance now: {n['name']} = {n['stance'] if str(n.get('stance') or '').strip() else 'no stance recorded'}" for n in h.get("npcs_met", [])]
    # 0.2.8 M4: "Party thoughts" lines must name living party members only
    living = {p_["name"] for p_ in h.get("party", []) if "dead" not in [str(x).strip().lower() for x in p_.get("conditions", [])]}
    gone = {p_["name"] for p_ in h.get("party", [])} - living
    gone |= {f_.get("name") for f_ in h.get("fallen", []) if f_.get("name")}
    tl = re.search(r"^\s*-\s*Party thoughts:[^\n]*$", new, re.M)
    if tl:
        named = sorted(n_ for n_ in gone if re.search(rf"\b{re.escape(n_)}\b", tl.group(0)))
        if named:
            note.append(f"- FIX: 'Party thoughts' names {', '.join(named)}, who are no longer in the party; rewrite it for {', '.join(sorted(living))}")
            NOTES.append(f"card {card}: 'Party thoughts' names {', '.join(named)} (dead or gone); rewrite it for the living party")
    note += [f"- DM error corrected last card: {d.get('text') if isinstance(d, dict) else d} (remedy: {d.get('remedy', '') if isinstance(d, dict) else ''})"
             for d in h.get("dm_errors_corrected", [])]
    note += [f"- Do not invent: {d}" for d in h.get("do_not_invent", [])]
    lv_note = (f"party_level {old_level} -> {real} (state.json)" if real and old_level and real != old_level else f"party level {real or old_level}")
    note.append(f"- Fights re-checked at the party's real level ({lv_note}) by `plan_cards.py validate`; a fight out of band is listed below "
                f"and is fixed with `rescale.py apply --level {real or old_level} --cards {card}` (or by hand).")
    uw_ = undersized_warning(root)  # 0.2.10 M2: the next card stays as written; the note carries the warning
    if uw_:
        note.append("- " + uw_)
    atomic_write_text(paths(root)["qa"] / f"change_{card}.md", "\n".join(note) + "\n")
    keep_ = list(NOTES)
    errs_ = validate(root, card)
    NOTES.extend(n_ for n_ in keep_ if n_ not in NOTES)
    if not any("Party thoughts" in e_ for e_ in errs_):
        errs_ += [n_ for n_ in keep_ if "Party thoughts" in n_]
    return errs_


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("install"); i.add_argument("--source", required=True)
    i.add_argument("--level", type=int, help="use the cards written for this start level where the source has them")
    i.add_argument("--cards", default="", help="comma-separated card numbers to install (default: all)")
    i.add_argument("--force", action="store_true", help="install even when validation fails (the problems are still printed)")
    v = sub.add_parser("validate"); v.add_argument("--card", required=True)
    r = sub.add_parser("revise"); r.add_argument("--card", required=True); r.add_argument("--handoff", required=True)
    b = sub.add_parser("budget"); b.add_argument("--card", required=True)
    sub.add_parser("tier-check")
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    if a.cmd == "install":
        res = install(root, a.source, a.level, [c for c in a.cards.split(",") if c.strip()] or None, force=a.force)
        refused = res.pop("_refused", False)
        bad = {k: v for k, v in res.items() if v}
        if refused:
            print("NOT INSTALLED (validation failed; nothing was written):")
        for k, v in res.items():
            print(f"card {k}: {'OK' if not v else 'PROBLEMS: ' + '; '.join(v)}")
            for n_ in INSTALL_NOTES.get(k, []) if not refused else []:
                print(f"  NOTE: {n_}")
        return 1 if bad else 0
    if a.cmd == "tier-check":
        from difficulty import get_tier
        if not list(paths(root)["sealed"].glob("card_[0-9][0-9].md")):
            print("no cards installed yet (nothing to check)"); return 1
        probs = tier_mix_problems(root)
        print("\n".join(probs) if probs else f"difficulty mix OK ({get_tier(root) or 'no tier: campaign made before 0.2.6'})")
        return 1 if probs else 0
    if a.cmd == "budget":
        c, s = card_paths(root, a.card)
        if not c.exists() or not s.exists():
            print(f"ERROR: card {a.card} is not installed"); return 2
        fm = front_matter(c.read_text(encoding="utf-8"))
        for h, body in sealed_sections(s.read_text(encoding="utf-8")).items():
            m = re.search(r"^fight: (\{.*\})\s*$", body, re.M)
            if m:
                f_ = json.loads(m.group(1))
                if f_.get("stages"):
                    from difficulty import get_tier, staged_required
                    rep_, tot = stage_report(f_, int(fm["party_level"]), budget_size(root))
                    e_, _ = stage_problems(h, f_, body, int(fm["party_level"]), budget_size(root), get_tier(root), staged_required(root))
                    print(h, json.dumps({"stages": rep_, "total_new_xp": tot, "ok": not e_, **({"problems": e_} if e_ else {})}))
                else:
                    print(h, json.dumps(fight_budget(f_, int(fm["party_level"]), budget_size(root))))
        return 0
    NOTES.clear()
    errs = validate(root, a.card) if a.cmd == "validate" else revise(root, a.card, a.handoff)
    note = ("\nNOTES (not blocking):\n  " + "\n  ".join(NOTES)) if NOTES and a.cmd == "validate" else ""
    if errs:
        print("PROBLEMS:\n  " + "\n  ".join(errs) + note); return 1
    print(f"card {a.card} OK" + note); return 0


if __name__ == "__main__":
    sys.exit(main())
