#!/usr/bin/env python3
"""Fight difficulty (0.2.6, the owner 9:47 PM): the campaign's difficulty tier, settings.json "difficulty_tier".

Interview question `difficulty_tier` (Standard and Custom): easy / normal / hard / brutal (default hard). Free-text synonyms map
("deadly", "punishing", "lethal" -> brutal; "challenging", "tough" -> hard; "medium", "standard" -> normal; "casual", "gentle" -> easy).
Each tier maps to DMG 2014 encounter bands (party size x per-character XP thresholds, group multiplier):

  tier     regular fights        set pieces (sealed fight line "set_piece": true or "boss": true)
  easy     Easy (Medium ok)      Medium or Hard
  normal   Medium or Hard        Hard or Deadly
  hard     Hard (Medium ok)      Deadly
  brutal   Hard or Deadly        Deadly
Tolerance: across the campaign at least half of the regular fights sit in the tier's main band (easy: Easy, normal: Medium,
hard: Hard; brutal: Hard or Deadly). Winnable: no fight ever exceeds 1.3 x the Deadly threshold, a card with 2+ fights is never all
Deadly, and every sealed fight lists its clever-play levers and a winnable path (plan_cards.py validate checks all of it).

Staged boss fights (0.2.7, the owner 2026-12-12 "lets add stages to boss fights to make it longer"): every set piece / boss fight
is written as stages in its fight line ("stages": [...]) when settings.json has "staged_bosses": true (all campaigns from 0.2.7).
  tier     stages   each stage's roster        whole fight (new foes + fresh pools, adjusted XP)
  easy     2        Easy, Medium or Hard       at least 1.0 x Hard, at most 1.2 x Deadly        (0.2.8 D1: was 0.75 x Deadly, Medium/Hard)
  normal   2        Hard or Deadly             at least 1.0 x Deadly, at most 1.4 x Deadly      (0.2.9 the owner: was 1.3-1.8)
  hard     3        Hard or Deadly             at least 1.6 x Deadly, at most 1.8 x Deadly      (0.2.9 the owner: floor was 1.4; stage 1 <= 1.0 x Deadly)
  brutal   3        Deadly (<= 1.3 x Deadly)   at least 1.9 x Deadly, at most 2.6 x Deadly
0.2.8 D11 (the owner): an AUTOMATIC boss power-up at each stage change when the party is smashing the boss (POWERUP_RULE, POWERUP_TABLE,
LOOT_UPGRADES below; campaign.py boss-stage applies it, campaign.py boss-loot reads the loot upgrade). A boost counts against the ceiling.
0.2.9 (the owner): smashing = party HP plus healing and spell slots used (no round test); no power-up on easy; boosts may go 20% over
the ceiling; a boss too thin on HP for the next stage heals up to that stage's minimum (a logged boost, counted the same way).
Each stage sits in the tier's set-piece band (the same band a single 0.2.6 set piece used), and the floor is well above one
set piece, so the staged boss is longer (the 0.2.7 simulations check this with dice.py).
A stage's roster = its new foes + foes carried over from earlier stages; no single stage ever passes 1.3 x Deadly. The whole-fight
ceiling stays under the DMG 2014 adventuring-day budget (about 3 x Deadly per day at levels 1-5), so a staged boss with no rest
between stages is still winnable. Staggered groups belong to the stage they arrive in (a regular fight may not stagger groups).

  difficulty.py --root R show
  difficulty.py --root R set brutal --by "player's words"    (logged in shared/settings_log.jsonl)
  difficulty.py parse "make it punishing"                    -> brutal
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import append_jsonl, atomic_write_json, campaign_root, now_iso, paths, read_json  # noqa: E402

TIERS = {
    "easy":   {"regular": ("easy", "medium"), "set_piece": ("medium", "hard"), "main": ("easy",)},
    "normal": {"regular": ("medium", "hard"), "set_piece": ("hard", "deadly"), "main": ("medium",)},
    "hard":   {"regular": ("medium", "hard"), "set_piece": ("deadly",), "main": ("hard",)},
    "brutal": {"regular": ("hard", "deadly"), "set_piece": ("deadly",), "main": ("hard", "deadly")},
}
DEFAULT = "hard"
STAGES = {"easy": 2, "normal": 2, "hard": 3, "brutal": 3}
STAGE_BANDS = {"easy": ("easy", "medium", "hard"), "normal": ("hard", "deadly"), "hard": ("hard", "deadly"), "brutal": ("deadly",)}
LEGACY_TOTAL_CEILING = {"brutal": 2.6}  # 0.2.12: campaigns pinned before 0.2.12 keep the old brutal ceiling, so their written cards still revise
STAGE1_BANDS = {"brutal": ("hard", "deadly")}  # 0.2.12 (item 7): on brutal, stage 1 may be Hard (later stages stay Deadly), so a straight-in party
                                          # is not ground down before stage 2 (the fighter style won 22% of brutal days on 0.2.11)
TOTAL_CEILING = {"easy": 1.2, "normal": 1.4, "hard": 1.8, "brutal": 2.25}  # 0.2.9 (owner, decision 1): normal 1.4 (was 1.8); 0.2.12 (item 7): brutal 2.25 (was 2.6)  # x the Deadly threshold, whole staged fight
TOTAL_FLOOR = {"easy": ("hard", 1.0), "normal": ("deadly", 1.0), "hard": ("deadly", 1.6), "brutal": ("deadly", 1.9)}  # 0.2.9 (owner, decisions 8-9)  # (threshold, factor): the whole staged fight is at least this, well above one set piece, so it is longer
DESCRIBE = {
    "easy": "Easy fights (DMG Easy, some Medium); set pieces Medium or Hard",
    "normal": "Normal fights (DMG Medium or Hard); set pieces Hard or Deadly",
    "hard": "Hard fights (DMG Hard, some Medium); set pieces Deadly",
    "brutal": "Brutal fights (DMG Hard or Deadly); set pieces Deadly (stage 1 may be Hard), each stage never over 1.3x Deadly; always winnable. For experienced players",
}
STAGE1_MAX = {"hard": 1.0}  # 0.2.8 D2: on hard, stage 1 alone is at most this x the Deadly threshold (straight-in wipes in stage 1)
EASY_MAX_HARD_STAGES = 1  # 0.2.8 D1: on easy, at most one stage roster may sit in the Hard band (0.2.9: an error, was a note)
STAGE_WINDOW_MIN_HP_PER_LEVEL = 8  # 0.2.8 D3: a stage that ends on a boss HP trigger should give the party at least 8 x level HP to chew
                                   # through (L3: 24, L5: 40); below that, add fresh_hp or move the trigger (warning)
GUARD_CAP_PER_LEVEL = 8  # 0.2.12 (N-R4-4 / hard N1): the stage guard holds from the moment a stage starts to the end of its first full
                         # round, and throws away at most 8 x level damage per stage change (was 4: focus fire ended stage 1 in round 1)
GUARD_HP_PER_LEVEL = 4  # 0.2.9: guarded HP counted per stage change in the whole-fight XP (the expected loss; r4 sims lost 0-13 per change); that
                        # guarded HP is counted in the whole-fight XP (plan_cards.guard_xp), so the budget sees it
POWERUP_CEILING_ROOM = 0.20  # 0.2.9 (owner, decision 10): boosts (the HP-floor heal too) may go up to 20% over the tier's ceiling
POWERUP_OFF_TIERS = {"easy"}  # 0.2.9 (owner, decision 6): no automatic power-up (and no HP-floor heal) on easy
CRIT_WARN = True  # 0.2.8 D1: validate warns when one foe's max crit (dice doubled + riders) >= the frailest PC's max HP

# ---------- 0.2.8 D11 (the owner 2026-12-12 1:06 PM): automatic boss power-up at stage transitions ----------
# Automatic, never a player or DM choice. At each stage change campaign.py boss-stage checks how the fight is going. If the party
# is smashing the boss (all three below), a boost is rolled on POWERUP_TABLE with dice.py (logged roll id). Otherwise the stage
# stays normal. Every boost is logged in state.json boss_fights[FIGHT].powerups and raises the end loot (LOOT_UPGRADES).
POWERUP_RULE = {  # 0.2.9 (owner, decision 5): party HP plus healing and spell slots used; the round test is gone
    "min_party_hp_pct": 60,   # living party HP now / living party FULL max HP (life drain counts as missing HP), at least this
    "no_pc_at_zero": True,    # no PC at 0 HP (dying or dead) right now
    "max_healing_pct": 25,    # HP healed during this fight (spells, potions, Hit Dice) at most this % of the party's full max HP
    "max_slots_used_pct": 50, # spell slot levels spent since the fight began at most this % of the slot levels the party had then
}
# xp_pct: what the boost is worth, as a share of the next stage's roster XP. It counts against the tier's whole-fight
# ceiling plus POWERUP_CEILING_ROOM (0.2.9: 20% over it): a boost that would pass that is not offered (none fit -> none).
POWERUP_TABLE = [
    {"id": "temp_hp", "text": "the boss gains temporary HP equal to a quarter of its HP maximum", "xp_pct": 0.15},
    {"id": "ac_2", "text": "the boss gains +2 AC until the fight ends", "xp_pct": 0.15},
    {"id": "resistance", "text": "the boss gains resistance to the damage type the party has dealt most (DM states it in narration)", "xp_pct": 0.10},
    {"id": "extra_action", "text": "the boss takes one extra action at the end of each round (one attack or a lair effect, never a second turn of spells)", "xp_pct": 0.25},
    {"id": "minion", "text": "one extra minion joins: the weakest foe type already on the stage roster (one more of it)", "xp_pct": 0.20},
    {"id": "heal", "text": "the boss regains HP equal to 2 x the party level + its CON modifier, once, at the stage change", "xp_pct": 0.10},
]
# Loot upgrade by the number of boosts that fired in the fight (applies on top of the card's written rewards).
LOOT_UPGRADES = [
    (0, "card rewards as written"),
    (1, "+50% coin and one extra consumable (a potion of healing, or a spell scroll of level 1)"),
    (2, "double coin and one uncommon magic item from the SRD (DM picks one that suits the party)"),
    (3, "double coin, one uncommon magic item, and one extra consumable for each boost past the second"),
]


def slot_levels(party, used=False):
    """Total spell slot levels the living party has (used=False: maximum; used=True: spent)."""
    out = 0
    for c in party:
        if any(str(x).strip().lower() == "dead" for x in c.get("conditions", [])):
            continue
        for lv, sl in (c.get("spell_slots") or {}).items():
            try:
                out += int(lv) * int(sl.get("used" if used else "max", 0))
            except (TypeError, ValueError):
                pass
    return out


def powerup_check(party, fight=None):
    """0.2.9: party = state.json party list; fight = the boss_fights record (its "start" snapshot and "healing" counter).
    Returns (smashing: bool, facts: dict). The dead count as at 0 HP. Smashing = party HP >= 60% of full max HP, nobody at 0,
    healing during the fight <= 25% of full max HP, and spell slot levels spent since the fight began <= 50% of what it had."""
    fight = fight or {}
    alive = [c for c in party if not any(str(x).strip().lower() == "dead" for x in c.get("conditions", []))]
    cur = sum(c["hp"]["cur"] for c in alive)
    mx = sum(c["hp"]["max"] + c["hp"].get("drained", 0) for c in alive) or 1  # 0.2.9 (hard N11): drained max HP counts as missing
    pct = round(100.0 * cur / mx, 1)
    down = [c["name"] for c in party if c["hp"]["cur"] <= 0]
    start = fight.get("start") or {}
    healed = int(fight.get("healing", 0))
    heal_pct = round(100.0 * healed / mx, 1)
    had = start.get("slot_levels_left")
    spent_now = slot_levels(party, used=True)
    spent = max(0, spent_now - start.get("slot_levels_used", spent_now))
    slots_pct = round(100.0 * spent / had, 1) if had else 0.0
    facts = {"party_hp_pct": pct, "pcs_at_zero": down, "healing_hp": healed, "healing_pct": heal_pct,
             "slot_levels_spent": spent, "slots_used_pct": slots_pct}
    R = POWERUP_RULE
    ok = (pct >= R["min_party_hp_pct"] and (not down or not R["no_pc_at_zero"])
          and heal_pct <= R["max_healing_pct"] and slots_pct <= R["max_slots_used_pct"])
    return ok, facts


def powerup_why_not(facts):
    R = POWERUP_RULE
    why = []
    if facts["party_hp_pct"] < R["min_party_hp_pct"]:
        why.append(f"party at {facts['party_hp_pct']:g}% HP (< {R['min_party_hp_pct']}%)")
    if facts["pcs_at_zero"]:
        why.append(f"{', '.join(facts['pcs_at_zero'])} at 0 HP")
    if facts["healing_pct"] > R["max_healing_pct"]:
        why.append(f"{facts['healing_hp']} HP healed this fight ({facts['healing_pct']:g}% > {R['max_healing_pct']}%)")
    if facts["slots_used_pct"] > R["max_slots_used_pct"]:
        why.append(f"{facts['slots_used_pct']:g}% of spell slot levels spent (> {R['max_slots_used_pct']}%)")
    return why


NO_REPEAT = {"temp_hp", "resistance", "ac_2", "extra_action", "minion", "heal"}  # 0.2.11 (owner, N13: "No double stack same bonus for bosses"):
# no boost type twice in one fight. An hp_floor heal also rules out "heal" (see powerup_options).
MINION_SKIP_AT = 4  # 0.2.9 (normal rec. 1): no extra minion when the stage already has this many creatures or more


def powerup_options(headroom_xp=None, stage_xp=None, fired=(), stage_creatures=0, boss_can_reach=True):
    """Boosts that still fit under the ceiling (+20% room is in headroom_xp). headroom_xp/stage_xp None = unknown (all offered).
    0.2.11: no boost type twice in one fight (all six types), and no "heal" after an hp_floor heal; no minion when the stage already has 4+ creatures; no extra action when the boss
    can't reach anyone."""
    fired = set(fired)
    if "hp_floor" in fired:  # 0.2.11: a floor heal already happened, so the random pick never adds "heal"
        fired.add("heal")
    out = []
    for p in POWERUP_TABLE:
        if p["id"] in NO_REPEAT and p["id"] in fired:
            continue
        if p["id"] == "minion" and stage_creatures >= MINION_SKIP_AT:
            continue
        if p["id"] == "extra_action" and not boss_can_reach:
            continue
        if headroom_xp is not None and stage_xp is not None and p["xp_pct"] * stage_xp > headroom_xp:
            continue
        out.append(p)
    return out


