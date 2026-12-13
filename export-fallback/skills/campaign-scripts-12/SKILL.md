---
name: campaign-scripts-12
description: Packed source of the Campaign Builder scripts, part 12 of 20. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 12 of 20)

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

<!-- FILE: scripts/party_build.py sha256=37638693ce33adfdabc3585ec369da04ea5408bfdeafc1c34c2b0a22bdbf713c -->
~~~~~~python
#!/usr/bin/env python3
"""Build or rebuild party sheets at a chosen level (D&D 5e 2014 rules, levels 1-5; Fighter/Rogue/Cleric/Wizard tables only).
Computes HP, proficiency, saves, skills, AC from the armor actually worn, attacks, spell slots, cantrips, prepared spells and
class features. Anything the player must decide (ability increases, cantrips, spells, skills) is listed with its default and
who set it; nothing is silently invented. UNVERIFIED data: see srd_data.py.

  party_build.py [--root R] choices --party P --level 5 [--choices C]    list every decision with its default (ask the player)
  party_build.py [--root R] build   --party P --level 5 [--choices C] --out OUT.json
  party_build.py [--root R] check   [--party P]                find missing skills/cantrips/armor or an AC that does not add up
  party_build.py [--root R] rebuild --level 5 [--choices C] [--party P]
        build from R/party.json (or --party) into R/party_L5.json and replace the party in shared/state.json, ONLY if
        nobody has played yet (state log has just init/rebuild-party). Archives the old state first; deletes nothing.
  party_build.py [--root R] show    [--char id]                print the sheet(s) from state.json
--root may be written before the subcommand (as above) or after it.
"""
import argparse
import copy
import json
import math
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import srd_data as D  # noqa: E402
from cb_common import (append_jsonl, atomic_write_json, atomic_write_text, campaign_root, now_iso, paths,  # noqa: E402
                       read_json, read_jsonl, sha256_file)

CLASS_RE = re.compile(r"^\s*([A-Za-z]+)\s+(\d+)\s*(?:\((.+)\))?\s*$")
ABILS = ["str", "dex", "con", "int", "wis", "cha"]
UNVERIFIED = "rules tables typed from memory of the 2014 SRD/PHB: unverified against the books; spot-check before relying on them"


def mod(score):
    return (score - 10) // 2


def prof_bonus(level):
    return 2 + (level - 1) // 4


def sgn(n):
    return f"{n:+d}"


def parse_class(label):
    m = CLASS_RE.match(label or "")
    if not m or m.group(1).title() not in D.CLASSES:
        raise SystemExit(f"ERROR: class '{label}' is not in the tables ({', '.join(D.CLASSES)}). Design call: add it to srd_data.py "
                         "or hand-write the sheet at the new level")
    return m.group(1).title(), int(m.group(2)), m.group(3)


class Decisions:
    def __init__(self, who):
        self.who, self.items = who, []

    def add(self, topic, value, source):
        self.items.append({"char": self.who, "topic": topic, "value": value, "source": source})


def fail(msg):
    raise SystemExit(msg)


def pick(choices, key, default, dec, topic, valid=None):
    if key in choices:
        v = choices[key]
        src = "choices file"
    else:
        v, src = default, "default"
    if valid is not None:
        valid(v)
    dec.add(topic, v, src)
    return v


def compute_ac(equip_names, dex, cls, subclass):
    armor = [(D.ARMOR[n], n) for n in equip_names if n in D.ARMOR]
    allowed = set(D.CLASSES[cls]["armor"]) | ({"heavy"} if subclass == "Life" else set())
    armor = [a for a in armor if a[0][1] in allowed]
    shield = "Shield" in equip_names and (D.CLASSES[cls]["shield"])
    if armor:
        (base, _, cap), name = max(armor, key=lambda a: a[0][0])
        d = dex if cap is None else min(dex, cap) if cap else 0
        parts = f"{name.lower()} {base}" + (f" + DEX {d:+d}" if d else "") + (" + shield 2" if shield else "")
        return base + d + (2 if shield else 0), parts
    return 10 + dex + (2 if shield else 0), f"no armor 10 + DEX {dex:+d}" + (" + shield 2" if shield else "")



