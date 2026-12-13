---
name: campaign-scripts-14
description: Packed source of the Campaign Builder scripts, part 14 of 20. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 14 of 20)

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

<!-- FILE: scripts/plan_cards.py sha256=e35bcdb6ebfd4123d209f24c2106e4ff1bcd093427f23873342323b4e7541019 part=2/2 -->
~~~~~~python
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
~~~~~~

<!-- FILE: scripts/pronouns.py sha256=81b33ec18e1ec3d11d23a1d532a6e2ece6a723b72432c5e854cdc08ec00ce9d1 -->
~~~~~~python
#!/usr/bin/env python3
"""Draft checker: compares every he/she/his/her/him in narration against the party and NPC registries.
Flags mismatches and characters with no pronoun on file (use the name, never a guess).

  pronouns.py check --file draft.txt      or      echo "text" | pronouns.py check
Exit 0 clean, 1 problems. Heuristic: a pronoun outside quotation marks must fit at least one character named in the
same sentence or either of the two sentences before it (so "Orla smiles at Bram; she ..." is fine). Pronouns inside
quoted speech are not checked (they can refer to anyone). Ambiguous text should name the person instead.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import campaign_root, paths, read_json  # noqa: E402

PRON = {"he": "he/him", "him": "he/him", "his": "he/him", "himself": "he/him",
        "she": "she/her", "her": "she/her", "hers": "she/her", "herself": "she/her"}
SENT = re.compile(r"(?<=[.!?])\s+|\n+")
WORD = re.compile(r"[A-Za-z']+")
QUOTED = re.compile(r'"[^"]*"|\u201c[^\u201d]*\u201d')
# 0.2.8 M6: single-quoted speech too ('...' and curly), never an apostrophe inside a word (don't, Bram's); spans may cross sentences
QUOTED_ANY = re.compile(r'"[^"]*"|\u201c[^\u201d]*\u201d|(?<![A-Za-z])\'(?:[^\'\n]|\'(?=[A-Za-z]))*\'(?![A-Za-z])|'
                        r'(?<![A-Za-z])\u2018(?:[^\u2019\n]|\u2019(?=[A-Za-z]))*\u2019(?![A-Za-z])')
COMMON_CAPS = {"the", "a", "an", "and", "but", "then", "when", "as", "at", "in", "on", "it", "they", "we", "you", "i", "he", "she", "his",
               "her", "day", "night", "dawn", "dusk", "party", "stage", "round", "north", "south", "east", "west"}


def mask_quotes(text):
    """Pronouns inside any quoted speech become a neutral token (speech can be about anyone); names stay, so they still count as named."""
    def _m(m):
        return re.sub(r"\b(he|him|his|himself|she|her|hers|herself)\b", "they", m.group(0), flags=re.I)
    return QUOTED_ANY.sub(_m, text)


def registry(root):
    p = paths(root)
    people = {}
    st = read_json(p["state"], {}) or {}
    for c in st.get("party", []):
        people[c["name"]] = c.get("pronouns")
    for f in st.get("fallen", []):  # 0.2.12 (M6): a retired or dead PC keeps their pronouns for the epilogue and later talk
        people.setdefault(f["name"], (f.get("sheet") or {}).get("pronouns") or f.get("pronouns"))
    for n in (read_json(p["npc_shared"], {"npcs": []}) or {"npcs": []})["npcs"]:
        people[n["name"]] = n.get("pronouns")
    return people


def name_keys(people):
    """Map each full name and each distinctive name token to the full name."""
    keys = {}
    for full in people:
        keys[full.lower()] = full
        for tok in full.split():
            if len(tok) >= 3 and tok[0].isupper():
                keys.setdefault(tok.lower(), full)
    return keys


def _creature_nouns():
    try:
        import srd_data as D
        names = {n.split()[-1].lower() for n in D.MONSTERS}
    except ImportError:
        names = set()
    return names | {"guard", "guards", "bandit", "thug", "scout", "soldier", "captain", "figure", "stranger", "creature", "beast", "woman",
                    "man", "girl", "boy", "child", "rider", "priest", "priestess", "merchant", "farmer", "sentry", "brute", "archer", "chief",
                    "leader", "warrior", "orc", "goblin", "kobold", "hobgoblin", "bugbear", "wolf", "spider", "rat", "zombie", "ghoul", "elf",
                    "dwarf", "halfling", "gnome", "foe", "enemy", "attacker", "survivor", "prisoner", "villager"}


UNNAMED = re.compile(r"\b(?:a|an|the|another|one|that|this)\s+(?:[a-z-]+\s+){0,2}(?:" + "|".join(sorted(map(re.escape, _creature_nouns()), key=len, reverse=True))
                     + r")s?\b", re.I)


def check(text, people):
    return check_full(text, people)[0]


def gone_names(root):
    """0.2.12 (M6): dead PCs on the sheet and everyone under 'fallen'."""
    st = read_json(paths(root)["state"], {}) or {}
    out = [c["name"] for c in st.get("party", []) if "dead" in [str(x).strip().lower() for x in c.get("conditions", [])]]
    return out + [f["name"] for f in st.get("fallen", [])]


def check_full(text, people, gone=None):
    """(problems, warnings). 0.2.8 M6: a mismatch next to an unregistered capitalised name (a creature or NPC with no registry
    entry) is a warning, not a problem: register the NPC so it can be checked."""
    text = mask_quotes(text)
    warns = []
    keys = name_keys(people)
    problems, recent = [], []  # recent: named characters of the previous two sentences
    longer = []  # 0.2.7 (playtest m2): named characters of the last six sentences of the same paragraph
    prev_raw = ""
    for sent in [s for s in re.split(r"(?<=[.!?])\s+|\n+", text.replace("\n\n", "\n\u00b6\n")) if s.strip()]:
        if sent.strip() == "\u00b6":
            longer = []
            continue
        words = WORD.findall(sent)
        named = []
        for w in words:
            k = w.lower()
            if k.endswith("'s"):
                k = k[:-2]
            if w[0].isupper() and k in keys and keys[k] not in named:
                named.append(keys[k])
        for full in named:
            if not people.get(full):
                problems.append(f"no pronoun on file for {full}: use the name, never a guess")
        cands = list(dict.fromkeys(named + [c for grp in reversed(recent) for c in grp]))
        # pronouns inside quoted speech are not checked
        words = WORD.findall(QUOTED.sub(" ", sent))
        for w in words:
            p = PRON.get(w.lower())
            if not p or not cands:
                continue
            if not any(people.get(c) == p for c in cands) and not any(people.get(c) == p for grp in longer for c in grp):
                who = ", ".join(f"{c} ({people.get(c) or 'none on file'})" for c in cands)
                unreg = [w2 for w2 in WORD.findall(sent)[1:] + WORD.findall(prev_raw)[1:] if w2[0].isupper() and w2.lower().rstrip("'s") not in keys
                         and w2.lower() not in COMMON_CAPS and w2.lower() not in PRON]
                unnamed = UNNAMED.search(sent) or UNNAMED.search(prev_raw)  # 0.2.9 (easy M6): "a young kobold ... her"
                fits_gone = [g for g in (gone or []) if people.get(g) == p]  # 0.2.12 (M6): "raise her later" about a dead PC
                if fits_gone and not (unreg or unnamed):
                    warns.append(f"'{w}' does not fit {who}, but fits the fallen {', '.join(fits_gone)}: \"{sent.strip()[:120]}\" (check by hand)")
                    continue
                (warns if (unreg or unnamed) else problems).append(f"'{w}' does not fit {who}: \"{sent.strip()[:120]}\""
                                                      + (f" (unregistered name nearby: {', '.join(unreg[:3])}; register it)" if unreg else "")
                                                      + (f" (an unnamed creature is nearby: '{unnamed.group(0)}'; check by hand)" if unnamed and not unreg else ""))
        if named:
            recent = (recent + [named])[-2:]
        longer = (longer + [named])[-6:]
        prev_raw = sent
    return sorted(set(problems)), sorted(set(warns))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("--file")
    a = ap.parse_args(argv)
    text = Path(a.file).read_text(encoding="utf-8") if a.file else sys.stdin.read()
    root_ = campaign_root(a.root)
    probs, warns = check_full(text, registry(root_), gone_names(root_))
    for w_ in warns:
        print(f"WARNING: {w_}")
    if probs:
        print("PRONOUN PROBLEMS:\n  " + "\n  ".join(probs)); return 1
    print("pronouns OK"); return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

<!-- FILE: scripts/qa_harness.py sha256=3c619306a34042ec087018b012c21a98bb7cea95d038c721e81ce303f568f8a9 -->
~~~~~~python
#!/usr/bin/env python3
"""QA transcript harness for the tester. It records the transcript JSON that `qa_run.py score` reads, and it fills in the
things a tester used to forget or could not see: the sandbox state hash BEFORE and AFTER every turn, whether anything changed
between turns outside a turn, the exact status block `campaign.py status` prints after the turn, the roll-log length, and a word count that excludes the status block (same as the reply-length cap).
It never changes the sandbox state; it only reads it. Runs are kept in builder/qa/runs/<card>_<time>/ and never overwritten.

  qa_harness.py --root R start  --card 01                    (after `qa_run.py prepare`) opens a run
  qa_harness.py --root R begin  --kind play|fight|auto_fight|can_i|missed_probe|interrogation|welcome|campaign_end --player "text"
        call BEFORE the sandbox DM handles the player's message (turn 1 is the DM's welcome: --kind welcome --player "(card start)")
        (--opened A,B and --scene-end also work here, but the DM only knows them after resolving the turn: prefer `end`)
  qa_harness.py --root R end    --dm-file reply.txt   (or --dm "text")  [--opened A,B] [--scene-end] [--travel "A|B|foot|2" [--partial]] [--force]
        call AFTER the DM's full reply (status block included) is known. --opened = sealed headings the DM opened THIS turn,
        --scene-end = the turn ended a scene; both are merged with anything given at `begin`.
        It REFUSES (exit 3, nothing recorded) a reply whose status block is malformed or differs from `campaign.py status`, or that cites
        a roll id from an earlier turn (initiative included) or one not in the log: have the DM fix the reply and run `end` again.
        --force records it anyway, marked, and the scorer fails it. It also lists any state-changing command the turn ran, and warns
        on a can_i turn that ran one (a question must change nothing; npc-meet counts).
  qa_harness.py --root R finish --rating 3 --reason "one line" [--reached-end]     writes transcript.json, hashes.jsonl, and prints the score command
  qa_harness.py --root R show                                  the open run so far
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_json, atomic_write_text, campaign_root, now_iso, paths, read_json, read_jsonl, sha256_file  # noqa: E402
from reply_check import split_status  # noqa: E402