def loot_upgrade(n):
    n = max(0, int(n))
    best = LOOT_UPGRADES[0][1]
    for k, text in LOOT_UPGRADES:
        if n >= k:
            best = text
    if n > 3:
        best += f" ({n - 2} extra consumables)"
    return best


SYN = [  # checked in order; first match wins
    ("brutal", r"brutal|deadly|punishing|lethal|merciless|savage|nightmare|very hard|extreme|insane|unforgiving|hardcore|\b4\b"),
    ("easy", r"\beasy\b|casual|gentle|relaxed|forgiving|story mode|\blight\b|\blow\b|beginner|\b1\b"),
    ("normal", r"normal|medium|standard|moderate|average|balanced|middle|\b2\b"),
    ("hard", r"\bhard\b|challenging|tough|difficult|real challenge|\b3\b"),
]
NEG = re.compile(r"\b(not|no|never|don'?t|nothing|without|isn'?t)\b[^.,;]{0,20}$")


def parse_tier(text):
    """Map an answer to easy|normal|hard|brutal. Raises ValueError when unclear or when the only match is negated ('not brutal')."""
    s = " ".join(str(text or "").lower().replace("’", "'").split())
    if s in TIERS:
        return s
    hits = []
    for tier, rx in SYN:
        for m in re.finditer(rx, s):
            if NEG.search(s[:m.start()]):
                continue  # "not too brutal" does not pick brutal
            hits.append((m.start(), tier))
    tiers = {t for _, t in hits}
    if len(tiers) == 1:
        return tiers.pop()
    if len(tiers) > 1:
        raise ValueError(f"'{text}' names more than one difficulty ({', '.join(sorted(tiers))}); ask: easy, normal, hard or brutal?")
    raise ValueError(f"could not read a difficulty (easy, normal, hard or brutal) from '{text}'; ask again")


