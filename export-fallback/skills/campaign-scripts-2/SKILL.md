---
name: campaign-scripts-2
description: Packed source of the Campaign Builder scripts, part 2 of 20. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 2 of 20)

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

<!-- FILE: scripts/campaign.py sha256=d3f00d7cf01e5f9db199c37843ca8e77ffd4a296994002d7afa2c603493725d8 part=1/2 -->
~~~~~~python
#!/usr/bin/env python3
"""Campaign state store. The ONLY way state changes. Atomic writes, a change log line per change,
and check-state after every change. Counts and facts come from here, never from memory.

Party/shared:  init, status, session --brief, check-state, snapshot
Characters:    hp, use-item, item-add, item-remove, slot, feature [--restore], condition, gold, rest, levelup, hd
               levelup CHAR --to-level 4 --asi STR+2 [--feat X] [--cantrip X] [--add-spells a,b] [--prepare a,b] [--hp rolled --hp-roll R-0042]
                 (0.2.7: recomputes level, proficiency, ability mods, saves, skills, attacks, DCs, slots, features, crit range, Sneak Attack,
                 Hit Dice; prints every change. --slots "1:4,2:2" overrides slots. Old form --class-label/--hp-max-add still works.)
               hd CHAR --roll R-0042        spend Hit Dice on a short rest (the roll is "NdX+CON*N", rolled with dice.py first)
               rest long [--until 7]        one long rest per 24 in-game hours; prints the wake time
               condition CHAR remove dead --dm-error "why" --hp N | --revived "Revivify, R-0101"
               pc-retire CHAR --reason "..."  /  pc-add --sheet FILE --reason "..."   (death and replacement: CB-DM-DEATH-AND-RETCON)
               clock-back HOURS --dm-error "why"   (the only way the clock moves back: a DM error, logged)
Party:         gold shared 2gp5sp --spend (gp/sp/cp, exact; plain number = gp), supply, mount-add, mount-remove,
               loose-gear-drop (item-add of a loose item takes it off the loose list by itself;
               item-remove drops an equipment row at qty 0)
               hp-max-reduce CHAR N --source "Wight life drain, R-0042"   (0.2.8 M1: max HP loss; a long rest restores it)
               stabilize CHAR --roll R-0042 | --by "Spare the Dying" | --by "Medicine DC 10, R-0043"   (0.2.8 m22)
Bosses:        boss-stage FIGHT STAGE --card NN --boss-hp N --rounds N   (0.2.8 m40 + D11: records the stage and boss HP in state,
                 and at a stage change rolls the automatic power-up when the party is smashing the boss; difficulty.py POWERUP_*)
               boss-loot FIGHT      (0.2.8 D11: the loot upgrade for the power-ups that fired; add it to the card's rewards)
               boss-end FIGHT --outcome won|fled|lost   (closes the fight record)
World:         clock, travel-start, travel-progress, move, npc-add, npc-meet, npc-update, thread-add, thread-close
Card notes:    note <kind> TEXT   (kinds: decision, ruling, dm_error, deviation, do_not_invent, tone, sealed_seen)
"""
import argparse
import copy
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import (append_jsonl, atomic_write_json, campaign_root, ensure_layout, now_iso,  # noqa: E402
                       paths, read_json, read_jsonl, sha256_file, sha256_text)

NOTE_KINDS = {
    "decision": "player_decisions", "ruling": "rulings", "dm_error": "dm_errors_corrected",
    "deviation": "deviations_from_card", "do_not_invent": "do_not_invent", "tone": "tone_notes",
    "sealed_seen": "sealed_in_play",
}
COIN_RE = __import__("re").compile(r"(\d+)\s*(gp|sp|cp)", __import__("re").I)
COIN_CP = {"gp": 100, "sp": 10, "cp": 1}


CONSUMABLE = re.compile(r"\b(potion|scroll|elixir|philter|philtre)\b", re.I)  # 0.2.9: loot that use-item spends


def parse_coin(text):
    """'2gp5sp' -> 250 (copper). A plain integer means gp. Never rounds: 2 gp 5 sp is exactly 250 cp."""
    s = str(text).strip().lstrip("+-")
    if s.isdigit():
        return int(s) * 100
    hits = COIN_RE.findall(s)
    if not hits or COIN_RE.sub("", s).replace(",", "").strip():
        raise SystemExit(f"ERROR: cannot read amount '{text}'. Use e.g. 3gp, 5sp, 2gp5sp, or a whole number of gp")
    return sum(int(n) * COIN_CP[u.lower()] for n, u in hits)


def coin_total_cp(d):
    return d.get("gold", 0) * 100 + d.get("sp", 0) * 10 + d.get("cp", 0)


def set_coin_total(d, cp):
    d["gold"], rest = divmod(cp, 100)
    sp, c = divmod(rest, 10)
    for k, v in (("sp", sp), ("cp", c)):
        if v:
            d[k] = v
        else:
            d.pop(k, None)


def coin_label(d):
    out = f"{d.get('gold', 0)} gp"
    if d.get("sp"):
        out += f" {d['sp']} sp"
    if d.get("cp"):
        out += f" {d['cp']} cp"
    return out


PRONOUN_GENDER = {"he/him": "male", "she/her": "female", "they/them": "nonbinary"}


def time_label(hour):
    h = hour % 24
    if 5 <= h < 7:
        return "dawn"
    if 7 <= h < 11:
        return "morning"
    if 11 <= h < 14:
        return "midday"
    if 14 <= h < 17:
        return "afternoon"
    if 17 <= h < 20:
        return "dusk"
    return "night"