def compute_attacks(names, m, cls, pb):
    """Attack lines for the weapons carried (0.2.7: shared with campaign.py levelup)."""
    attacks = []
    prof_w = {"Fighter": None, "Rogue": D.SIMPLE | {"Shortsword", "Longsword", "Rapier"}, "Cleric": D.SIMPLE,
              "Wizard": {"Dagger", "Quarterstaff", "Light crossbow"}}[cls]
    for n in names:
        if n not in D.WEAPONS:
            continue
        die, kind, fin, vers = D.WEAPONS[n]
        use = max(m["str"], m["dex"]) if fin else m["dex"] if kind == "ranged" else m["str"]
        proficient = prof_w is None or n in prof_w
        bonus = use + (pb if proficient else 0)
        extra = 2 if (cls == "Fighter" and kind == "melee") else 0  # Dueling, one hand
        dmg = f"{die}{use + extra:+d}" if use + extra else die
        label = f"{n}: {sgn(bonus)} to hit, {dmg}" + (f" (Dueling, one hand; two-handed {vers}{use:+d})" if extra and vers else "") + \
            ("" if proficient else " (NOT proficient: no proficiency bonus)")
        attacks.append(label)
    return attacks


SUBCLASS_LEVEL = {"Cleric": 1, "Wizard": 2, "Fighter": 3, "Rogue": 3}


def class_label(cls, level, subclass):
    """0.2.7 (playtest m6): the subclass shows in the label only from the level the 2014 PHB grants it."""
    return f"{cls} {level} ({subclass})" if level >= SUBCLASS_LEVEL[cls] else f"{cls} {level}"