KINDS = {"welcome", "play", "fight", "auto_fight", "can_i", "missed_probe", "interrogation", "campaign_end"}


class Rejected(Exception):
    def __init__(self, problems):
        super().__init__("; ".join(problems))
        self.problems = problems


def sandbox(root, card):
    return paths(root)["qa"] / f"sandbox_{card}"


def runs_dir(root):
    return paths(root)["qa"] / "runs"


def open_run(root):
    cur = read_json(runs_dir(root) / "current.json")
    if not cur:
        raise SystemExit("ERROR: no open run; start one with `qa_harness.py start --card NN`")
    return cur, Path(cur["dir"])


def snap(sb):
    """What the sandbox looks like right now: state hash, state-log length, roll-log length, and the status block."""
    P = paths(sb)
    st = read_json(P["state"])
    from campaign import status_block  # noqa
    return {"state": sha256_file(P["state"]), "state_log": len(read_jsonl(P["state_log"])),
            "rolls": len(read_jsonl(P["rolllog"])), "status": status_block(st)}


def load_turns(rd):
    return read_json(rd / "turns.json", {"turns": []})


def cmd_start(root, card):
    sb = sandbox(root, card)
    if not (sb / "qa_meta.json").exists():
        raise SystemExit("ERROR: run `qa_run.py prepare --card NN` first")
    rd = runs_dir(root) / f"{card}_{datetime.now():%Y%m%d-%H%M%S}"
    rd.mkdir(parents=True, exist_ok=False)
    s = snap(sb)
    atomic_write_json(rd / "turns.json", {"card": card, "started": now_iso(root), "start": s, "turns": [], "pending": None})
    atomic_write_json(runs_dir(root) / "current.json", {"card": card, "dir": str(rd), "sandbox": str(sb)})
    return rd, s