class Store:
    def __init__(self, root):
        self.root = Path(root)
        self.p = paths(root)

    # ---------- io ----------
    def load(self):
        s = read_json(self.p["state"])
        if s is None:
            raise SystemExit("ERROR: no state.json; run init first")
        return s

    def notes(self):
        return read_json(self.p["notes"], None) or empty_notes()

    def save(self, state, op, args, before_sha):
        problems = check_state(state, self.npcs())
        if problems:
            raise SystemExit("ERROR: change refused, state would be invalid:\n  " + "\n  ".join(problems))
        prev_clock = self.load()["location"]["clock_hours"] if self.p["state"].exists() else None
        if prev_clock is not None and state["location"]["clock_hours"] < prev_clock and op != "clock-back":
            raise SystemExit("ERROR: change refused, the clock never moves backward")
        atomic_write_json(self.p["state"], state)
        append_jsonl(self.p["state_log"], {"at": now_iso(self.root), "op": op, "args": args,
                                           "before": before_sha, "after": sha256_file(self.p["state"])})

    def npcs(self):
        return read_json(self.p["npc_shared"], {"npcs": []})["npcs"]

    def char(self, state, cid):
        for c in state["party"]:
            if c["id"] == cid.lower():
                return c
        raise SystemExit(f"ERROR: no character '{cid}'. Party: {', '.join(c['id'] for c in state['party'])}")


def empty_notes():
    return {"player_decisions": [], "rulings": [], "dm_errors_corrected": [], "deviations_from_card": [],
            "do_not_invent": [], "tone_notes": "", "sealed_in_play": []}


def check_state(state, npcs=None):
    """Invariants. Returns a list of problems (empty = OK)."""
    out = []
    for c in state.get("party", []):
        n = c.get("name", c.get("id"))
        hp = c.get("hp", {})
        if not (0 <= hp.get("cur", -1) <= hp.get("max", -1)):
            out.append(f"{n}: HP {hp.get('cur')}/{hp.get('max')} out of range")
        if hp.get("temp", 0) < 0:
            out.append(f"{n}: negative temp HP")
        if is_dead(c) and hp.get("cur", 0) > 0:
            out.append(f"{n}: dead but HP {hp.get('cur')}/{hp.get('max')} (the dead stay at 0 HP)")
        lab = __import__("re").match(r"^\s*[A-Za-z]+\s+(\d+)", str(c.get("class", "")))
        if lab and c.get("level") is not None and int(lab.group(1)) != int(c["level"]):
            out.append(f"{n}: level {c['level']} but class label '{c.get('class')}' (run levelup, never edit by hand)")
        hd = c.get("hit_dice")
        if hd and not (0 <= hd.get("cur", -1) <= hd.get("max", -1)):
            out.append(f"{n}: Hit Dice {hd.get('cur')}/{hd.get('max')} out of range")
        if c.get("pronouns") not in PRONOUN_GENDER:
            out.append(f"{n}: pronouns missing or unknown ({c.get('pronouns')})")
        for lvl, s in (c.get("spell_slots") or {}).items():
            if not (0 <= s.get("used", -1) <= s.get("max", -1)):
                out.append(f"{n}: level {lvl} slots used {s.get('used')}/{s.get('max')}")
        for f in c.get("limited_use", []):
            if not (0 <= f.get("uses", -1) <= f.get("max", -1)):
                out.append(f"{n}: {f.get('name')} uses {f.get('uses')}/{f.get('max')}")
        for it in c.get("single_use_items", []):
            ch = it.get("charges", -1)
            if ch < 0 or ch > it.get("max", 0):
                out.append(f"{n}: {it.get('name')} charges {ch}/{it.get('max')}")
            if (ch == 0) != bool(it.get("expended", False)):
                out.append(f"{n}: {it.get('name')} has {ch} charges but expended={it.get('expended', False)}")
        allowed = c.get("spell_list")
        if allowed is not None:
            bad = [s for s in c.get("prepared_spells", []) if s not in allowed]
            if bad:
                out.append(f"{n}: prepared spells not on this sheet's list: {', '.join(bad)}")
        if c.get("gold", 0) < 0 or c.get("sp", 0) < 0 or c.get("cp", 0) < 0:
            out.append(f"{n}: negative gold")
        if c.get("sp", 0) > 9 or c.get("cp", 0) > 9:
            out.append(f"{n}: sp/cp must be normalised (0-9)")
        for eq in c.get("equipment", []):
            if eq.get("qty", 0) < 0:
                out.append(f"{n}: negative quantity of {eq.get('name')}")
            if eq.get("qty", 0) == 0:
                out.append(f"{n}: {eq.get('name')} is at qty 0 (drop the row with item-remove)")
    ps = state.get("party_shared", {})
    if ps.get("gold", 0) < 0 or ps.get("sp", 0) < 0 or ps.get("cp", 0) < 0:
        out.append("shared gold negative")
    if ps.get("sp", 0) > 9 or ps.get("cp", 0) > 9:
        out.append("shared sp/cp must be normalised (0-9)")
    for k, v in (ps.get("supplies") or {}).items():
        if v < 0:
            out.append(f"shared supply {k} negative")
    loc = state.get("location", {})
    if loc.get("day", 0) < 1:
        out.append("day must be >= 1")
    tp = loc.get("travel_position")
    if tp and not (0 <= tp.get("hours_elapsed", -1) <= tp.get("hours_total", -1)):
        out.append("travel position hours out of range")
    for npc in npcs or []:
        g = PRONOUN_GENDER.get(npc.get("pronouns"))
        if g is None:
            out.append(f"NPC {npc.get('id')} {npc.get('name')}: no pronouns on file")
        elif npc.get("gender") and npc["gender"] != g and npc["gender"] != "nonbinary":
            out.append(f"NPC {npc.get('id')} {npc.get('name')}: gender {npc['gender']} vs pronouns {npc['pronouns']}")
    return out



SEALED_ID_RE = re.compile(r"\b(?:FIGHT|SCENE|CLUE|SECRET|NPC_SECRET|TWIST|REVEAL|STAGE)_[0-9]{2}(?:_[A-Z0-9]+)*\b")