def build_sheet(src, level, choices=None):
    choices = choices or {}
    lo, hi = D.LEVEL_RANGE
    if not lo <= level <= hi:
        raise SystemExit(f"ERROR: tables cover levels {lo}-{hi}; asked for {level}")
    cls, src_level, sub = parse_class(src["class"])
    if src_level > 3 and level != src_level:
        raise SystemExit(f"ERROR: {src['name']} is already level {src_level}; rebuild supports source sheets of level 1-3 "
                         "(ability increases are applied once, from the original scores)")
    dec = Decisions(src["name"])
    c = D.CLASSES[cls]
    notes = []
    subclass = choices.get("subclass") or sub or D.SUBCLASS[cls]
    if subclass != D.SUBCLASS[cls]:
        raise SystemExit(f"ERROR: {src['name']}: subclass {subclass} is not in the tables (only {D.SUBCLASS[cls]} for {cls})")
    if level >= {"Cleric": 1, "Wizard": 2, "Fighter": 3, "Rogue": 3}[cls]:
        dec.add("subclass", subclass, "sheet" if sub else "choices file (sheet named none)" if choices.get("subclass") else "default (sheet named none)")
    # abilities + ability score improvements (levels 4)
    ab = dict(src["abilities"])
    asi_levels = [l for l in (4,) if l <= level] if src_level < 4 else []
    asi_in = {e.get("level"): e for e in choices.get("asi", [])}
    asi_log = []
    for l in asi_levels:
        e = asi_in.get(l)
        if e and e.get("feat"):
            asi_log.append({"level": l, "feat": e["feat"]}); dec.add(f"level {l} feat", e["feat"], "choices file")
            continue
        if e:
            inc, srcname = e["increase"], "choices file"
        else:
            p = D.PRIMARY[cls]
            inc, srcname = ({p: 2} if ab[p] <= 18 else {p: 1, "con": 1}), "default"
        if sum(inc.values()) > 2 or any(k not in ABILS for k in inc):
            raise SystemExit(f"ERROR: {src['name']}: ability increase {inc} is not +2 total over valid abilities")
        for k, v in inc.items():
            if ab[k] + v > 20:
                raise SystemExit(f"ERROR: {src['name']}: {k} would pass 20")
            ab[k] += v
        asi_log.append({"level": l, "increase": inc}); dec.add(f"level {l} ability increase", inc, srcname)
    m = {k: mod(v) for k, v in ab.items()}
    pb = prof_bonus(level)
    hp = c["die"] + m["con"] + (level - 1) * (c["die"] // 2 + 1 + m["con"])
    if src_level == level and hp != src["hp"]["max"]:
        notes.append(f"{src['name']}: computed HP {hp} differs from sheet {src['hp']['max']}")
    # skills
    classlist = c["skills"]
    have = list((src.get("skills") or {}).keys())  # a sheet that already has skills keeps them unless the choices file says otherwise
    d_cls = ([s for s in have if s in classlist][:c["pick"]] if have else []) or classlist[:c["pick"]]
    skills_c = pick(choices, "skills", d_cls, dec, "class skills",
                    lambda v: fail(f"ERROR: {src['name']}: pick exactly {c['pick']} class skills from {classlist}") if len(set(v)) != c["pick"] or any(x not in classlist for x in v) else None)
    rest = [s for s in D.SKILL_ABILITY if s not in skills_c]
    d_bg = [s for s in have if s not in skills_c][:2] or rest[:2]
    bg = pick(choices, "background_skills", d_bg, dec, "background skills",
              lambda v: fail(f"ERROR: {src['name']}: two background skills, none repeated") if len(set(v)) != 2 or any(x not in D.SKILL_ABILITY or x in skills_c for x in v) else None)
    profs = list(skills_c) + list(bg)
    expertise = []
    if cls == "Rogue":
        dflt = list(src.get("expertise") or []) or ["Stealth" if "Stealth" in profs else profs[0], "Thieves' tools"]
        expertise = pick(choices, "expertise", dflt, dec, "expertise",
                         lambda v: fail(f"ERROR: {src['name']}: expertise: two of the proficient skills or Thieves' tools") if len(set(v)) != 2 or any(x not in profs and x != "Thieves' tools" for x in v) else None)
    skills = {}
    for s in sorted(profs):
        skills[s] = m[D.SKILL_ABILITY[s]] + pb * (2 if s in expertise else 1)
    tools = {"Thieves' tools": m["dex"] + pb * (2 if "Thieves' tools" in expertise else 1)} if cls == "Rogue" else {}
    perception = skills.get("Perception", m["wis"])
    # armor
    equipment = copy.deepcopy(src.get("equipment", []))
    names = [e["name"] for e in equipment]
    if not any(n in D.ARMOR for n in names) and D.CLASSES[cls]["default_armor"]:
        a = choices.get("armor")
        if a is None:
            a = "Chain mail" if (cls == "Cleric" and subclass == "Life" and src["ac"] >= 18) else c["default_armor"]
        dec.add("armor worn", a, "choices file" if "armor" in choices else "default (sheet listed none)")
        equipment.append({"name": a, "qty": 1}); names.append(a)
    ac, ac_note = compute_ac(names, m["dex"], cls, subclass)
    if src_level == level and src["ac"] != ac:
        notes.append(f"{src['name']}: computed AC {ac} differs from sheet AC {src['ac']} ({ac_note})")
    # attacks
    attacks = compute_attacks(names, m, cls, pb)
    n_attacks = 2 if cls == "Fighter" and level >= 5 else 1
    # spells
    spell = {}
    slots, cantrips, spell_list, prepared = None, None, None, None
    if "caster" in c:
        sa = c["caster"]
        slots = {str(k): {"used": 0, "max": v} for k, v in D.FULL_CASTER_SLOTS[level].items()}
        top = max(D.FULL_CASTER_SLOTS[level])
        n_c = 3 + (1 if level >= 4 else 0)
        pool = D.DEFAULT_CANTRIPS[cls]
        cantrips = pick(choices, "cantrips", (src.get("cantrips") or [])[:n_c] + [x for x in pool if x not in (src.get("cantrips") or [])][:max(0, n_c - len(src.get("cantrips") or []))],
                        dec, f"cantrips ({n_c})", None)
        idx = 1 if cls == "Wizard" else 2
        bad = [x for x in cantrips if x not in D.SPELLS or D.SPELLS[x][0] != 0 or not D.SPELLS[x][idx]]
        if len(set(cantrips)) != n_c or bad:
            raise SystemExit(f"ERROR: {src['name']}: need exactly {n_c} distinct {cls} cantrips (bad: {bad})")
        legal = lambda s: s in D.SPELLS and 1 <= D.SPELLS[s][0] <= top and D.SPELLS[s][idx]  # noqa: E731
        n_prep = max(1, m[sa] + level)
        if cls == "Wizard":
            book_n = 6 + 2 * (level - 1)
            have = list(src.get("spell_list") or [])
            rm = choices.get("spellbook_remove") or []
            if rm:  # a sheet whose book holds spells it could not have learned yet at its own level
                dec.add("spells removed from the book", rm, "choices file")
                have = [s for s in have if s not in rm]
            # rebuilding down to a lower start level: drop spells this level cannot know, then trim to book size
            too_high = [s for s in have if not legal(s)]
            if too_high:
                dec.add("spells dropped (too high for this level)", too_high, "default (rebuild down)")
                have = [s for s in have if legal(s)]
            if len(have) > book_n:
                if "spellbook" in choices:
                    full = choices["spellbook"]
                    dec.add(f"spellbook ({book_n})", full, "choices file")
                    if len(set(full)) != book_n or any(not legal(s) or s not in have for s in full):
                        raise SystemExit(f"ERROR: {src['name']}: when shrinking the book, spellbook must list exactly "
                                         f"{book_n} distinct legal wizard spells already in the book")
                    dropped = [s for s in have if s not in full]
                    if dropped:
                        dec.add("spells dropped from the book", dropped, "choices file")
                    have = list(full)
                else:
                    dropped = have[book_n:]
                    have = have[:book_n]
                    dec.add(f"spellbook trimmed to {book_n}", have, "default (rebuild down; needs the player's OK)")
                    dec.add("spells dropped to fit the start level", dropped, "default (rebuild down; needs the player's OK)")
            add_pool = [s for s in D.DEFAULT_PREPARED["Wizard"] + ["Hold Person", "Fly", "Haste"] if s not in have and legal(s)]
            # 0.2.7 (playtest m7): never run out of defaults: then every other legal wizard spell, lowest level first
            add_pool += [s for s in sorted(D.SPELLS, key=lambda s: (-D.SPELLS[s][0], s)) if s not in have and s not in add_pool and legal(s)]
            if "spellbook" in choices and len(have) < book_n:  # leveling up, or a short book: must keep everything already in it
                full = choices["spellbook"]
                dec.add(f"spellbook ({book_n})", full, "choices file")
                if len(set(full)) != book_n or any(not legal(s) for s in full) or any(s not in full for s in have):
                    raise SystemExit(f"ERROR: {src['name']}: spellbook must list exactly {book_n} distinct legal wizard spells "
                                     f"(top level {top}) and keep the {len(have)} already in the book")
                add = [s for s in full if s not in have]
            elif len(have) < book_n:
                add = pick(choices, "spellbook_add", add_pool[:book_n - len(have)], dec, f"spellbook additions ({book_n - len(have)})")
                if len(add) != book_n - len(have) or any(not legal(s) or s in have for s in add):
                    raise SystemExit(f"ERROR: {src['name']}: add exactly {book_n - len(have)} new legal wizard spells (spellbook {book_n})")
            else:
                add = []
            spell_list = have + add
            dflt = [s for s in (src.get("prepared_spells") or []) if s in spell_list]
            dflt += [s for s in D.DEFAULT_PREPARED["Wizard"] if s in spell_list and s not in dflt]
            prepared = pick(choices, "prepared", dflt[:n_prep], dec, f"prepared spells ({n_prep})")
            if len(prepared) > n_prep or any(s not in spell_list for s in prepared):
                raise SystemExit(f"ERROR: {src['name']}: prepare at most {n_prep}, all from the spellbook")
        else:
            dom = [s for l, ss in D.LIFE_DOMAIN.items() if l <= (2 * top - 1) for s in ss]
            spell_list = sorted([s for s in D.SPELLS if legal(s)], key=lambda s: (D.SPELLS[s][0], s))
            keep = [s for s in (src.get("prepared_spells") or []) if s not in dom and s in spell_list]
            dflt = keep + [s for s in D.DEFAULT_PREPARED["Cleric"] if s not in keep and s in spell_list and s not in dom]
            chosen = pick(choices, "prepared", dflt[:n_prep], dec, f"prepared spells besides domain spells ({n_prep})")
            if len(chosen) > n_prep or any(s not in spell_list or s in dom for s in chosen):
                raise SystemExit(f"ERROR: {src['name']}: prepare at most {n_prep} non-domain cleric spells")
            prepared = dom + chosen
        spell = {"ability": sa, "dc": 8 + pb + m[sa], "attack": pb + m[sa], "prepared_max": n_prep}
    # features / limited use
    feats = []
    for l in range(1, level + 1):
        for name, text in D.FEATURES.get(cls, {}).get(l, []):
            feats.append({"name": name, "text": text.replace("{sneak}", str(math.ceil(level / 2)))})
        for name, text in D.SUBCLASS_FEATURES.get(subclass, {}).get(l, []):
            feats.append({"name": name, "text": text})
    if cls == "Wizard":
        feats = [f for f in feats if f["name"] != "Arcane Recovery"] + \
            [{"name": "Arcane Recovery", "text": f"Once per day on a short rest: recover slots totalling up to {math.ceil(level / 2)} levels, none of 6th level or higher."}]
    for a in asi_log:
        if a.get("feat"):
            feats.append({"name": f"Feat: {a['feat']}", "text": "Player's choice; rules text not in the tables (read the book)."})
    lim = []
    if cls == "Fighter":
        lim = [{"name": "Second Wind", "uses": 1, "max": 1, "recharge": "short"}]
        if level >= 2:
            lim.append({"name": "Action Surge", "uses": 1, "max": 1, "recharge": "short"})
    elif cls == "Cleric" and level >= 2:
        n = 1 if level < 6 else 2
        lim = [{"name": "Channel Divinity", "uses": n, "max": n, "recharge": "short"}]
    elif cls == "Wizard":
        lim = [{"name": "Arcane Recovery", "uses": 1, "max": 1, "recharge": "long"}]
    sheet = {k: copy.deepcopy(v) for k, v in src.items() if k in ("id", "name", "pronouns", "race")}
    sheet.update({
        "class": class_label(cls, level, subclass), "level": level, "prof": pb,
        "hp": {"cur": hp, "max": hp, "temp": 0}, "hit_dice": {"die": f"d{c['die']}", "max": level, "cur": level}, "ac": ac, "ac_note": ac_note,
        "abilities": ab, "mods": m, "saves": list(c["saves"]),
        "save_bonus": {k: m[k] + (pb if k in c["saves"] else 0) for k in ABILS},
        "skills": skills, "expertise": expertise, "tools": tools, "passive_perception": 10 + perception,
        "attacks_per_action": n_attacks, "attacks": attacks, "conditions": list(src.get("conditions", [])),
        "features": feats,
    })
    if "caster" in c:
        sheet.update({"spellcasting": spell, "spell_slots": slots, "cantrips": cantrips, "spell_list": spell_list,
                      "prepared_spells": prepared})
    sheet.update({"limited_use": lim, "equipment": equipment, "single_use_items": copy.deepcopy(src.get("single_use_items", [])),
                  "gold": src.get("gold", 0)})
    for k in ("sp", "cp"):
        if src.get(k):
            sheet[k] = src[k]
    sheet["build"] = {"from": src["class"], "to_level": level, "asi": asi_log, "subclass": subclass,
                      "choices_source": choices.get("_source", "none given: defaults"), "notes": notes}
    return sheet, dec.items, notes


def sheet_problems(c):
    """Missing skills/cantrips/armor, or an AC that does not add up. Returns a list (empty = fine)."""
    out = []
    n = c.get("name", c.get("id"))
    try:
        cls, _, sub = parse_class(c.get("class", ""))
    except SystemExit:
        return [f"{n}: class not in tables; sheet not checked"]
    if not c.get("skills"):
        out.append(f"{n}: no skill proficiencies on the sheet")
    if "caster" in D.CLASSES[cls]:
        if not c.get("cantrips"):
            out.append(f"{n}: spellcaster with no cantrips")
        if not c.get("spell_slots"):
            out.append(f"{n}: spellcaster with no spell slots")
    names = [e["name"] for e in c.get("equipment", [])]
    if D.CLASSES[cls]["default_armor"] and not any(x in D.ARMOR for x in names):
        out.append(f"{n}: no armor listed in equipment")
    elif c.get("abilities"):
        ac, note = compute_ac(names, mod(c["abilities"]["dex"]), cls, sub)
        if ac != c.get("ac"):
            out.append(f"{n}: AC {c.get('ac')} does not match equipment ({note} = {ac})")
    return out


def render(c):
    ab = c["abilities"]
    out = [f"{c['name']} ({c['pronouns']}) {c['class']}  HP {c['hp']['cur']}/{c['hp']['max']}  AC {c['ac']} ({c.get('ac_note', '')})  prof {sgn(c.get('prof', 2))}",
           "  " + " ".join(f"{k.upper()} {ab[k]}({sgn(mod(ab[k]))})" for k in ABILS),
           "  saves: " + ", ".join(f"{k.upper()} {sgn(v)}" for k, v in (c.get("save_bonus") or {}).items() if k in c.get("saves", []))]
    if c.get("skills"):
        out.append("  skills: " + ", ".join(f"{k} {sgn(v)}" for k, v in c["skills"].items()) + f"  (passive Perception {c.get('passive_perception')})")
    if c.get("tools"):
        out.append("  tools: " + ", ".join(f"{k} {sgn(v)}" for k, v in c["tools"].items()))
    if c.get("attacks"):
        out.append(f"  attacks ({c.get('attacks_per_action', 1)} per Attack action): " + "; ".join(c["attacks"]))
    if c.get("spellcasting"):
        s = c["spellcasting"]
        out.append(f"  spells: {s['ability'].upper()} save DC {s['dc']}, attack {sgn(s['attack'])}; slots " +
                   ", ".join(f"L{k} {v['max'] - v['used']}/{v['max']}" for k, v in c["spell_slots"].items()))
        out.append("  cantrips: " + ", ".join(c.get("cantrips", [])))
        out.append("  prepared: " + ", ".join(c.get("prepared_spells", [])))
    out.append("  features: " + "; ".join(f["name"] for f in c.get("features", [])))
    out.append("  uses: " + (", ".join(f"{f['name']} {f['uses']}/{f['max']} ({f['recharge']})" for f in c["limited_use"]) or "none"))
    return "\n".join(out)


def load_party(path):
    d = read_json(path)
    if d is None:
        raise SystemExit(f"ERROR: cannot read {path}")
    return d


def load_choices(path, party):
    if not path:
        return {}
    d = read_json(path) or {}
    unknown = [k for k in d if k not in {c["id"] for c in party["party"]} and not k.startswith("_")]
    d.setdefault("_source", f"choices file {Path(path).name}")  # 0.2.7 (playtest m9): provenance on every sheet
    if unknown:
        raise SystemExit(f"ERROR: choices for unknown characters: {unknown}")
    return d


def build_party(party, level, choices):
    out, decs, notes = [], [], []
    for src in party["party"]:
        ch = dict(choices.get(src["id"], {}))
        if "_source" in choices:
            ch["_source"] = choices["_source"]
        sheet, d, n = build_sheet(src, level, ch)
        out.append(sheet); decs += d; notes += n
    new = {"party": out, "party_shared": copy.deepcopy(party.get("party_shared", {"gold": 0}))}
    return new, decs, notes


def report_text(new, decs, notes, level):
    lines = [f"# Party at level {level}", f"_Data caveat: {UNVERIFIED}._",
             f"_Choices source: {new['party'][0]['build']['choices_source']}_", ""]
    for c in new["party"]:
        lines += ["```", render(c), "```"]
    lines += ["", "## Decisions (defaults need the player's OK)"]
    for d in decs:
        lines.append(f"- {d['char']}: {d['topic']}: {d['value']}  [{d['source']}]")
    if notes:
        lines += ["", "## Notes"] + [f"- {n}" for n in notes]
    return "\n".join(lines) + "\n"


def played(root):
    log = read_jsonl(paths(root)["state_log"])
    return [x for x in log if x.get("op") not in ("init", "rebuild-party")]


def apply_party(root, new_party):
    from campaign import check_state  # noqa
    P = paths(root)
    state = read_json(P["state"])
    if state is None:
        raise SystemExit("ERROR: no state.json")
    pl = played(root)
    if pl:
        raise SystemExit(f"ERROR: the campaign has been played ({len(pl)} state changes, e.g. {pl[0]['op']}); not replacing sheets. "
                         "Level the characters with campaign.py levelup instead")
    ids_old = [c["id"] for c in state["party"]]
    ids_new = [c["id"] for c in new_party["party"]]
    if ids_old != ids_new:
        raise SystemExit(f"ERROR: character ids differ ({ids_old} vs {ids_new})")
    before = sha256_file(P["state"])
    arch = P["archive"]; arch.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(P["state"], arch / f"state_before_rebuild_{datetime.now():%Y%m%d-%H%M%S}.json")
    state["party"] = new_party["party"]
    problems = check_state(state)
    if problems:
        raise SystemExit("ERROR: rebuilt sheets invalid:\n  " + "\n  ".join(problems))
    atomic_write_json(P["state"], state)
    append_jsonl(P["state_log"], {"at": now_iso(root), "op": "rebuild-party", "args": {"level": new_party["party"][0]["level"]},
                                  "before": before, "after": sha256_file(P["state"])})


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("choices", "build", "rebuild"):
        s = sub.add_parser(name); s.add_argument("--root", default=argparse.SUPPRESS); s.add_argument("--level", type=int, required=True); s.add_argument("--choices")
        s.add_argument("--party")
        if name == "build":
            s.add_argument("--out", required=True)
    ck = sub.add_parser("check"); ck.add_argument("--party"); ck.add_argument("--root", default=argparse.SUPPRESS)
    sh = sub.add_parser("show"); sh.add_argument("--char"); sh.add_argument("--root", default=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if a.cmd == "check":
        if a.party:
            chars = load_party(a.party)["party"]
        else:
            chars = read_json(paths(campaign_root(a.root))["state"])["party"]
        probs = [p for c in chars for p in sheet_problems(c)]
        print("\n".join(probs) if probs else "sheets OK")
        return 1 if probs else 0
    if a.cmd == "show":
        chars = read_json(paths(campaign_root(a.root))["state"])["party"]
        for c in chars:
            if not a.char or c["id"] == a.char.lower():
                print(render(c))
        return 0
    root = campaign_root(a.root) if a.root or a.cmd == "rebuild" else None
    src = a.party or str(paths(root)["root"] / "party.json")
    party = load_party(src)
    new, decs, notes = build_party(party, a.level, load_choices(a.choices, party))
    probs = [p for c in new["party"] for p in sheet_problems(c)]
    if probs:
        raise SystemExit("ERROR: built sheets failed their own check:\n  " + "\n  ".join(probs))
    if a.cmd == "choices":
        print(json.dumps(decs, indent=1)); return 0
    if a.cmd == "build":
        atomic_write_json(a.out, new)
        print(report_text(new, decs, notes, a.level)); return 0
    P = paths(root)
    atomic_write_json(P["root"] / f"party_L{a.level}.json", new)
    atomic_write_text(P["builder"] / "party_build_report.md", report_text(new, decs, notes, a.level))
    apply_party(root, new)
    print(report_text(new, decs, notes, a.level))
    print(f"rebuilt {len(new['party'])} sheets at level {a.level}; wrote party_L{a.level}.json and builder/party_build_report.md; "
          "old state archived in archive/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

<!-- FILE: scripts/peek.py sha256=91da652bb2669251292531d52625cff7b738e59b54e953772079803a75cc2b77 -->
~~~~~~python
#!/usr/bin/env python3
"""Optional shape peek (Q5). The disclaimer ALWAYS comes first, and nothing from the plan is shown
unless the player explicitly says yes. Backing out is logged and nothing is shown.

  peek.py disclaimer                      prints the disclaimer and the yes/no question
  peek.py answer --choice yes|no          yes: prints the player-safe peek; no: prints the back-out line
The peek comes only from the '## Peek (player-safe)' block of builder/plan.md (premise, tone, card count).
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import append_jsonl, campaign_root, now_iso, paths  # noqa: E402

DISCLAIMER = ("Before play I can show you a short peek at the shape of this campaign: the premise, the tone, and how many "
              "chapters it has. I've kept it spoiler-free, but any peek may still contain spoilers about what's ahead. "
              "If you'd rather go in completely blind, say no and I'll show nothing. Want the peek? (yes / no)")
BACK_OUT = "No problem. I won't show anything about the plan. Your first DM is next."
YES = {"yes", "y", "sure", "ok", "okay", "show me"}


def peek_block(root):
    plan = paths(root)["builder"] / "plan.md"
    text = plan.read_text(encoding="utf-8")
    m = re.search(r"^## Peek \(player-safe\)\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not m:
        raise SystemExit("ERROR: plan.md has no '## Peek (player-safe)' block")
    return m.group(1).strip()


def answer(root, choice):
    log = paths(root)["builder"] / "peek_log.jsonl"
    c = choice.strip().lower()
    if c in YES:
        append_jsonl(log, {"at": now_iso(root), "choice": "yes", "shown": True})
        return peek_block(root)
    append_jsonl(log, {"at": now_iso(root), "choice": c or "no", "shown": False})
    return BACK_OUT


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("disclaimer")
    an = sub.add_parser("answer"); an.add_argument("--choice", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "disclaimer":
        print(DISCLAIMER); return 0
    print(answer(campaign_root(a.root), a.choice)); return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

