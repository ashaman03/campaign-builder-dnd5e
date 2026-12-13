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
            last_start = loc_.get("last_long_rest_start")
            if last_start is not None and loc_["clock_hours"] < last_start + 24:
                wait = last_start + 24 - loc_["clock_hours"]
                when_ = loc_["hour"] + wait
                append_jsonl(P["shared"] / "rest_refusals.jsonl", {"at": now_iso(root), "clock_hours": loc_["clock_hours"], "wait": wait})  # 0.2.8 M5
                raise SystemExit(f"ERROR: only one long rest per 24 hours (5e); the last one began {loc_['clock_hours'] - last_start:g} h ago. "
                                 f"A long rest is possible in {wait:g} h (Day {loc_['day'] + int(when_ // 24)}, {time_label(when_)}); a short rest (1 h) is allowed now.\n"
                                 f"Player line (0.2.8 m25): \"You're not rested enough for a full night's sleep yet; you can catch an hour's breather now, "
                                 f"or keep going until {time_label(when_)}.\" Narrate no overnight, dawn or healing: the clock did not move")
            hours = 8
            if a.until is not None:
                hours = (a.until - loc_["hour"]) % 24
                if hours < 8:
                    raise SystemExit("ERROR: --until must leave at least 8 h of rest")
            loc_["prev_long_rest_start"] = loc_.get("last_long_rest_start")  # 0.2.8 m24: clock-back can restore it
            loc_["last_long_rest_start"] = loc_["clock_hours"]
            rest_warn = "" if (loc_["hour"] >= 17 or loc_["hour"] < 5) else (  # 0.2.8 m23
                f" WARNING: a long rest starting at {time_label(loc_['hour'])} skips the rest of the day; check the card for a scene due "
                "before night (a raid at dusk) and say in narration why they sleep now")
        dead_skipped = []
        for c in new["party"]:
            if is_dead(c):
                dead_skipped.append(c["name"])  # the dead do not heal or recover on a rest
                continue
            for f in c["limited_use"]:
                if f["recharge"] == "short" or a.kind == "long":
                    f["uses"] = f["max"]
            if a.kind == "long":
                if c["hp"].get("drained"):  # 0.2.8 M1: a long rest ends life drain (5e: the reduction lasts until a long rest)
                    c["hp"]["max"] += c["hp"].pop("drained")
                c["hp"]["cur"] = c["hp"]["max"]; c["hp"]["temp"] = 0
                c["conditions"] = [x for x in c.get("conditions", []) if x != "stable"]
                for sl in (c.get("spell_slots") or {}).values():
                    sl["used"] = 0
                hd_ = c.get("hit_dice")
                if hd_:  # 5e: a long rest restores half your total Hit Dice (minimum 1)
                    hd_["cur"] = min(hd_["max"], hd_["cur"] + max(1, hd_["max"] // 2))
                c["conditions"] = [x for x in c["conditions"] if not x.startswith("exhaustion:")] + \
                    [f"exhaustion:{int(x.split(':')[1]) - 1}" for x in c["conditions"]
                     if x.startswith("exhaustion:") and int(x.split(":")[1]) > 1]
        advance_clock(new, hours)
        msg = f"{a.kind} rest done" + (f" (dead, unchanged: {', '.join(dead_skipped)})" if dead_skipped else "")
        if a.kind == "long" and rest_warn:
            msg += "." + rest_warn
        msg += f"; {'they wake' if a.kind == 'long' else 'the rest ends'} Day {new['location']['day']} at {int(new['location']['hour']):02d}:{int(round((new['location']['hour'] % 1) * 60)):02d} ({new['location']['time']})"
        if a.kind == "short":
            msg += ". Spend Hit Dice: roll NdX+CONxN with dice.py, then: campaign.py hd CHAR --roll R-NNNN"
    elif a.cmd == "levelup":
        c = st.char(new, a.char)
        msg = level_up(c, a, root)
    elif a.cmd == "hd":
        c = st.char(new, a.char)
        if is_dead(c):
            raise SystemExit(f"ERROR: {c['name']} is dead")
        hd_ = ensure_hit_dice(c)
        rolls = read_jsonl(paths(root)["rolllog"])
        e = next((x for x in rolls if x["id"] == a.roll), None)
        if e is None:
            raise SystemExit(f"ERROR: {a.roll} is not in the roll log; roll the Hit Dice with dice.py first")
        used = new.setdefault("hd_rolls_used", [])
        if a.roll in used:
            raise SystemExit(f"ERROR: {a.roll} was already spent")
        mm = __import__("re").fullmatch(r"(\d+)d(\d+)([+-]\d+)?", e["notation"].replace(" ", ""))
        if not mm or f"d{mm.group(2)}" != hd_["die"]:
            raise SystemExit(f"ERROR: {a.roll} ({e['notation']}) is not a {hd_['die']} Hit Dice roll (write it as N{hd_['die']}+CONxN)")
        n_ = int(mm.group(1))
        if n_ > hd_["cur"]:
            raise SystemExit(f"ERROR: {c['name']} has only {hd_['cur']} Hit Dice left ({hd_['cur']}/{hd_['max']} {hd_['die']})")
        if c["hp"]["cur"] >= c["hp"]["max"]:  # 0.2.9 (m17): refuse, the die would heal nothing
            raise SystemExit(f"ERROR: {c['name']} is at full HP ({c['hp']['cur']}/{c['hp']['max']}); no Hit Die was spent. Void the roll: dice.py void {a.roll} --reason 'full HP'")
        full_ = False
        hd_["cur"] -= n_
        used.append(a.roll)
        heal = max(0, e["total"])
        c["hp"]["cur"] = min(c["hp"]["max"], c["hp"]["cur"] + heal)
        msg = f"{c['name']} spent {n_} Hit {'Die' if n_ == 1 else 'Dice'} ({a.roll} = {e['total']}): HP {c['hp']['cur']}/{c['hp']['max']}; Hit Dice {hd_['cur']}/{hd_['max']} {hd_['die']}"
        if full_:
            msg += f". WARNING: {c['name']} was already at full HP, so this Hit Die healed nothing (check before spending)"
    elif a.cmd == "pc-retire":
        c = st.char(new, a.char)
        if SEALED_ID_RE.search(a.reason):  # 0.2.9 (N-R3-6): the reason goes into the world bible; no DM-side ids
            raise SystemExit(f"ERROR: --reason names a sealed heading id ({SEALED_ID_RE.search(a.reason).group(0)}); say what happened in story words "
                             "(\"killed by the ogre chief at the kiln\")")
        new["party"] = [x for x in new["party"] if x["id"] != c["id"]]
        if not new["party"]:
            raise SystemExit("ERROR: that would leave no party; a party wipe follows CB-DM-DEATH-AND-RETCON (campaign end or a new party), not pc-retire")
        new.setdefault("fallen", []).append({"id": c["id"], "name": c["name"], "dead": is_dead(c), "reason": a.reason,
                                             "day": new["location"]["day"], "sheet": c})
        msg = f"{c['name']} left the party ({a.reason}); the sheet is kept under 'fallen'. Gear stays with the body unless item-add moves it"
        try:  # 0.2.12 (N-R4-5): the DM sees the undersized warning at once, not only at the handoff
            from plan_cards import party_slots as _slots
            alive_ = sum(1 for x in new["party"] if not is_dead(x))
            if alive_ < _slots(new):
                msg += (f"\nWARNING: the party is undersized ({alive_} of {_slots(new)} PCs). Offer recruit (pc-add) or resurrection services once, "
                        "in character, or let them continue as is (CB-DM-DEATH-AND-RETCON)")
        except Exception:  # noqa: BLE001
            pass
    elif a.cmd == "pc-add":
        d = read_json(a.sheet)
        sheet = (d.get("party") or [d])[0] if isinstance(d, dict) else None
        if not sheet or "id" not in sheet:
            raise SystemExit("ERROR: --sheet must hold one party_build sheet")
        if any(x["id"] == sheet["id"] for x in new["party"]):
            raise SystemExit(f"ERROR: {sheet['id']} is already in the party")
        lv_ = sorted(x.get("level", 0) for x in new["party"] if not is_dead(x))
        if lv_ and sheet.get("level") not in lv_:
            raise SystemExit(f"ERROR: a replacement joins at the party's level ({lv_[-1]}); this sheet is level {sheet.get('level')}")
        from name_check import check_name  # noqa
        canon_ = read_json(P["canon"] / "npc_registry.json", {"npcs": []}) or {"npcs": []}
        probs = check_name(sheet["name"], [x["name"] for x in new["party"]] + [f_["name"] for f_ in new.get("fallen", [])]  # 0.2.8 m12
                           + [n_["name"] for n_ in st.npcs()] + [n_["name"] for n_ in canon_.get("npcs", [])])
        if probs:
            raise SystemExit("ERROR: name refused: " + "; ".join(probs))
        ensure_hit_dice(sheet)
        from plan_cards import party_slots as _slots  # 0.2.12 (N-R4-1): fix the slot count BEFORE the sheet joins (pre-0.2.12 states)
        new["party_slots"] = _slots(new)
        new["party"].append(sheet)
        new.setdefault("pc_adds", []).append({"id": sheet["id"], "name": sheet["name"], "reason": a.reason, "day": new["location"]["day"]})
        msg = f"{sheet['name']} joined the party ({a.reason})"
        living_ = sum(1 for x in new["party"] if not is_dead(x))
        if living_ > new["party_slots"]:
            msg += f". NOTE: {living_} living PCs, more than the {new['party_slots']} the cards were built for (fights are checked for {living_})"
    elif a.cmd == "hp-max-reduce":  # 0.2.8 M1: life drain (Wight, Specter...): max HP drops until a long rest
        c = st.char(new, a.char)
        if a.amount <= 0:
            raise SystemExit("ERROR: give the max HP lost as a positive number (the necrotic damage dealt)")
        if is_dead(c):
            raise SystemExit(f"ERROR: {c['name']} is dead")
        lost = min(a.amount, c["hp"]["max"])
        c["hp"]["max"] -= lost
        c["hp"]["drained"] = c["hp"].get("drained", 0) + lost
        c["hp"]["cur"] = min(c["hp"]["cur"], c["hp"]["max"])
        msg = f"{c['name']} max HP {c['hp']['max'] + c['hp']['drained']} -> {c['hp']['max']} ({a.source}); HP {c['hp']['cur']}/{c['hp']['max']}"
        if c["hp"]["max"] == 0:  # 5e: a creature whose HP maximum drops to 0 dies
            c.setdefault("conditions", []).append("dead")
            msg += ". DEAD: HP maximum reduced to 0 (5e life drain)"
        else:
            msg += "; restored on a long rest"
    elif a.cmd == "stabilize":  # 0.2.8 m22
        c = st.char(new, a.char)
        if is_dead(c):
            raise SystemExit(f"ERROR: {c['name']} is dead; stabilizing does not apply")
        if c["hp"]["cur"] > 0:
            raise SystemExit(f"ERROR: {c['name']} is at {c['hp']['cur']} HP, not 0; only a PC at 0 HP is stabilized")
        if not (a.roll or a.by):
            raise SystemExit("ERROR: say how: --roll R-NNNN (third death save success / Medicine check) or --by 'Spare the Dying'")
        if a.roll:
            e_ = next((x for x in read_jsonl(paths(root)["rolllog"]) if x["id"] == a.roll), None)
            if e_ is None:
                raise SystemExit(f"ERROR: {a.roll} is not in the roll log")
            lab_ = str(e_.get("label", ""))
            mine_ = (str(e_.get("who") or "").lower() in (c["id"].lower(), c["name"].lower())
                     or re.search(rf"\b({re.escape(c['name'].split()[0])}|{re.escape(c['id'])})\b", lab_, re.I))
            if not re.search(r"death save|medicine", lab_, re.I) or not mine_:  # 0.2.9 (m22): the right kind of roll, for this PC
                raise SystemExit(f"ERROR: {a.roll} ('{lab_}') is not a death save or Medicine check for {c['name']}; "
                                 "roll it with a label like 'death save Ines' or 'Medicine to stabilize Ines'")
        if "stable" in c.setdefault("conditions", []):
            raise SystemExit(f"ERROR: {c['name']} is already stable")
        c["conditions"].append("stable")
        c.pop("death_saves", None)
        msg = f"{c['name']} is stable at 0 HP ({a.by or a.roll}); unconscious, no more death saves; regains 1 HP after 1d4 hours (roll it) or on healing"
    elif a.cmd == "death-save":  # 0.2.9 (normal N12): death saves live in state, never in the DM's memory
        c = st.char(new, a.char)
        if is_dead(c):
            raise SystemExit(f"ERROR: {c['name']} is dead")
        if c["hp"]["cur"] > 0:
            raise SystemExit(f"ERROR: {c['name']} is at {c['hp']['cur']} HP; death saves are only at 0 HP")
        if "stable" in [str(x).lower() for x in c.get("conditions", [])]:
            raise SystemExit(f"ERROR: {c['name']} is stable; no death saves")
        e_ = next((x for x in read_jsonl(paths(root)["rolllog"]) if x["id"] == a.roll), None)
        if e_ is None or e_.get("natural") is None:
            raise SystemExit(f"ERROR: {a.roll} is not a d20 roll in the roll log (roll 1d20 with a 'death save {c['name'].split()[0]}' label)")
        used_ = new.setdefault("death_save_rolls", [])
        if a.roll in used_:
            raise SystemExit(f"ERROR: {a.roll} was already counted")
        used_.append(a.roll)
        nat = int(e_["natural"]); ds = c.setdefault("death_saves", {"success": 0, "fail": 0})
        if nat == 20:
            c["hp"]["cur"] = 1; c.pop("death_saves", None)
            c["conditions"] = [x for x in c.get("conditions", []) if x not in ("unconscious", "stable")]
            msg = f"{c['name']} rolls a natural 20 ({a.roll}): back up with 1 HP"
        else:
            if nat == 1:
                ds["fail"] = min(3, ds["fail"] + 2)
            elif e_["total"] >= 10:
                ds["success"] += 1
            else:
                ds["fail"] = min(3, ds["fail"] + 1)
            msg = f"{c['name']} death save {a.roll} = {e_['total']}: {ds['success']} successes, {ds['fail']} failures"
            if ds["fail"] >= 3:
                c.setdefault("conditions", []).append("dead"); msg += ". DEAD (three failures)"
            elif ds["success"] >= 3:
                c.setdefault("conditions", []).append("stable"); c.pop("death_saves", None)
                msg += ". STABLE (three successes): unconscious at 0 HP, regains 1 HP after 1d4 hours"
    elif a.cmd == "wipe-choice":  # 0.2.9 (normal N11): the choice after a party wipe is recorded (CB-DM-DEATH-AND-RETCON)
        if any(c["hp"]["cur"] > 0 and not is_dead(c) for c in new["party"]):
            raise SystemExit("ERROR: someone is still standing; a wipe choice is only for a party wipe (every PC at 0 HP or dead)")
        new.setdefault("wipes", []).append({"choice": a.choice, "by": a.by, "day": new["location"]["day"], "at": now_iso(root)})
        nxt_ = {"new-party": "build the new party (party_build.py), then pc-add each sheet; the campaign goes on",
                "captive": "the party wakes captive (CB-DM-DEATH-AND-RETCON): set HP to 1 with hp, narrate the escape scene",
                "end": "write the closing epilogue (reply_check --kind epilogue), hand off, then the builder runs campaign-end --choice stop"}[a.choice]
        msg = f"wipe choice recorded: {a.choice} ({a.by}). Next: {nxt_}"
    elif a.cmd == "buff-add":  # 0.2.9 (hard N8): Aid, Mage Armor, Shield of Faith live in state
        c = st.char(new, a.char)
        bl_ = c.setdefault("buffs", [])
        if any(b_["name"].lower() == a.name.lower() for b_ in bl_):
            raise SystemExit(f"ERROR: {c['name']} already has {a.name}; the same spell does not stack (end it first with buff-end)")
        if a.max_hp < 0:
            raise SystemExit("ERROR: --max-hp is a positive bonus")
        c["hp"]["max"] += a.max_hp; c["hp"]["cur"] += a.max_hp
        end_ = new["location"]["clock_hours"] + a.hours if a.hours else None
        bl_.append({"name": a.name, "max_hp": a.max_hp, "ac": a.ac, "until_clock": end_})
        msg = f"{c['name']} has {a.name}" + (f": max HP +{a.max_hp} (HP {c['hp']['cur']}/{c['hp']['max']})" if a.max_hp else "") + (f"; AC set to {a.ac} while it lasts (--ac is the new AC, not a bonus)" if a.ac else "")
    elif a.cmd == "buff-end":
        c = st.char(new, a.char)
        b_ = next((x for x in c.get("buffs", []) if x["name"].lower() == a.name.lower()), None)
        if b_ is None:
            raise SystemExit(f"ERROR: {c['name']} has no buff '{a.name}' ({', '.join(x['name'] for x in c.get('buffs', [])) or 'none'})")
        end_buff(c, b_)
        msg = f"{c['name']}: {b_['name']} ended (HP {c['hp']['cur']}/{c['hp']['max']})"
    elif a.cmd == "boss-stage":  # 0.2.8 m40 + D11; 0.2.9: checked against the card, HP-floor heal, new smashing test, 20% room
        import difficulty as DF
        from plan_cards import fight_stage_info
        bf_all = new.setdefault("boss_fights", {})
        bf = bf_all.get(a.fight)
        if a.rounds is not None and a.rounds < 0:
            raise SystemExit("ERROR: --rounds can't be negative (it is only logged)")
        if a.rounds == 0 and a.stage != 1:  # 0.2.12 (W1): 0 is fine (ignored) when the fight starts; a stage that ended lasted at least 1
            raise SystemExit("ERROR: --rounds 0 only makes sense at stage 1 (the fight's start); a stage that ended lasted at least 1 round")
        card_ = a.card or (bf or {}).get("card") or ""
        if not card_:  # 0.2.9 (N5/N13): default to the card being played, never skip the ceiling check silently
            lc_ = read_json(P["lifecycle"], None) or {}
            card_ = ((lc_.get("active_dm") or {}).get("card")) or ((lc_.get("journal") or [{}])[-1].get("card")) or ""
        if not card_:
            raise SystemExit(f"ERROR: pass --card NN (the card {a.fight} is on); boss-stage checks the fight against the card")
        card_ = f"{int(card_):02d}"
        info = fight_stage_info(root, card_, a.fight)
        if isinstance(info, str):
            raise SystemExit(f"ERROR: {info}")
        n_st = len(info["stages"])
        if a.stage < 1 or a.stage > n_st:
            raise SystemExit(f"ERROR: {a.fight} has {n_st} stages on card {card_}; there is no stage {a.stage}")
        if bf is None:
            if a.stage != 1:
                raise SystemExit(f"ERROR: {a.fight} has no record yet; start it with boss-stage {a.fight} 1 --card NN --boss-hp N")
            bf = bf_all[a.fight] = {"card": card_, "stage": 1, "boss_hp": a.boss_hp, "powerups": [], "history": [],
                                    "started_day": new["location"]["day"], "healing": 0,
                                    "start": {"slot_levels_left": DF.slot_levels(new["party"]) - DF.slot_levels(new["party"], used=True),
                                              "slot_levels_used": DF.slot_levels(new["party"], used=True)}}
            bf["history"].append({"stage": 1, "boss_hp": a.boss_hp})
            msg = f"{a.fight} stage 1 started" + (f", boss HP {a.boss_hp}" if a.boss_hp is not None else "")
        else:
            if bf.get("outcome"):
                raise SystemExit(f"ERROR: {a.fight} already ended ({bf['outcome']})")
            if a.stage == bf["stage"]:  # same stage: only the boss HP changes
                bf["boss_hp"] = a.boss_hp if a.boss_hp is not None else bf.get("boss_hp")
                msg = f"{a.fight} stage {a.stage}, boss HP {bf['boss_hp']}"
            elif a.stage != bf["stage"] + 1:
                raise SystemExit(f"ERROR: {a.fight} is at stage {bf['stage']}; the next is {bf['stage'] + 1} (never skip a stage)")
            else:
                bf["stage"] = a.stage
                if a.boss_hp is not None:
                    bf["boss_hp"] = a.boss_hp
                rec = {"stage": a.stage, "boss_hp": bf.get("boss_hp"), "rounds": a.rounds}
                tier = info["tier"]
                lines_ = []
                ceil_ = info["ceiling"]
                room_ = (ceil_ * (1 + DF.POWERUP_CEILING_ROOM) - info["base"] - sum(p_.get("xp", 0) for p_ in bf["powerups"])) if ceil_ else None
                st_row = info["stages"][a.stage - 1]
                stage_xp = st_row["roster_xp"]
                if tier in DF.POWERUP_OFF_TIERS:
                    rec["smashing"] = None
                    lines_.append(f"{a.fight} stage {a.stage}: no power-up on '{tier}' (owner, 0.2.9). The stage runs as written.")
                else:
                    # 0.2.12 (owner, 2026-12-12 4:03 PM: "Only fire when the party is smashing the boss"): the smashing test comes
                    # first. Struggling or even: no top-up heal and no boost; the stage runs as written.
                    smash, facts = DF.powerup_check(new["party"], bf)
                    rec.update({"check": facts, "smashing": smash})
                    # 1. HP floor (owner, decision 2; 0.2.12: only when smashing): a boss too thin for this stage heals up to its minimum
                    boss_ = info["boss"]
                    if smash and boss_ and bf.get("boss_hp") is not None and boss_["name"] not in st_row["fresh_hp"]:
                        nxt = info["stages"][a.stage]["trigger_hp"] if a.stage < n_st else 0
                        if nxt is not None:
                            want = nxt + DF.STAGE_WINDOW_MIN_HP_PER_LEVEL * max(1, info["level"])
                            if boss_["max_hp"]:
                                want = min(want, boss_["max_hp"])
                            heal = want - bf["boss_hp"]
                            if heal > 0:
                                from plan_cards import CR_XP, multiplier
                                per_hp = (CR_XP[str(boss_["cr"])] * multiplier(st_row["creatures"] or 1) / boss_["max_hp"]) if boss_["max_hp"] else (0.10 * stage_xp / max(1, heal))
                                if room_ is not None and heal * per_hp > room_:
                                    heal = max(0, int(room_ // per_hp)) if per_hp else heal
                                if heal > 0:
                                    xp_h = round(heal * per_hp)
                                    bf["boss_hp"] += heal
                                    bf["powerups"].append({"stage": a.stage, "id": "hp_floor", "text": f"the boss regains {heal} HP at the stage change",
                                                           "roll": None, "xp": xp_h, "heal": heal})
                                    room_ = room_ - xp_h if room_ is not None else None
                                    rec["hp_floor_heal"] = heal
                                    lines_.append(f"{a.fight} stage {a.stage}: BOSS HEALS {heal} HP (to {bf['boss_hp']}): the party is smashing it and it is too thin "
                                                  f"for this stage (it needs at least {want}). Logged as a power-up; announce it in the shift narration")
                                else:
                                    lines_.append(f"{a.fight} stage {a.stage}: the boss is thin on HP, but no heal fits under the difficulty ceiling")
                    # 2. automatic power-up (D11; 0.2.9 test: party HP plus healing and spell slots used)
                    if not smash:
                        lines_.append(f"{a.fight} stage {a.stage}: no power-up and no top-up heal ({'; '.join(DF.powerup_why_not(facts))}). "
                                      "The stage runs as written.")
                    else:
                        fired_ = [p_["id"] for p_ in bf["powerups"]]
                        opts = DF.powerup_options(room_, stage_xp if room_ is not None else None, fired_, st_row["creatures"], not a.boss_cant_reach)
                        if not opts:
                            used_ = sorted({("heal" if p_["id"] == "hp_floor" else p_["id"]) for p_ in bf["powerups"]})
                            unused_ = DF.powerup_options(None, None, [p_["id"] for p_ in bf["powerups"]], st_row["creatures"], not a.boss_cant_reach)
                            if not unused_:  # 0.2.11 (N13)
                                why_ = "every boost type it could use has already fired in this fight (no boost type twice)"
                            elif used_:
                                why_ = ("no unused boost type fits in the room left"
                                        + (f" under the difficulty ceiling + {DF.POWERUP_CEILING_ROOM:.0%} ({room_:g} XP of room left)" if room_ is not None else "")
                                        + f"; already fired: {', '.join(used_)}")
                            else:
                                why_ = ("no boost fits"
                                        + (f" under the difficulty ceiling + {DF.POWERUP_CEILING_ROOM:.0%} ({room_:g} XP of room left)" if room_ is not None else ""))
                            lines_.append(f"{a.fight} stage {a.stage}: the party is smashing it, but {why_}. No power-up fires; the stage runs as written.")
                            rec["capped"] = True
                        else:
                            if len(opts) == 1:  # 0.2.12 (B1): one boost fits: take it, no roll (dice.py has no d1)
                                pick = opts[0]
                                e_ = {"id": None}
                                how_ = "the only boost that fits, no roll"
                            else:
                                from dice import record as roll_
                                e_ = roll_(root, f"1d{len(opts)}", f"boss power-up table {a.fight} stage {a.stage}", forced=[a.forced] if a.forced else None)
                                pick = opts[e_["total"] - 1]
                                how_ = f"{e_['id']} = {e_['total']} on 1d{len(opts)}"
                            xp_ = round(pick["xp_pct"] * stage_xp)
                            bf["powerups"].append({"stage": a.stage, "id": pick["id"], "text": pick["text"], "roll": e_["id"], "xp": xp_})
                            rec["powerup"] = pick["id"]
                            lines_.append(f"{a.fight} stage {a.stage}: POWER-UP ({how_}): {pick['text']}. "
                                          f"Announce it in narration as part of the stage shift")
                    lines_.append(f"Power-ups so far: {len(bf['powerups'])} (end loot if won: {DF.loot_upgrade(len(bf['powerups']))})")
                msg = "\n".join(lines_)
                bf["history"].append(rec)
    elif a.cmd == "boss-end":
        bf = (new.get("boss_fights") or {}).get(a.fight)
        if not bf:
            raise SystemExit(f"ERROR: no boss fight {a.fight} recorded")
        if bf.get("outcome"):
            raise SystemExit(f"ERROR: {a.fight} already ended ({bf['outcome']})")
        bf["outcome"] = a.outcome
        from difficulty import loot_upgrade
        n_ = len(bf["powerups"])
        msg = f"{a.fight} ended ({a.outcome}) at stage {bf['stage']}; {n_} power-up(s) fired"
        if a.outcome == "won":
            msg += (f". Loot upgrade: {loot_upgrade(n_)} (on top of the card's Rewards). If the boss is a registered NPC, mark it: "
                    "campaign.py npc-update NPC-NN --alive false")  # 0.2.9 (N-R3-12)
        else:
            msg += ". No loot upgrade: the fight was not won (0.2.9)"
    elif a.cmd == "clock-back":
        if a.hours <= 0:
            raise SystemExit("ERROR: give the hours to wind back as a positive number")
        loc = new["location"]
        if a.hours > loc["clock_hours"]:
            raise SystemExit("ERROR: cannot wind back before the campaign started")
        loc["clock_hours"] -= a.hours
        if loc.get("last_long_rest_start") is not None and loc["last_long_rest_start"] >= loc["clock_hours"]:
            loc["last_long_rest_start"] = loc.get("prev_long_rest_start")  # 0.2.8 m24: the undone rest no longer blocks the real one
            loc.pop("prev_long_rest_start", None)
            if loc["last_long_rest_start"] is None:
                loc.pop("last_long_rest_start", None)
        total = (loc["day"] - 1) * 24 + loc["hour"] - a.hours
        loc["day"] = int(total // 24) + 1; loc["hour"] = total % 24; loc["time"] = time_label(loc["hour"])
        n_ = st.notes(); n_["dm_errors_corrected"].append({"text": f"clock wound back {a.hours:g} h: {a.dm_error}", "remedy": "clock-back"})
        atomic_write_json(P["notes"], n_)
        msg = f"clock wound back {a.hours:g} h (DM error logged): Day {loc['day']} {loc['time']}"
    elif a.cmd == "clock":
        advance_clock(new, a.hours); msg = f"Day {new['location']['day']} {new['location']['time']}"
    elif a.cmd == "travel-start":
        loc = new["location"]
        tp0 = loc.get("travel_position")
        if tp0 and tp0["hours_elapsed"] < tp0["hours_total"] - 1e-6:  # 0.2.9 (easy N9, brutal N-R3-7): never replace a trip silently
            raise SystemExit(f"ERROR: the party is already on the road ({tp0['route']}, {round(tp0['hours_total'] - tp0['hours_elapsed'], 2):g} h to go). "
                             "Finish it with travel-progress, or stop where they are: travel-progress HOURS --stop")
        if P["map_times"].exists():  # 0.2.8 m26: the ride-time chart is the truth
            import traveltime as TT
            modes = TT.route_modes(root, loc["place"], a.dest)
            if modes is None and not a.new_route:  # 0.2.9: off-chart starts and unknown places are checked too
                known = {r_[0].lower() for r_ in TT.rows(root)} | {r_[1].lower() for r_ in TT.rows(root)}
                where = [x for x in (loc["place"], a.dest) if x.lower() not in known]
                raise SystemExit(f"ERROR: {loc['place']} -> {a.dest} is not on the ride-time chart"
                                 + (f" ({', '.join(where)} not on it at all)" if where else "")
                                 + ". Use a charted route (traveltime.py get), move to a charted place first, or add the route "
                                   "(traveltime.py add) and pass --new-route")
            if modes is not None:
                if a.mode not in modes:
                    raise SystemExit(f"ERROR: NO ROUTE {loc['place']} -> {a.dest} by {a.mode} on the ride-time chart (by: {', '.join(modes) or 'none'})")
                try:
                    want = TT.to_hours(str(modes[a.mode]).strip())
                except ValueError:
                    want = None
                if want is not None and abs(want - a.hours) > 0.01 and not a.partial:
                    raise SystemExit(f"ERROR: the ride-time chart says {loc['place']} -> {a.dest} by {a.mode} is {want:g} h, not {a.hours:g} h. "
                                     "Use the chart's hours (traveltime.py get), or --partial for a leg that stops part-way")
                if a.partial and want is not None and a.hours >= want - 0.01:
                    raise SystemExit(f"ERROR: --partial is for a leg that stops short of {a.dest} (less than the chart's {want:g} h)")
        loc["travel_position"] = {"route": f"{loc['place']} -> {a.dest}", "leg": 1, "hours_elapsed": 0,
                                  "hours_total": a.hours, "mode": a.mode, "partial": bool(a.partial)}
        msg = f"set out for {a.dest}: {a.hours:g} h {_mode_word(a.mode)}" + (" (a partial leg: it ends on the road)" if a.partial else "")
    elif a.cmd == "travel-progress":
        loc = new["location"]; tp = loc.get("travel_position")
        if not tp:
            raise SystemExit("ERROR: not travelling")
        step = min(a.hours, tp["hours_total"] - tp["hours_elapsed"])
        tp["hours_elapsed"] = round(tp["hours_elapsed"] + step, 4); advance_clock(new, step)  # 0.2.8 m27: no 1.1e-16 h left over
        if tp["hours_elapsed"] >= tp["hours_total"] - 1e-6:
            dest_ = tp["route"].split("->")[-1].strip()
            loc["last_leg"] = {"route": tp["route"], "hours_total": tp["hours_total"], "mode": tp["mode"]}  # 0.2.9: reply_check travel words
            if tp.get("partial"):  # 0.2.9 (hard N6): a partial leg ends on the road, not at the destination
                src_ = tp["route"].split("->")[0].strip()
                loc["place"] = f"the road from {src_} to {dest_}"; loc["travel_position"] = None
                msg = f"stopped on the road from {src_} to {dest_} after {tp['hours_total']:g} h (not arrived; start the rest of the way with --new-route)"
            else:
                loc["place"] = dest_; loc["travel_position"] = None
                msg = f"arrived at {loc['place']}"
        elif a.stop:
            src_, dest_ = [x.strip() for x in tp["route"].split("->")[:2]]
            loc["last_leg"] = {"route": tp["route"], "hours_total": tp["hours_elapsed"], "mode": tp["mode"]}
            loc["place"] = f"the road from {src_} to {dest_}"; loc["travel_position"] = None
            msg = f"stopped on the road from {src_} to {dest_} after {tp['hours_elapsed']:g} h"
        else:
            msg = f"{tp['hours_total'] - tp['hours_elapsed']:g} h to go"
    elif a.cmd == "move":
        tp_ = new["location"].get("travel_position")
        if tp_ and tp_["hours_elapsed"] < tp_["hours_total"]:  # 0.2.8 m27
            raise SystemExit(f"ERROR: the party is on the road ({tp_['route']}, {round(tp_['hours_total'] - tp_['hours_elapsed'], 2):g} h to go); "
                             "finish the leg with travel-progress (that moves them), or end it here with travel-progress for the hours really spent")
        new["location"]["travel_position"] = None
        new["location"]["place"] = a.place
        if a.region:
            new["location"]["region"] = a.region
        msg = f"now at {a.place}"
    elif a.cmd in ("npc-add", "npc-meet", "npc-update"):
        reg = read_json(P["npc_shared"], {"npcs": []})
        problems = []
        if a.cmd == "npc-add":
            from name_check import check_name  # noqa
            # 0.2.7 (playtest easy B2): a name the builder already wrote into canon keeps its canon id, never a second one
            canon = read_json(P["canon"] / "npc_registry.json", {"npcs": []}) or {"npcs": []}
            hit = next((n for n in canon["npcs"] if n["name"].strip().lower() == a.name.strip().lower()), None)
            dup = next((n for n in reg["npcs"] if n["name"].strip().lower() == a.name.strip().lower()), None)
            if dup:
                raise SystemExit(f"ERROR: {a.name} is already registered as {dup['id']}; use that id (npc-meet / npc-update)")
            if hit:
                reg["npcs"].append({k: v for k, v in hit.items() if k != "secret"} | ({"location": a.location} if a.location else {}))
                npcs_changed = reg
                msg = (f"registered {hit['id']} {hit['name']} ({hit['pronouns']}) from the builder's canon "
                       f"(you asked for {a.id}; the canon id is kept so nobody exists twice)")
            else:
                problems = check_name(a.name, reg["npcs"] + [c["name"] for c in new["party"]], family=a.family or None)
        if a.cmd == "npc-add" and npcs_changed is None:
            if problems:
                raise SystemExit("ERROR: name refused: " + "; ".join(problems))
            if any(n["id"] == a.id for n in reg["npcs"]):
                raise SystemExit(f"ERROR: {a.id} already registered")
            reg["npcs"].append({"id": a.id, "name": a.name, "gender": PRONOUN_GENDER.get(a.pronouns), "pronouns": a.pronouns,
                                "role": a.role, "stat_ref": a.stat_ref, "location": a.location, "alive": True, "stance": ""}
                               | ({"family": a.family} if a.family else {}))
            npcs_changed = reg; msg = f"registered {a.id} {a.name} ({a.pronouns})"
        elif a.cmd != "npc-add":
            npc = next((n for n in reg["npcs"] if n["id"] == a.id), None)
            if npc is None:
                raise SystemExit(f"ERROR: {a.id} is not in the registry; register before narrating")
            if a.cmd == "npc-update":
                if a.stance is not None:
                    npc["stance"] = a.stance
                if a.location is not None:
                    npc["location"] = a.location
                if a.alive is not None:
                    npc["alive"] = a.alive == "true"
                npcs_changed = reg
            met = next((m for m in new["npcs_met"] if m["id"] == a.id), None)
            if met is None:
                met = {"id": a.id}; new["npcs_met"].append(met)
            for k in ("name", "gender", "pronouns", "role", "location", "stance", "alive", "stat_ref"):
                met[k] = npc.get(k)
            met["last_seen_day"] = new["location"]["day"]
            msg = f"{npc['name']} ({npc['pronouns']}), {npc['role']}, {'alive' if npc['alive'] else 'dead'}"
    elif a.cmd == "thread-add":
        dup_ = next((t for t in new["open_threads"] if t["text"].strip().lower() == a.text.strip().lower() and t["id"] != a.id), None)
        if dup_:  # 0.2.12 (N-R4-7): the same thread text is already open (a card seed repeating the main thread)
            raise SystemExit(f"ERROR: that thread is already open as {dup_['id']} ('{dup_['text']}'); nothing added")
        if any(t["id"] == a.id for t in new["open_threads"]):  # 0.2.9 (hard N7)
            raise SystemExit(f"ERROR: thread {a.id} is already open; pick another id")
        new["open_threads"].append({"id": a.id, "type": a.type, "text": a.text, "due_day": a.due_day}); msg = f"thread {a.id} added"
    elif a.cmd == "thread-close":
        before_n = len(new["open_threads"])
        new["open_threads"] = [t for t in new["open_threads"] if t["id"] != a.id]
        if len(new["open_threads"]) == before_n:
            raise SystemExit(f"ERROR: no open thread {a.id}")
        msg = f"thread {a.id} closed"
    if npcs_changed is not None:
        problems = check_state(new, npcs_changed["npcs"])
        if problems:
            raise SystemExit("ERROR: " + "; ".join(problems))
        atomic_write_json(P["npc_shared"], npcs_changed)
    st.save(new, a.cmd, {k: v for k, v in vars(a).items() if k not in ("root", "cmd")}, before)
    print(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