def end_buff(c, b_):
    """0.2.9: a buff ends: its max-HP bonus comes off (current HP never above the new max)."""
    c["buffs"] = [x for x in c.get("buffs", []) if x is not b_]
    if b_.get("max_hp"):
        c["hp"]["max"] -= b_["max_hp"]
        c["hp"]["cur"] = min(c["hp"]["cur"], c["hp"]["max"])


def expire_buffs(state):
    """Buffs whose time ran out end when the clock passes them."""
    for c in state.get("party", []):
        for b_ in list(c.get("buffs", [])):
            if b_.get("until_clock") is not None and state["location"]["clock_hours"] >= b_["until_clock"] - 1e-6:
                end_buff(c, b_)


def is_dead(c):
    return any(str(x).strip().lower() == "dead" for x in c.get("conditions", []))

def status_block(state, npcs=None):
    companions = [n["name"] for n in (npcs or []) if n.get("alive", True) and str(n.get("location", "")).strip().lower().startswith(("with party", "with the party"))]
    loc = state["location"]
    head = f"Day {loc['day']} · {time_label(loc['hour'])} · {loc['place']}"
    tp = loc.get("travel_position")
    if tp:
        left = tp["hours_total"] - tp["hours_elapsed"]
        dest = tp["route"].split("->")[-1].strip()
        if tp["hours_elapsed"] > 0:  # 0.2.7 (playtest easy B11): on the road, not still in the town they left
            src = tp["route"].split("->")[0].strip()
            head = f"Day {loc['day']} · {time_label(loc['hour'])} · on the road {src} -> {dest} ({left:g} h to go {_mode_word(tp['mode'])})"
        else:
            head += f" (heading: {dest}, {left:g} h {_mode_word(tp['mode'])})"
    def _hp(c):  # 0.2.8 M1 (drained max HP) and m21 (Hit Dice)
        s_ = f"{c['name']} {c['hp']['cur']}/{c['hp']['max']}"
        if c["hp"].get("drained"):
            s_ += f" (drained {c['hp']['drained']})"
        if c["hp"].get("temp") and not is_dead(c):  # 0.2.9 (hard N8): temp HP shows
            s_ += f" (+{c['hp']['temp']} temp)"
        if is_dead(c):
            return s_ + " (dead)"
        if c["hp"]["cur"] == 0:
            s_ += " (stable)" if "stable" in [str(x).lower() for x in c.get("conditions", [])] else " (dying)"
        hd_ = c.get("hit_dice")
        if hd_:
            s_ += f" HD {hd_['cur']}/{hd_['max']}"
        return s_
    hp = " · ".join(_hp(c) for c in state["party"])
    gold = coin_label(state["party_shared"])
    names = ", ".join(c["name"] + (" (dead)" if is_dead(c) else "") for c in state["party"])
    extras = [f"{m['name']} the {m['type']}" for m in state["party_shared"].get("mounts", [])]
    party = f"Party: {names}" + (f" (+ {', '.join(extras)})" if extras else "")
    if companions:  # 0.2.7 (playtest brutal B9): NPCs travelling with the party stay on screen
        party += " · With: " + ", ".join(companions)
    return f"{head}\n{hp} · {gold}\n{party}"


def _mode_word(mode):
    return {"foot": "on foot", "horse": "by horse", "cart": "by cart"}.get(mode, mode)