def staged_required(root):
    """True for campaigns made from 0.2.7 on (settings.json "staged_bosses": true)."""
    return bool((read_json(Path(root) / "settings.json", {}) or {}).get("staged_bosses"))


def get_tier(root):
    """settings.json difficulty_tier; None for campaigns made before 0.2.6 (no tier check for them)."""
    v = (read_json(Path(root) / "settings.json", {}) or {}).get("difficulty_tier")
    return v if v in TIERS else None


def is_set_piece(fight):
    return bool(fight.get("set_piece") or fight.get("boss"))


def allowed(tier, fight):
    return TIERS[tier]["set_piece" if is_set_piece(fight) else "regular"]


def set_tier(root, value, by):
    t = parse_tier(value)
    p = Path(root) / "settings.json"
    s = read_json(p, {}) or {}
    before = s.get("difficulty_tier")
    s["difficulty_tier"] = t
    atomic_write_json(p, s)
    append_jsonl(paths(root)["shared"] / "settings_log.jsonl", {"at": now_iso(root), "key": "difficulty_tier", "before": before, "after": t, "by": by})
    return before, t


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("show")
    st = sub.add_parser("set"); st.add_argument("tier"); st.add_argument("--by", required=True)
    pa = sub.add_parser("parse"); pa.add_argument("text")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "parse":
            print(parse_tier(a.text)); return 0
        root = campaign_root(a.root)
        if a.cmd == "show":
            t = get_tier(root)
            print(f"difficulty_tier {t}: {DESCRIBE[t]}" if t else f"difficulty_tier not set (campaign made before 0.2.6): {DESCRIBE[DEFAULT]}")
        else:
            b, t = set_tier(root, a.tier, a.by)
            print(f"difficulty_tier {b} -> {t}: {DESCRIBE[t]}. Cards already written keep their fights; re-check them with plan_cards.py validate.")
    except ValueError as ex:
        print(f"ERROR: {ex}", file=sys.stderr); return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
