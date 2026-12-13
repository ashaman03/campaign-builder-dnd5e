---
name: campaign-scripts-3
description: Packed source of the Campaign Builder scripts, part 3 of 20. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 3 of 20)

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

<!-- FILE: scripts/campaign.py sha256=d3f00d7cf01e5f9db199c37843ca8e77ffd4a296994002d7afa2c603493725d8 part=2/2 -->
~~~~~~python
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
~~~~~~