def advance_clock(state, hours):
    if hours < 0:
        raise SystemExit("ERROR: the clock never moves backward")
    loc = state["location"]
    loc["clock_hours"] += hours
    total = loc["hour"] + hours
    loc["day"] += int(total // 24)
    loc["hour"] = total % 24
    loc["time"] = time_label(loc["hour"])
    expire_buffs(state)  # 0.2.9: Aid / Mage Armor end on time



# ---------- 0.2.7 level-up (playtest M1/B1/B3) ----------
from levelup import ASI_RX, ensure_hit_dice, level_up, parse_slots  # noqa: E402,F401  (0.2.7)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init"); i.add_argument("--party", required=True); i.add_argument("--campaign-id", required=True)
    i.add_argument("--region", default=""); i.add_argument("--place", default=""); i.add_argument("--day", type=int, default=1)
    i.add_argument("--hour", type=float, default=8)
    sub.add_parser("status")
    se = sub.add_parser("session"); se.add_argument("--brief", action="store_true")
    sub.add_parser("check-state")
    sn = sub.add_parser("snapshot"); sn.add_argument("label")
    g = sub.add_parser("get"); g.add_argument("what", help="char id, 'shared', 'location', 'npcs', or 'lore' (a campaign set in an earlier campaign's world)")
    g.add_argument("section", nargs="?", help="lore only: setting, places, npcs, factions, history, items, old_hooks, legend, canon_facts, names, gap, ride_time_chart")
    h = sub.add_parser("hp"); h.add_argument("char"); h.add_argument("delta", type=int); h.add_argument("--temp", action="store_true")
    h.add_argument("--crit", action="store_true", help="0.2.9: damage to a PC already at 0 HP came from a critical hit (2 death-save failures)")
    ds_ = sub.add_parser("death-save"); ds_.add_argument("char"); ds_.add_argument("--roll", required=True, help="0.2.9: the d20 death saving throw roll id")
    wc_ = sub.add_parser("wipe-choice"); wc_.add_argument("--choice", required=True, choices=["new-party", "captive", "end"])
    wc_.add_argument("--by", required=True, help="the player's words")
    bfa = sub.add_parser("buff-add"); bfa.add_argument("char"); bfa.add_argument("name")
    bfa.add_argument("--max-hp", type=int, default=0, help="Aid: +5 max HP (and current HP)"); bfa.add_argument("--ac", type=int, help="the character's new AC while it lasts, not a bonus (Mage Armor: 13+DEX, e.g. 16; Shield of Faith: current AC + 2)")
    bfa.add_argument("--hours", type=float, help="how long it lasts (Aid 8, Mage Armor 8, Shield of Faith 1/6 = 10 min)")
    bfe = sub.add_parser("buff-end"); bfe.add_argument("char"); bfe.add_argument("name")
    u = sub.add_parser("use-item"); u.add_argument("char"); u.add_argument("item")
    ia = sub.add_parser("item-add"); ia.add_argument("char"); ia.add_argument("item"); ia.add_argument("--charges", type=int)
    ia.add_argument("--qty", type=int, default=1); ia.add_argument("--consumed-when", default="used")
    ir = sub.add_parser("item-remove"); ir.add_argument("char"); ir.add_argument("item"); ir.add_argument("--qty", type=int, default=1, help="how many (0 = all of them)")
    ir.add_argument("--all", action="store_true", help="drop every one (same as --qty 0)")
    sl = sub.add_parser("slot"); sl.add_argument("char"); sl.add_argument("level"); sl.add_argument("--restore", action="store_true")
    fe = sub.add_parser("feature"); fe.add_argument("char"); fe.add_argument("name"); fe.add_argument("--restore", action="store_true")
    co = sub.add_parser("condition"); co.add_argument("char"); co.add_argument("action", choices=["add", "remove"]); co.add_argument("cond")
    co.add_argument("--dm-error", default="", help="removing 'dead': the DM error being undone (logged)")
    co.add_argument("--hp", type=int, help="removing 'dead' after a DM error: the HP the character really had")
    co.add_argument("--revived", default="", help="removing 'dead' by magic: the spell and its roll/slot, e.g. 'Revivify, slot 3'")
    hdp = sub.add_parser("hd"); hdp.add_argument("char"); hdp.add_argument("--roll", required=True, help="roll id of the Hit Dice roll, e.g. R-0042 (notation NdX+CONxN)")
    pr = sub.add_parser("pc-retire"); pr.add_argument("char"); pr.add_argument("--reason", required=True)
    pa_ = sub.add_parser("pc-add"); pa_.add_argument("--sheet", required=True, help="JSON file with one party_build sheet (or {'party':[sheet]})")
    pa_.add_argument("--reason", required=True)
    hmr = sub.add_parser("hp-max-reduce"); hmr.add_argument("char"); hmr.add_argument("amount", type=int)
    hmr.add_argument("--source", required=True, help="what drained it and the damage roll, e.g. 'Wight life drain, R-0042'")
    stb = sub.add_parser("stabilize"); stb.add_argument("char"); stb.add_argument("--roll", default="", help="the death save / Medicine roll id")
    stb.add_argument("--by", default="", help="how: 'three death saves', 'Spare the Dying', 'Medicine DC 10'")
    bs = sub.add_parser("boss-stage"); bs.add_argument("fight", help="sealed heading, e.g. FIGHT_03_A"); bs.add_argument("stage", type=int)
    bs.add_argument("--card", default="", help="card number, e.g. 03 (for the ceiling check)"); bs.add_argument("--boss-hp", type=int)
    bs.add_argument("--rounds", type=int, help="rounds the stage that just ended lasted (logged only; 0.2.9: the power-up no longer uses it)")
    bs.add_argument("--boss-cant-reach", action="store_true", help="0.2.9: the boss can reach nobody right now (no extra-action boost)")
    bs.add_argument("--forced", type=int, help="testing only: force the table roll")
    bl = sub.add_parser("boss-loot"); bl.add_argument("fight")
    be = sub.add_parser("boss-end"); be.add_argument("fight"); be.add_argument("--outcome", choices=["won", "fled", "lost"], required=True)
    cb_ = sub.add_parser("clock-back"); cb_.add_argument("hours", type=float); cb_.add_argument("--dm-error", required=True)
    go = sub.add_parser("gold"); go.add_argument("who", help="'shared' or a character id")
    go.add_argument("amount", help="3, 3gp, 5sp, 2gp5sp (a plain number is gp; negative numbers also work)")
    go.add_argument("--spend", action="store_true", help="subtract the amount (use this with gp/sp/cp amounts)")
    mad = sub.add_parser("mount-add"); mad.add_argument("name"); mad.add_argument("type"); mad.add_argument("--carrying", default="")
    mrm = sub.add_parser("mount-remove"); mrm.add_argument("name"); mrm.add_argument("--reason", required=True)
    lgd = sub.add_parser("loose-gear-drop"); lgd.add_argument("item"); lgd.add_argument("--reason", required=True)
    sp = sub.add_parser("supply"); sp.add_argument("name"); sp.add_argument("delta", type=int)
    re_ = sub.add_parser("rest"); re_.add_argument("kind", choices=["short", "long"])
    re_.add_argument("--until", type=float, help="long rest: the hour they wake (rest lasts at least 8 h)")
    lv = sub.add_parser("levelup"); lv.add_argument("char")
    lv.add_argument("--to-level", type=int, help="the new level (one level at a time); default: current + 1")
    lv.add_argument("--class-label", help="older form; the level is read from it (e.g. 'Fighter 4')")
    lv.add_argument("--hp-max-add", type=int, help="explicit HP gain (overrides --hp)")
    lv.add_argument("--hp", choices=["average", "rolled"], default="average", help="5e: take the average or roll the Hit Die")
    lv.add_argument("--hp-roll", help="with --hp rolled: the dice.py roll id of the 1dX Hit Die")
    lv.add_argument("--asi", default="", help="level 4: STR+2 or DEX+1,CON+1 (the player's choice)")
    lv.add_argument("--feat", default="", help="level 4: a feat instead of --asi (the player's choice)")
    lv.add_argument("--cantrip", action="append", default=[], help="a new cantrip when the level grants one (repeatable)")
    lv.add_argument("--prepare", default="", help="comma list: the full prepared list (clerics: besides domain spells)")
    lv.add_argument("--slots", default="", help='override slot maxima: "1:4,2:2" (or JSON {"1":4,"2":2})')
    lv.add_argument("--add-spells", default="", help="wizard: spells copied into the book this level (comma list)")
    cl = sub.add_parser("clock"); cl.add_argument("hours", type=float)
    ts = sub.add_parser("travel-start"); ts.add_argument("dest"); ts.add_argument("--hours", type=float, required=True)
    ts.add_argument("--mode", choices=["foot", "horse", "cart"], required=True)
    ts.add_argument("--partial", action="store_true", help="a leg that stops part-way (hours may differ from the chart)")
    ts.add_argument("--new-route", action="store_true", help="0.2.9: a route not on the ride-time chart (add it to the chart with traveltime.py add as well)")
    tpp = sub.add_parser("travel-progress"); tpp.add_argument("hours", type=float)
    tpp.add_argument("--stop", action="store_true", help="0.2.9: the party stops here, on the road (the leg ends short of the destination)")
    mv = sub.add_parser("move"); mv.add_argument("place"); mv.add_argument("--region")
    na = sub.add_parser("npc-add"); na.add_argument("id"); na.add_argument("name"); na.add_argument("--pronouns", required=True)
    na.add_argument("--role", required=True); na.add_argument("--stat-ref", default="commoner"); na.add_argument("--location", default="")
    na.add_argument("--family", default="", help="shared family surname (a relative of a registered NPC may share it)")
    nm = sub.add_parser("npc-meet"); nm.add_argument("id")
    nu = sub.add_parser("npc-update"); nu.add_argument("id"); nu.add_argument("--stance"); nu.add_argument("--location")
    nu.add_argument("--alive", choices=["true", "false"])
    ta = sub.add_parser("thread-add"); ta.add_argument("id"); ta.add_argument("text")
    ta.add_argument("--type", choices=["main", "side"], default="side", help="copy it from the card's seed: 'Thread T-01 (main)' -> --type main")
    ta.add_argument("--due-day", type=int)
    tc = sub.add_parser("thread-close"); tc.add_argument("id")
    no = sub.add_parser("note"); no.add_argument("kind", choices=sorted(NOTE_KINDS)); no.add_argument("text")
    no.add_argument("--remedy", default=""); no.add_argument("--ref", default="")
    sub.add_parser("notes-reset")
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    st = Store(root)
    P = st.p

    if a.cmd == "init":
        ensure_layout(root)
        if P["state"].exists():
            raise SystemExit("ERROR: state.json exists; refusing to overwrite (archive it first)")
        party = read_json(a.party)
        state = {
            "schema_version": 1, "campaign_id": a.campaign_id,
            "party": party["party"], "party_shared": party.get("party_shared", {"gold": 0}),
            "location": {"region": a.region, "place": a.place, "day": a.day, "hour": a.hour,
                         "time": time_label(a.hour), "clock_hours": 0, "travel_position": None},
            "open_threads": [], "npcs_met": [],
            "party_slots": len(party["party"]),  # 0.2.12 (N-R4-1): the party size the cards are built for; a replacement fills a slot
        }
        problems = check_state(state)
        if problems:
            raise SystemExit("ERROR: party invalid:\n  " + "\n  ".join(problems))
        atomic_write_json(P["state"], state)
        atomic_write_json(P["notes"], empty_notes())
        if not P["rulings"].exists():  # 0.2.7 (playtest m17): startup step 2 reads it, so it exists from the start
            P["rulings"].parent.mkdir(parents=True, exist_ok=True)
            P["rulings"].write_text("# Rulings (campaign-wide; ids RL-001 and up)\n", encoding="utf-8")
        append_jsonl(P["state_log"], {"at": now_iso(root), "op": "init", "args": vars(a) | {"root": str(root)},
                                      "before": None, "after": sha256_file(P["state"])})
        print(status_block(state))
        return 0

    if a.cmd == "status":
        print(status_block(st.load(), st.npcs())); return 0
    if a.cmd == "session":
        s = st.load()
        print(status_block(s, st.npcs()))
        for k_, v_ in (s.get("boss_fights") or {}).items():  # 0.2.8 m40: a boss fight in progress (DM-side only)
            if not v_.get("outcome"):
                print(f"Boss fight {k_}: stage {v_['stage']}" + (f", boss HP {v_['boss_hp']}" if v_.get("boss_hp") is not None else "")
                      + f", power-ups {len(v_.get('powerups', []))}")
        tp_ = s["location"].get("travel_position")
        if tp_:  # 0.2.8 m28/m31: the clock and the location move only with travel-progress
            print(f"On the road: run travel-progress HOURS as time passes (the clock and the place do not move by themselves)")
        for t in s["open_threads"]:
            due = f" (due Day {t['due_day']})" if t.get("due_day") else ""
            print(f"- [{t['type']}] {t['id']}: {t['text']}{due}")
        try:  # 0.2.12 (N-R4-5): shown during the card too
            from plan_cards import undersized_warning
            uw_ = undersized_warning(root)
            if uw_:
                print(uw_)
        except Exception:  # noqa: BLE001
            pass
        if not a.brief:
            print(json.dumps(st.notes(), indent=2))
        return 0
    if a.cmd == "check-state":
        problems = check_state(st.load(), st.npcs())
        log = read_jsonl(P["state_log"])
        if log and log[-1]["after"] != sha256_file(P["state"]):
            problems.append("state.json changed outside campaign.py (hash differs from last log line)")
        if problems:
            print("PROBLEMS:\n  " + "\n  ".join(problems)); return 1
        print("check-state OK"); return 0
    if a.cmd == "snapshot":
        s = st.load()
        dst = P["archive"] / f"state_{a.label}.json"
        atomic_write_json(dst, s); print(f"snapshot {dst}"); return 0
    if a.cmd == "get":
        s = st.load()
        if a.what == "shared":
            print(json.dumps(s["party_shared"], indent=2))
        elif a.what == "location":
            print(json.dumps(s["location"], indent=2))
        elif a.what == "npcs":
            print(json.dumps(st.npcs(), indent=2))
        elif a.what == "lore":
            lore = read_json(P["shared"] / "lore.json")
            if lore is None:
                raise SystemExit("ERROR: this campaign has no earlier-world lore (shared/lore.json). Only the player-visible lore is ever here.")
            if not a.section:
                print(json.dumps({"sections": sorted(k for k in lore if k not in ("schema", "layer")), "gap": lore.get("gap")}, indent=2, ensure_ascii=False))
            elif a.section not in lore:
                raise SystemExit(f"ERROR: no lore section {a.section!r}; run `get lore` for the list")
            else:
                print(json.dumps(lore[a.section], indent=2, ensure_ascii=False))
        else:
            print(json.dumps(st.char(s, a.what), indent=2))
        return 0

    if a.cmd == "boss-loot":  # 0.2.8 D11 (read-only)
        from difficulty import loot_upgrade
        bf = (st.load().get("boss_fights") or {}).get(a.fight)
        if not bf:
            raise SystemExit(f"ERROR: no boss fight {a.fight} recorded (boss-stage records it)")
        n_ = len(bf.get("powerups", []))
        if bf.get("outcome") in ("lost", "fled"):  # 0.2.9 (normal N11): no loot bonus after a lost fight
            print(f"{a.fight}: ended {bf['outcome']}; no loot upgrade (only a won fight earns it). {n_} power-up(s) had fired.")
            return 0
        print(f"{a.fight}: {n_} power-up(s) fired ({', '.join(p_['id'] + ' at stage ' + str(p_['stage']) for p_ in bf.get('powerups', [])) or 'none'}). "
              f"Loot: {loot_upgrade(n_)}. Add it to the card's Rewards in narration and with item-add / gold.")
        return 0
    if a.cmd == "notes-reset":
        atomic_write_json(P["notes"], empty_notes()); print("card notes reset"); return 0
    if a.cmd == "note":
        n = st.notes(); key = NOTE_KINDS[a.kind]
        if key == "tone_notes":
            n[key] = (n[key] + " " + a.text).strip()
        elif key == "sealed_in_play":
            if a.text not in n[key]:
                n[key].append(a.text)
        elif key == "dm_errors_corrected":
            n[key].append({"text": a.text, "remedy": a.remedy or "remedy not stated (say what was corrected with --remedy)"})
        elif key in ("player_decisions",):
            n[key].append({"text": a.text, "ref": a.ref})
        elif key == "rulings":
            # 0.2.7 (playtest m8): campaign-wide ids that never restart per card and never look like roll ids (R-0001)
            prev = P["rulings"].read_text(encoding="utf-8").count("- RL-") if P["rulings"].exists() else 0
            rid = f"RL-{prev + 1:03d}"
            n[key].append({"id": rid, "text": a.text, "ref": a.ref})
            with P["rulings"].open("a", encoding="utf-8") as f:
                f.write(f"- {rid}: {a.text} ({a.ref or 'no ref'})\n")
        else:
            n[key].append(a.text)
        atomic_write_json(P["notes"], n); print(f"noted {a.kind}"); return 0

    # ---- mutations ----
    s = st.load(); before = sha256_file(P["state"]); new = copy.deepcopy(s); msg = ""
    massive = None
    npcs_changed = None
    if a.cmd == "hp":
        c = st.char(new, a.char)
        if a.temp:
            c["hp"]["temp"] = max(0, a.delta)
        else:
            d = a.delta
            if d < 0 and c["hp"].get("temp", 0):
                absorb = min(c["hp"]["temp"], -d); c["hp"]["temp"] -= absorb; d += absorb
            was = c["hp"]["cur"]
            c["hp"]["cur"] = max(0, min(c["hp"]["max"], c["hp"]["cur"] + d))
            if d > 0 and c["hp"]["cur"] > was:  # 0.2.9: healing during a boss fight feeds the power-up check
                for bf_ in (new.get("boss_fights") or {}).values():
                    if not bf_.get("outcome"):
                        bf_["healing"] = bf_.get("healing", 0) + (c["hp"]["cur"] - was)
            if c["hp"]["cur"] > 0:
                c.pop("death_saves", None)  # 0.2.9 (normal N12): back up, the death saves reset
            ds_fail = 0
            if d < 0 and was == 0 and not is_dead(c) and -d < c["hp"]["max"]:  # 5e: damage at 0 HP = one failure, a crit two
                ds_fail = 2 if a.crit else 1
            if "stable" in c.get("conditions", []) and (c["hp"]["cur"] > 0 or d < 0):  # 0.2.8 m22: healed, or hit again at 0
                c["conditions"] = [x for x in c["conditions"] if x != "stable"]
            if d < 0 and c["hp"]["cur"] == 0 and not is_dead(c):
                # 5e 2014 massive damage: damage left over after reaching 0 HP >= hit point maximum = instant death
                leftover = -d - was if was > 0 else -d
                if leftover >= c["hp"]["max"]:
                    c.setdefault("conditions", []).append("dead")
                    massive = leftover
            if ds_fail:
                ds = c.setdefault("death_saves", {"success": 0, "fail": 0})
                ds["fail"] = min(3, ds["fail"] + ds_fail)
                if ds["fail"] >= 3:
                    c.setdefault("conditions", []).append("dead")
        msg = f"{c['name']} HP {c['hp']['cur']}/{c['hp']['max']}" + (" (0 HP: death saves)" if c["hp"]["cur"] == 0 and not is_dead(c) else "")
        if not a.temp and c.get("death_saves") and not is_dead(c):
            msg += f" (death saves: {c['death_saves']['success']} successes, {c['death_saves']['fail']} failures)"
        if is_dead(c) and not massive and (c.get("death_saves") or {}).get("fail", 0) >= 3:
            msg += " (DEAD: three death-save failures)"
        elif is_dead(c):
            msg += f" (DEAD{': massive damage, ' + str(massive) + ' left over >= max HP ' + str(c['hp']['max']) if massive is not None else ''})"
    elif a.cmd == "use-item":
        c = st.char(new, a.char)
        rows_ = [x for x in c["single_use_items"] if x["name"].lower() == a.item.lower()]
        it = next((x for x in rows_ if not x.get("expended") and x["charges"] > 0), rows_[0] if rows_ else None)  # 0.2.9: a fresh copy first
        if it is None:
            eq_ = next((x for x in c["equipment"] if x["name"].lower() == a.item.lower()), None)
            raise SystemExit(f"ERROR: {c['name']} has no single-use item '{a.item}'"
                             + (f" ({eq_['name']} is listed as equipment; move it: item-remove {c['id']} '{eq_['name']}', then item-add {c['id']} '{eq_['name']}')" if eq_ else ""))
        if it.get("expended") or it["charges"] <= 0:
            raise SystemExit(f"ERROR: {it['name']} is already expended")
        it["charges"] -= 1
        it["expended"] = it["charges"] == 0
        # 0.2.12 (B2 / N-R4-8): say what is really left across every copy, not just this row ("x2" used once = 1 left)
        uses_left_ = sum(max(0, x["charges"]) for x in rows_ if not x.get("expended"))
        copies_left_ = sum(1 for x in rows_ if not x.get("expended") and x["charges"] > 0)
        if it["max"] == 1:
            msg = f"{c['name']} used {it['name']}: {copies_left_} left" + (" (none left)" if not copies_left_ else "")
        else:
            msg = (f"{c['name']} used {it['name']}: {it['charges']}/{it['max']} charges left on this one"
                   + (" (expended)" if it["expended"] else "")
                   + (f"; {uses_left_} uses left in all ({copies_left_} {'copy' if copies_left_ == 1 else 'copies'})" if len(rows_) > 1 else ""))
    elif a.cmd == "item-add":
        c = st.char(new, a.char)
        # gear that came off a dead or sold mount is "loose": handing it to a character takes it off the loose list
        loose = new["party_shared"].get("loose_gear") or []
        taken = 0
        if a.qty > 0:
            for _ in range(a.qty):
                hit = next((i for i, g in enumerate(loose) if g.strip().lower() == a.item.strip().lower()), None)
                if hit is None:
                    break
                loose.pop(hit); taken += 1
        if "loose_gear" in new["party_shared"]:
            new["party_shared"]["loose_gear"] = loose
        charges_ = a.charges
        if charges_ is None and CONSUMABLE.search(a.item) and a.qty > 0:  # 0.2.9 (normal N14): loot potions and scrolls can be used
            charges_ = 1
        if charges_ is not None:
            if a.qty < 1:
                raise SystemExit("ERROR: --qty must be at least 1 for a single-use item (item-remove takes them away)")
            for _ in range(a.qty):  # 0.2.9 (easy N7): --qty 2 gives two
                c["single_use_items"].append({"name": a.item, "charges": charges_, "max": charges_,
                                              "consumed_when": a.consumed_when, "expended": charges_ == 0})
            have_ = sum(1 for x in c["single_use_items"] if x["name"].lower() == a.item.lower() and not x.get("expended") and x["charges"] > 0)
            msg = (f"{c['name']} gained {a.item}" + (f" x{a.qty}" if a.qty > 1 else "") + (" (single-use: use-item spends it)" if a.charges is None else "")
                   + f"; {c['name']} now has {have_} usable")  # 0.2.12 (B2): the real count
        else:
            eq = next((x for x in c["equipment"] if x["name"].lower() == a.item.lower()), None)
            if a.qty == 0:
                if eq is None:
                    raise SystemExit(f"ERROR: {c['name']} has no '{a.item}'")
                c["equipment"].remove(eq)
                msg = f"{c['name']} dropped {eq['name']} (qty 0)"
            elif eq:
                if eq["qty"] + a.qty < 0:
                    raise SystemExit(f"ERROR: {c['name']} has only {eq['qty']} {eq['name']}")
                eq["qty"] += a.qty
                if eq["qty"] == 0:
                    c["equipment"].remove(eq)
                    msg = f"{c['name']} dropped {eq['name']} (qty 0)"
                else:
                    msg = f"{c['name']} gained {a.item}"
            else:
                if a.qty < 0:
                    raise SystemExit(f"ERROR: {c['name']} has no '{a.item}'")
                c["equipment"].append({"name": a.item, "qty": a.qty})
                msg = f"{c['name']} gained {a.item}"
        if taken:
            msg += f" (taken off the loose gear: {taken})"
    elif a.cmd == "item-remove":
        c = st.char(new, a.char)
        if a.qty < 0:
            raise SystemExit("ERROR: --qty must be 1 or more (or 0 / --all for every one)")
        drop_all = a.all or a.qty == 0  # 0.2.9 (easy N7): qty 0 drops the row, as the 0.2.3 notes said
        eq = next((x for x in c["equipment"] if x["name"].lower() == a.item.lower()), None)
        su_ = [x for x in c["single_use_items"] if x["name"].lower() == a.item.lower()]
        if eq is None and su_:  # 0.2.9: single-use items (potions, scrolls) can be removed too, unused copies first
            n_rm = len(su_) if drop_all else a.qty
            if n_rm > len(su_):
                raise SystemExit(f"ERROR: {c['name']} has only {len(su_)} {su_[0]['name']}")
            for x in sorted(su_, key=lambda x: bool(x.get("expended")))[:n_rm]:
                c["single_use_items"].remove(x)
            left_ = len(su_) - n_rm
            msg = f"{c['name']} lost {n_rm} {su_[0]['name']}" + (" (none left)" if left_ == 0 else f" ({left_} left)")
        elif eq is None:
            raise SystemExit(f"ERROR: {c['name']} has no '{a.item}'")
        else:
            n_rm = eq["qty"] if drop_all else a.qty
            if eq["qty"] < n_rm:
                raise SystemExit(f"ERROR: {c['name']} has only {eq['qty']} {eq['name']}")
            eq["qty"] -= n_rm
            left = eq["qty"]
            if eq["qty"] == 0:
                c["equipment"].remove(eq)
            msg = f"{c['name']} lost {n_rm} {eq['name']}" + (" (none left)" if left == 0 else f" ({left} left)")
    elif a.cmd == "slot":
        c = st.char(new, a.char)
        sl = (c.get("spell_slots") or {}).get(str(a.level))
        if sl is None:
            raise SystemExit(f"ERROR: {c['name']} has no level {a.level} slots")
        if a.restore:
            sl["used"] = max(0, sl["used"] - 1)
        else:
            if sl["used"] >= sl["max"]:
                raise SystemExit(f"ERROR: {c['name']} has no level {a.level} slots left")
            sl["used"] += 1
        msg = f"{c['name']} level {a.level} slots {sl['max'] - sl['used']}/{sl['max']} left"
    elif a.cmd == "feature":
        c = st.char(new, a.char)
        f = next((x for x in c["limited_use"] if x["name"].lower() == a.name.lower()), None)
        if f is None:
            raise SystemExit(f"ERROR: {c['name']} has no feature '{a.name}'")
        if a.restore:
            f["uses"] = min(f["max"], f["uses"] + 1)
        else:
            if f["uses"] <= 0:
                raise SystemExit(f"ERROR: {f['name']} has no uses left")
            f["uses"] -= 1
        msg = f"{c['name']} {f['name']} {f['uses']}/{f['max']}" + (" (restored)" if a.restore else "")
    elif a.cmd == "condition" and a.action == "remove" and a.cond.strip().lower() == "dead":
        c = st.char(new, a.char)
        if not is_dead(c):
            raise SystemExit(f"ERROR: {c['name']} is not dead")
        if bool(a.dm_error) == bool(a.revived):
            raise SystemExit("ERROR: removing 'dead' needs exactly one of --dm-error \"what the DM got wrong\" (with --hp N) or "
                             "--revived \"spell, slot/roll\" (CB-DM-DEATH-AND-RETCON)")
        c["conditions"] = [x for x in c["conditions"] if str(x).strip().lower() != "dead"]
        if a.dm_error:
            if a.hp is None or not (0 <= a.hp <= c["hp"]["max"]):
                raise SystemExit(f"ERROR: --hp N (0..{c['hp']['max']}): the HP {c['name']} really had before the error")
            c["hp"]["cur"] = a.hp
            n_ = st.notes(); n_["dm_errors_corrected"].append({"text": f"{c['name']} was wrongly marked dead: {a.dm_error}", "remedy": f"dead removed, HP set to {a.hp}"})
            atomic_write_json(P["notes"], n_)
        else:
            c["hp"]["cur"] = max(c["hp"]["cur"], 1)
            c["conditions"] = [x for x in c["conditions"] if x != "unconscious"]
        msg = f"{c['name']} is no longer dead (" + (f"DM error undone: {a.dm_error}" if a.dm_error else f"revived: {a.revived}") + f"), HP {c['hp']['cur']}/{c['hp']['max']}"
    elif a.cmd == "condition":
        c = st.char(new, a.char)
        if a.action == "add" and a.cond not in c["conditions"]:
            c["conditions"].append(a.cond)
        elif a.action == "remove" and a.cond in c["conditions"]:
            c["conditions"].remove(a.cond)
        msg = f"{c['name']} conditions: {', '.join(c['conditions']) or 'none'}"
    elif a.cmd == "gold":
        tgt = new["party_shared"] if a.who == "shared" else st.char(new, a.who)
        neg = a.amount.strip().startswith("-") or bool(a.spend)
        delta = parse_coin(a.amount) * (-1 if neg else 1)
        total = coin_total_cp(tgt) + delta
        if total < 0:
            raise SystemExit(f"ERROR: not enough gold (has {coin_label(tgt)})")
        set_coin_total(tgt, total); msg = f"gold {a.who}: {coin_label(tgt)}"
    elif a.cmd == "mount-add":
        new["party_shared"].setdefault("mounts", []).append(
            {"name": a.name, "type": a.type, "carrying": [x.strip() for x in a.carrying.split(",") if x.strip()]})
        msg = f"{a.name} the {a.type} joined the party"
    elif a.cmd == "mount-remove":
        ms = new["party_shared"].get("mounts", [])
        m = next((x for x in ms if x["name"].lower() == a.name.lower()), None)
        if m is None:
            raise SystemExit(f"ERROR: no mount named '{a.name}'. Mounts: {', '.join(x['name'] for x in ms) or 'none'}")
        ms.remove(m)
        if m.get("carrying"):
            new["party_shared"].setdefault("loose_gear", []).extend(m["carrying"])
        new["party_shared"].setdefault("mount_history", []).append({"name": m["name"], "type": m["type"], "gone": a.reason})
        msg = (f"{m['name']} the {m['type']} is gone ({a.reason}); gear now loose: "
               f"{', '.join(m.get('carrying') or []) or 'none'}. Hand it to characters with item-add")
    elif a.cmd == "loose-gear-drop":
        loose = new["party_shared"].get("loose_gear") or []
        hit = next((i for i, g in enumerate(loose) if g.strip().lower() == a.item.strip().lower()), None)
        if hit is None:
            raise SystemExit(f"ERROR: no loose gear named '{a.item}'. Loose gear: {', '.join(loose) or 'none'}")
        gone = loose.pop(hit)
        new["party_shared"]["loose_gear"] = loose
        new["party_shared"].setdefault("gear_history", []).append({"item": gone, "gone": a.reason})
        msg = f"{gone} left the party's loose gear ({a.reason})"
    elif a.cmd == "supply":
        sup = new["party_shared"].setdefault("supplies", {})
        if sup.get(a.name, 0) + a.delta < 0:
            raise SystemExit(f"ERROR: not enough {a.name}")
        sup[a.name] = sup.get(a.name, 0) + a.delta; msg = f"{a.name}: {sup[a.name]}"
    elif a.cmd == "rest":
        loc_ = new["location"]
        hours = 1
        rest_warn = ""
        if a.kind == "long":
~~~~~~