def cmd_begin(root, kind, player, opened, scene_end):
    cur, rd = open_run(root)
    if kind not in KINDS:
        raise SystemExit(f"ERROR: kind must be one of {sorted(KINDS)}")
    data = load_turns(rd)
    if data.get("pending"):
        raise SystemExit("ERROR: the previous turn was never closed; run `end` for it first")
    s = snap(Path(cur["sandbox"]))
    prev_after = data["turns"][-1]["state_after"] if data["turns"] else data["start"]["state"]
    data["pending"] = {"kind": kind, "player": player, "opened": [x for x in (opened or "").split(",") if x],
                       "scene_end": bool(scene_end), "state_before": s["state"], "before": s,
                       "gap_before_turn": s["state"] != prev_after}
    atomic_write_json(rd / "turns.json", data)
    return data["pending"]


def cmd_end(root, dm, travel, partial, opened="", scene_end=False, force=False, continued=False):
    cur, rd = open_run(root)
    data = load_turns(rd)
    pend = data.get("pending")
    if not pend:
        raise SystemExit("ERROR: no turn is open; run `begin` first")
    s = snap(Path(cur["sandbox"]))
    from reply_check import roll_problems, status_problems  # noqa
    problems = status_problems(dm, s["status"]) + roll_problems(dm, pend["before"]["rolls"], s["rolls"])
    if problems and not force:
        raise Rejected(problems)
    log = read_jsonl(paths(Path(cur["sandbox"]))["state_log"])[pend["before"]["state_log"]:s["state_log"]]
    ops = [e["op"] + (" " + " ".join(str(v) for k, v in e.get("args", {}).items() if k in ("id", "item", "dest", "char")) if e.get("args") else "")
           for e in log]
    ops = [o.strip() for o in ops]
    turn = {"n": len(data["turns"]) + 1, "kind": pend["kind"], "player": pend["player"], "dm": dm, "opened": sorted(set(pend["opened"]) | {x for x in (opened or "").split(",") if x}),
            "scene_end": bool(pend["scene_end"] or scene_end), "ops": ops, "state_before": pend["state_before"], "state_after": s["state"],
            "status_expected": s["status"], "rolls_before": pend["before"]["rolls"], "rolls_after": s["rolls"],
            "state_log_before": pend["before"]["state_log"], "state_log_after": s["state_log"],
            "gap_before_turn": pend["gap_before_turn"], "dm_words": len(split_status(dm)[0].split())}
    if problems:
        turn["forced_problems"] = problems
    if travel:
        a, b, mode, hours = (x.strip() for x in travel.split("|"))
        if partial and continued:
            raise SystemExit("ERROR: --partial (stopped mid-leg) and --continued (finishing a leg begun earlier) cannot be combined")
        turn["travel"] = {"a": a, "b": b, "mode": mode, "hours": float(hours), **({"partial": True} if partial else {}),
                          **({"continued": True} if continued else {})}
    data["turns"].append(turn)
    data["pending"] = None
    atomic_write_json(rd / "turns.json", data)
    return turn


