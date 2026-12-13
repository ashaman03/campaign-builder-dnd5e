"""Level-up and Hit Dice helpers for campaign.py (0.2.7, split out so each packed script part stays under the size limit).
campaign.py levelup / hd call these; nothing here is run on its own."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import (append_jsonl, atomic_write_json, campaign_root, ensure_layout, now_iso,  # noqa: E402
                       paths, read_json, read_jsonl, sha256_file, sha256_text)


def is_dead(c):
    from campaign import is_dead as _d
    return _d(c)


ASI_RX = __import__("re").compile(r"^(str|dex|con|int|wis|cha)\s*\+\s*([12])$", __import__("re").I)


def ensure_hit_dice(c):
    """Hit Dice on the sheet: {die, max, cur}; added the first time they are needed (full, as after a long rest)."""
    if not c.get("hit_dice"):
        import srd_data as D
        m_ = __import__("re").match(r"^\s*([A-Za-z]+)\s+(\d+)", str(c.get("class", "")))
        cls = m_.group(1).title() if m_ else None
        lvl = int(c.get("level") or (m_.group(2) if m_ else 1))
        die = f"d{D.CLASSES[cls]['die']}" if cls in D.CLASSES else "d8"
        c["hit_dice"] = {"die": die, "max": lvl, "cur": lvl}
    return c["hit_dice"]


def parse_slots(text):
    """'1:4,2:2' (documented) or JSON '{"1":4,"2":2}' -> {'1': 4, '2': 2}."""
    s = (text or "").strip()
    if not s:
        return {}
    if s.startswith("{"):
        try:
            return {str(k): int(v) for k, v in json.loads(s).items()}
        except (ValueError, AttributeError):
            raise SystemExit(f"ERROR: --slots {text!r}: write it like 1:4,2:2")
    out = {}
    for part in s.split(","):
        mm = __import__("re").fullmatch(r"\s*(\d)\s*:\s*(\d+)\s*", part)
        if not mm:
            raise SystemExit(f"ERROR: --slots {text!r}: write it like 1:4,2:2 (slot level:maximum)")
        out[mm.group(1)] = int(mm.group(2))
    return out


def level_up(c, a, root):
    """One level at a time, from the 2014 tables in srd_data.py (Fighter/Rogue/Cleric/Wizard 1-5). Prints every change."""
    import math
    import re as _re
    import srd_data as D
    import party_build as PB
    m_ = _re.match(r"^\s*([A-Za-z]+)\s+(\d+)\s*(?:\((.+)\))?", str(c.get("class", "")))
    cls = m_.group(1).title() if m_ else None
    cur = int(c.get("level") or (m_.group(2) if m_ else 0) or 0)
    if m_ and int(m_.group(2)) > cur:  # a sheet left behind by the 0.2.6 levelup (label moved, level did not)
        cur = int(m_.group(2)) - 1 if a.class_label is None and a.to_level == int(m_.group(2)) else cur
    want = a.to_level
    if want is None and a.class_label:
        ml = _re.match(r"^\s*[A-Za-z]+\s+(\d+)", a.class_label)
        want = int(ml.group(1)) if ml else None
    want = want or cur + 1
    if cls not in D.CLASSES:
        if not (a.class_label and a.hp_max_add is not None):
            raise SystemExit(f"ERROR: class '{c.get('class')}' is not in the tables; use --class-label and --hp-max-add and update features by hand")
        c["class"] = a.class_label; c["level"] = want; c["hp"]["max"] += a.hp_max_add
        if not is_dead(c):
            c["hp"]["cur"] += a.hp_max_add
        return f"{c['name']} is now {c['class']} (HP max {c['hp']['max']}); class not in the tables: update features by hand"
    if want != cur + 1:
        raise SystemExit(f"ERROR: {c['name']} is level {cur}; level up one level at a time (to {cur + 1})")
    lo, hi = D.LEVEL_RANGE
    if not lo <= want <= hi:
        raise SystemExit(f"ERROR: the tables cover levels {lo}-{hi}")
    sub = (m_.group(3) if m_ and m_.group(3) else None) or D.SUBCLASS[cls]
    changes = []
    ab = dict(c["abilities"]); old_mods = {k: PB.mod(v) for k, v in ab.items()}
    if want == 4:
        if not a.asi and not a.feat:
            raise SystemExit("ERROR: level 4 brings an Ability Score Improvement: ask the player, then add --asi STR+2 (or DEX+1,CON+1) or --feat NAME")
        if a.asi and a.feat:
            raise SystemExit("ERROR: --asi or --feat, not both")
        if a.asi:
            inc = {}
            for part in a.asi.split(","):
                mm = ASI_RX.match(part.strip())
                if not mm:
                    raise SystemExit(f"ERROR: --asi {a.asi!r}: write STR+2 or DEX+1,CON+1")
                inc[mm.group(1).lower()] = inc.get(mm.group(1).lower(), 0) + int(mm.group(2))
            if sum(inc.values()) != 2:
                raise SystemExit("ERROR: an Ability Score Improvement is +2 in total")
            for k_, v_ in inc.items():
                if ab[k_] + v_ > 20:
                    raise SystemExit(f"ERROR: {k_.upper()} would pass 20")
                ab[k_] += v_
            changes.append("ability increase " + ", ".join(f"{k_.upper()} {c['abilities'][k_]}->{ab[k_]}" for k_ in inc))
    elif a.asi or a.feat:
        raise SystemExit(f"ERROR: level {want} brings no Ability Score Improvement for a {cls}")
    m = {k: PB.mod(v) for k, v in ab.items()}
    pb = PB.prof_bonus(want)
    die = D.CLASSES[cls]["die"]
    if a.hp_max_add is not None:
        gain = a.hp_max_add; how = "given"
    elif a.hp == "rolled":
        if not a.hp_roll:
            raise SystemExit(f"ERROR: --hp rolled needs --hp-roll R-NNNN (roll 1d{die} with dice.py first)")
        e = next((x for x in read_jsonl(paths(root)["rolllog"]) if x["id"] == a.hp_roll), None)
        if e is None:
            raise SystemExit(f"ERROR: {a.hp_roll} is not in the roll log; roll the Hit Die first: dice.py roll 1d{die} --label 'level-up HP'")
        if e["notation"].replace(" ", "") != f"1d{die}":  # 0.2.8 m20: say what was wrong
            raise SystemExit(f"ERROR: {a.hp_roll} is '{e['notation']}'; the level-up HP roll is a plain 1d{die} (CON is added here, not in the roll)")
        gain = max(1, e["total"] + m["con"]); how = f"rolled {e['total']} ({a.hp_roll}) + CON {m['con']:+d}"
    else:
        gain = die // 2 + 1 + m["con"]; how = f"average {die // 2 + 1} + CON {m['con']:+d}"
    retro = (m["con"] - old_mods["con"]) * cur
    total_gain = gain + retro
    c["hp"]["max"] += total_gain
    if not is_dead(c):
        c["hp"]["cur"] = min(c["hp"]["max"], c["hp"]["cur"] + total_gain)
    changes.append(f"HP max +{total_gain} ({how}" + (f"; +{retro} from the CON increase" if retro else "") + f") -> {c['hp']['max']}")
    old_label = c.get("class")
    c["abilities"] = ab; c["mods"] = m; c["level"] = want; c["prof"] = pb
    c["class"] = PB.class_label(cls, want, sub)
    changes.append(f"class {old_label} -> {c['class']}; proficiency +{pb}")
    c["save_bonus"] = {k: m[k] + (pb if k in c.get("saves", []) else 0) for k in PB.ABILS}
    exp = set(c.get("expertise") or [])
    if c.get("skills"):
        c["skills"] = {s: m[D.SKILL_ABILITY[s]] + pb * (2 if s in exp else 1) for s in c["skills"]}
        c["passive_perception"] = 10 + c["skills"].get("Perception", m["wis"])
    if c.get("tools"):
        c["tools"] = {k: m["dex"] + pb * (2 if k in exp else 1) for k in c["tools"]}
    names = [e["name"] for e in c.get("equipment", [])]
    c["attacks"] = PB.compute_attacks(names, m, cls, pb)
    c["attacks_per_action"] = 2 if cls == "Fighter" and want >= 5 else 1
    if any(x in D.ARMOR for x in names) or not D.CLASSES[cls]["default_armor"]:
        c["ac"], c["ac_note"] = PB.compute_ac(names, m["dex"], cls, sub)
    newc = [y.strip() for x in a.cantrip for y in str(x).split(",") if y.strip()]  # 0.2.8 m20: --cantrip A,B works too
    if "caster" in D.CLASSES[cls]:
        sa = D.CLASSES[cls]["caster"]
        idx = 1 if cls == "Wizard" else 2
        want_slots = {str(k): v for k, v in D.FULL_CASTER_SLOTS[want].items()}
        want_slots.update(parse_slots(a.slots))
        old_slots = c.get("spell_slots") or {}
        c["spell_slots"] = {k: {"used": min((old_slots.get(k) or {}).get("used", 0), v), "max": v} for k, v in sorted(want_slots.items())}
        changes.append("slots " + ", ".join(f"L{k} {v['max']}" for k, v in c["spell_slots"].items()))
        top = max(int(k) for k, v in want_slots.items() if v)
        n_c = 3 + (1 if want >= 4 else 0)
        have_c = list(c.get("cantrips") or [])
        need = n_c - len(have_c)
        if need > 0:
            legal_c = [x for x in D.SPELLS if D.SPELLS[x][0] == 0 and D.SPELLS[x][idx] and x not in have_c]
            if len(newc) != need or any(x not in legal_c for x in newc):
                raise SystemExit(f"ERROR: level {want} brings {need} new {cls} cantrip(s): ask the player, then --cantrip NAME "
                                 f"(choices: {', '.join(sorted(legal_c))})")
            c["cantrips"] = have_c + newc
            changes.append("new cantrip(s): " + ", ".join(newc))
        elif newc:
            raise SystemExit(f"ERROR: level {want} brings no new cantrip")
        legal = lambda s: s in D.SPELLS and 1 <= D.SPELLS[s][0] <= top and D.SPELLS[s][idx]  # noqa: E731
        n_prep = max(1, m[sa] + want)
        if cls == "Wizard":
            add = [x.strip() for x in a.add_spells.split(",") if x.strip()]
            book = list(c.get("spell_list") or [])
            dup_ = [s for s in add if s in book]; bad_ = [s for s in add if not legal(s)]
            if dup_ or bad_:  # 0.2.8 m19: name the spell
                raise SystemExit(f"ERROR: {', '.join(dup_)} {'is' if len(dup_) == 1 else 'are'} already in the book; " * bool(dup_)
                                 + (f"{', '.join(bad_)}: not a wizard spell of level 1-{top} in the tables; " if bad_ else "")
                                 + f"choices: {', '.join(s for s in sorted(D.SPELLS) if legal(s) and s not in book)}")
            if len(add) != 2:
                raise SystemExit(f"ERROR: a wizard copies 2 new spells (up to level {top}) into the book each level: ask the player, then "
                                 f"--add-spells A,B (choices: {', '.join(s for s in sorted(D.SPELLS) if legal(s) and s not in book)})")
            c["spell_list"] = book + add
            changes.append("spellbook + " + ", ".join(add))
            prep = [x.strip() for x in a.prepare.split(",") if x.strip()] or list(c.get("prepared_spells") or [])
            notin_ = [s for s in prep if s not in c["spell_list"]]
            if notin_:
                raise SystemExit(f"ERROR: {', '.join(notin_)} {'is' if len(notin_) == 1 else 'are'} not in the spellbook; prepare only book spells")
            if len(prep) > n_prep:
                raise SystemExit(f"ERROR: prepare at most {n_prep} spells from the book ({len(prep)} given)")
            if not a.prepare:  # 0.2.8 m18
                changes.append(f"ASK the player: re-pick prepared spells? (up to {n_prep}; kept the old list; change with --prepare A,B,...)")
            c["prepared_spells"] = prep
        else:
            dom = [s for l, ss in D.LIFE_DOMAIN.items() if l <= (2 * top - 1) for s in ss]
            c["spell_list"] = sorted([s for s in D.SPELLS if legal(s)], key=lambda s: (D.SPELLS[s][0], s))
            chosen = [x.strip() for x in a.prepare.split(",") if x.strip()] or [s for s in (c.get("prepared_spells") or []) if s not in dom]
            dom_in = [s for s in chosen if s in dom]; off_ = [s for s in chosen if s not in c["spell_list"] and s not in dom]
            if dom_in:  # 0.2.8 m19: the real reason (Bless is a domain spell)
                raise SystemExit(f"ERROR: {', '.join(dom_in)} {'is a' if len(dom_in) == 1 else 'are'} Life domain spell{'s' * (len(dom_in) > 1)}, always prepared "
                                 f"and not counted; leave {'it' if len(dom_in) == 1 else 'them'} out of --prepare")
            if off_:
                raise SystemExit(f"ERROR: {', '.join(off_)}: not a cleric spell of level 1-{top} in the tables")
            if len(chosen) > n_prep:
                raise SystemExit(f"ERROR: prepare at most {n_prep} non-domain cleric spells ({len(chosen)} given)")
            if not a.prepare:  # 0.2.8 m18
                changes.append(f"ASK the player: re-pick prepared spells? (up to {n_prep} besides domain spells; kept the old list; change with --prepare)")
            newdom = [s for s in dom if s not in (c.get("prepared_spells") or [])]
            c["prepared_spells"] = dom + chosen
            if newdom:
                changes.append("domain spells now always prepared: " + ", ".join(newdom))
        c["spellcasting"] = {"ability": sa, "dc": 8 + pb + m[sa], "attack": pb + m[sa], "prepared_max": n_prep}
        changes.append(f"spell save DC {8 + pb + m[sa]}, spell attack {pb + m[sa]:+d}, prepare up to {n_prep}")
    elif newc or a.add_spells or a.slots:
        raise SystemExit(f"ERROR: a {cls} has no spells in the tables")
    keep = [f for f in c.get("features", []) if f.get("name", "").startswith("Feat:")]
    feats = []
    for l in range(1, want + 1):
        for name, text in D.FEATURES.get(cls, {}).get(l, []):
            feats.append({"name": name, "text": text.replace("{sneak}", str(math.ceil(want / 2)))})
        for name, text in (D.SUBCLASS_FEATURES.get(sub, {}).get(l, []) if want >= PB.SUBCLASS_LEVEL[cls] else []):
            feats.append({"name": name, "text": text})
    if cls == "Wizard":
        feats = [f for f in feats if f["name"] != "Arcane Recovery"] + \
            [{"name": "Arcane Recovery", "text": f"Once per day on a short rest: recover slots totalling up to {math.ceil(want / 2)} levels, none of 6th level or higher."}]
    if a.feat:
        keep.append({"name": f"Feat: {a.feat}", "text": "Player's choice; rules text not in the tables (read the book)."})
    oldn = {f["name"] for f in c.get("features", [])}
    c["features"] = feats + keep
    gained = [f["name"] for f in c["features"] if f["name"] not in oldn]
    if gained:
        changes.append("new features: " + ", ".join(gained))
    if cls == "Rogue":
        changes.append(f"Sneak Attack {math.ceil(want / 2)}d6")
    lim = c.setdefault("limited_use", [])
    have_l = {f["name"] for f in lim}
    if cls == "Fighter" and want >= 2 and "Action Surge" not in have_l:
        lim.append({"name": "Action Surge", "uses": 1, "max": 1, "recharge": "short"})
    if cls == "Cleric" and want >= 2 and "Channel Divinity" not in have_l:
        lim.append({"name": "Channel Divinity", "uses": 1, "max": 1, "recharge": "short"})
    hd_ = ensure_hit_dice(c)
    if hd_["max"] < want:
        hd_["max"] = want; hd_["cur"] = min(want, hd_["cur"] + 1)
    crit = 19 if any(f["name"] == "Improved Critical" for f in c["features"]) else 20
    changes.append(f"crit range {crit}-20" if crit < 20 else "crit on 20")
    c.setdefault("build", {}).setdefault("levelups", []).append({"to": want, "asi": a.asi or None, "feat": a.feat or None,
                                                                 "hp_gain": total_gain, "cantrips": newc})
    return f"{c['name']} is now {c['class']} (level {want}):\n  " + "\n  ".join(changes)