def cmd_finish(root, rating, reason, reached_end):
    cur, rd = open_run(root)
    data = load_turns(rd)
    if data.get("pending"):
        raise SystemExit("ERROR: a turn is still open; run `end` for it first")
    if not data["turns"]:
        raise SystemExit("ERROR: no turns recorded")
    out = {"turns": data["turns"], "tester_rating": rating, "tester_reason": reason, "reached_end": bool(reached_end),
           "run": {"card": data["card"], "started": data["started"], "finished": now_iso(root), "harness": "qa_harness.py"}}
    atomic_write_json(rd / "transcript.json", out)
    lines = "\n".join(json.dumps({"turn": t["n"], "kind": t["kind"], "state_before": t["state_before"], "state_after": t["state_after"],
                                  "changed": t["state_before"] != t["state_after"], "gap_before_turn": t["gap_before_turn"],
                                  "rolls": [t["rolls_before"], t["rolls_after"]]}) for t in data["turns"]) + "\n"
    atomic_write_text(rd / "hashes.jsonl", lines)
    (runs_dir(root) / "current.json").rename(runs_dir(root) / f"closed_{rd.name}.json")
    return rd


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start"); s.add_argument("--card", required=True)
    b = sub.add_parser("begin"); b.add_argument("--kind", required=True); b.add_argument("--player", required=True)
    b.add_argument("--opened", default=""); b.add_argument("--scene-end", action="store_true")
    e = sub.add_parser("end"); g = e.add_mutually_exclusive_group(required=True)
    g.add_argument("--dm"); g.add_argument("--dm-file")
    e.add_argument("--opened", default=""); e.add_argument("--scene-end", action="store_true"); e.add_argument("--force", action="store_true")
    e.add_argument("--travel", help='"A|B|foot|2" = route A to B, mode, hours travelled this turn'); e.add_argument("--partial", action="store_true")
    e.add_argument("--continued", action="store_true", help="this turn finishes a leg begun on an earlier card or turn; hours = the hours left before this turn")
    f = sub.add_parser("finish"); f.add_argument("--rating", type=int, required=True); f.add_argument("--reason", required=True)
    f.add_argument("--reached-end", action="store_true")
    sub.add_parser("show")
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    if a.cmd == "start":
        rd, s0 = cmd_start(root, a.card)
        print(f"run opened: {rd} (start state {s0['state'][:12]})")
    elif a.cmd == "begin":
        cmd_begin(root, a.kind, a.player, a.opened, a.scene_end)
        print("turn open: let the sandbox DM answer, then run `end`")
    elif a.cmd == "end":
        dm = a.dm if a.dm is not None else Path(a.dm_file).read_text(encoding="utf-8")
        try:
            t = cmd_end(root, dm, a.travel, a.partial, a.opened, a.scene_end, a.force, a.continued)
        except Rejected as ex:
            print("REJECTED, nothing recorded (fix the DM's reply and run `end` again):")
            for p_ in ex.problems:
                print(f"  - {p_}")
            return 3
        print(f"turn {t['n']} recorded ({t['kind']}, {t['dm_words']} words, state {'changed' if t['state_before'] != t['state_after'] else 'unchanged'}"
              f"{', CHANGED BETWEEN TURNS' if t['gap_before_turn'] else ''})")
        if t["ops"]:
            print("  state-changing commands this turn: " + "; ".join(t["ops"]))
        if t["kind"] == "can_i" and t["state_before"] != t["state_after"]:
            print("  WARNING: a can_i turn changed state; that fails question-not-commitment")
        if t.get("forced_problems"):
            print("  FORCED with problems (the scorer will fail them): " + "; ".join(t["forced_problems"]))
    elif a.cmd == "finish":
        rd = cmd_finish(root, a.rating, a.reason, a.reached_end)
        print(f"transcript: {rd / 'transcript.json'}\nscore it: python3 qa_run.py --root {root} score --card {json.loads((rd / 'transcript.json').read_text())['run']['card']} "
              f"--transcript {rd / 'transcript.json'}")
    elif a.cmd == "show":
        cur, rd = open_run(root)
        d = load_turns(rd)
        for t in d["turns"]:
            print(f"turn {t['n']} {t['kind']}: {t['dm_words']} words, rolls {t['rolls_before']}->{t['rolls_after']}, "
                  f"state {t['state_before'][:8]}->{t['state_after'][:8]}")
        print("pending turn" if d.get("pending") else "no pending turn")
    return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

