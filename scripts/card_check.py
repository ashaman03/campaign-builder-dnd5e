#!/usr/bin/env python3
"""How each card is tested before it goes to a DM (interview question `card_testing`; setting `card_testing` in settings.json).

  1 full   the sandbox playthrough + scorer (qa_run.py / qa_harness.py): slower, more usage, best tone and fight-feel feedback.
  2 quick  (DEFAULT) no playthrough; scripted checks only, about a minute.
  3 none   no testing; ONLY the integrity checks run.

  card_check.py --root R show                         the setting and what each mode runs
  card_check.py --root R set quick|full|none|1|2|3 --by "player's words"   change it (logged in shared/settings_log.jsonl)
  card_check.py --root R gate --card 02 [--left PCT]  run what the mode (after the usage guard) calls for.
        quick/none: on a pass, journals QA then QA_PASSED (reason says which mode); on a fail, journals QA_FAILED and lists problems.
        full: runs the quick checks first, then says to run the playthrough (it does not journal; qa_run.py score does).
  card_check.py --root R checks --card 02 [--only integrity]   run the checks without touching the journal

ALWAYS RUN (every mode, not optional): integrity = state/roll-log consistency (campaign.py check-state), NPC registry vs canon
  (names, pronouns, gender, alive), every NPC mention on the card matches the registry, sealed pointers resolve and GM-only lines have
  a trigger, the card's player-safe text shares no 7-word run with its sealed text (spoiler guard), no other card's sealed file is in
  the DM folder, and the DM's always-read kit (dm-all + rules profile, as assembled) is under 16,000 bytes.
QUICK ADDS: card structure and size, fight budget vs difficulty band, fights per card vs the fight_pacing/story ratio, the opening hook
  section (Party goal: why here / what they want / thoughts / first moves), and a trivializer warning (a fight whose foes burn or are
  fire-vulnerable against a party with fire spells; a warning, never a blocker).
Low plan usage (usage_guard.py) turns a full test into a quick check. It never makes a card leaner.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import append_jsonl, campaign_root, cb_home, now_iso, paths, read_json, settings  # noqa: E402

MODES = {"1": "full", "2": "quick", "3": "none"}
NAMES = {"full": "1", "quick": "2", "none": "3"}
DEFAULT = "quick"
INTEGRITY_PREFIXES = ("GM-only line", "pointer to missing sealed", "NPC-")
SHINGLE = 7


def parse_mode(text):
    """0.2.6: a negated mode word does not count ("I don't want a full test, just quick" -> quick); two live modes -> ask again."""
    s = " ".join(str(text).strip().lower().replace("’", "'").split())
    if s in MODES:
        return MODES[s]
    neg = re.compile(r"\b(not|no|never|don'?t|do not|without|skip the|rather not|instead of)\b[^.,;]{0,25}$")
    found = []
    for w, m in (("full", "full"), ("playthrough", "full"), ("quick", "quick"), ("scripted", "quick"), ("none", "none"),
                 ("skip it", "none"), ("skip test", "none"), ("skip testing", "none"), ("no test", "none"), ("don't test", "none"), ("no testing", "none")):
        for mm in re.finditer(re.escape(w), s):
            if m != "none" and neg.search(s[:mm.start()]):
                continue
            found.append(m)
    if not found:
        found = [MODES[d] for d in re.findall(r"\b([123])\b", s)]
    if len(set(found)) == 1:
        return found[0]
    raise ValueError(f"could not read a testing mode (full, quick or none) from '{text}'")


def mode_in_force(root):
    v = settings(root).get("card_testing", DEFAULT)
    try:
        return parse_mode(v)
    except ValueError:
        return DEFAULT


def _norm_words(t):
    return re.sub(r"[^a-z0-9' ]+", " ", t.lower().replace("’", "'")).split()


def player_safe_text(card_text):
    """The card minus lines that are GM-only/sealed pointers (those may mention sealed headings but not their text)."""
    keep = [l for l in card_text.splitlines() if "GM-only:" not in l and "Sealed:" not in l and "lookup gm" not in l and not l.lstrip().startswith("- Guard")]
    return "\n".join(keep)


KIT_CAP = 16000


def kit_bytes(root, card):
    """0.2.6: bytes the DM reads at every session start = always-read kit files (not on demand) + the rules profile.
    Measured on the real kit (dm/dmNN/kit) when it exists, else on what spawn would assemble (pinned dm-all + shared/rules_profile.md)."""
    P = paths(root)
    kd = P["dm"] / f"dm{card}" / "kit"
    km = read_json(kd / "kit_manifest.json")
    if km:
        tot = sum((kd / f"{i['id']}.md").stat().st_size for i in km["items"] if i["audience"] != "dm-ondemand" and (kd / f"{i['id']}.md").exists())
        return tot, f"assembled kit {kd}"
    ver = (read_json(P["lifecycle"], {}) or {}).get("supplies_version")
    snap = P["supplies_pinned"] / ver if ver else None
    if snap and (snap / "manifest.json").exists():
        base = sum((snap / i["path"].split("/", 1)[1]).stat().st_size for i in read_json(snap / "manifest.json")["items"] if i["audience"] == "dm-all")
        src = f"pinned {ver} dm-all"
    else:
        m = read_json(cb_home() / "supplies" / "manifest.json") or {"items": []}
        base = sum((cb_home() / i["path"]).stat().st_size for i in m["items"] if i["audience"] == "dm-all")
        src = "installed dm-all"
    rp = P["shared"] / "rules_profile.md"
    extra = rp.stat().st_size if rp.is_file() else 0
    return base + extra, f"{src} {base} + rules profile {extra}"


def integrity(root, card):
    """-> list of problems (empty = ok)."""
    from campaign import check_state  # noqa
    from plan_cards import card_paths, front_matter, party_size, validate_card, sealed_sections  # noqa
    P = paths(root)
    probs = []
    st = read_json(P["state"])
    if st is None:
        probs.append("no shared/state.json")
    else:
        npcs = (read_json(P["npc_shared"], {"npcs": []}) or {"npcs": []})["npcs"]
        probs += [f"state: {p}" for p in check_state(st, npcs)]
        canon = {n["id"]: n for n in (read_json(P["canon"] / "npc_registry.json", {"npcs": []}) or {"npcs": []})["npcs"]}
        for n in npcs:
            c = canon.get(n["id"])
            if c:
                for f in ("name", "pronouns", "gender"):
                    if c.get(f) is not None and n.get(f) != c.get(f):
                        probs.append(f"registry: {n['id']} {f} is {n.get(f)!r} in the shared registry but {c.get(f)!r} in the canon")
                if c.get("alive") is False and n.get("alive") is True:
                    probs.append(f"registry: {n['id']} is dead in the canon but alive in the shared registry")
    # 0.2.7 (playtest easy B2): one person, one id: no two registry entries share a name
    seen_n = {}
    for n in (read_json(P["npc_shared"], {"npcs": []}) or {"npcs": []})["npcs"]:
        k = n.get("name", "").strip().lower()
        if k in seen_n:
            probs.append(f"registry: {n.get('name')} is registered twice ({seen_n[k]} and {n.get('id')}); keep the canon id")
        seen_n[k] = n.get("id")
    from plan_cards import level_problems  # noqa
    probs += ["level: " + x for x in level_problems(root, card)]
    c, s = card_paths(root, card)
    card_text = c.read_text(encoding="utf-8")
    sealed_text = s.read_text(encoding="utf-8") if s.exists() else ""
    canon_reg = read_json(P["canon"] / "npc_registry.json", {"npcs": []})
    from plan_cards import budget_size  # noqa
    errs = validate_card(card_text, sealed_text, canon_reg, budget_size(root))  # 0.2.10 M2
    probs += [e for e in errs if e.startswith(INTEGRITY_PREFIXES)]
    # spoiler guard: the player-safe text must not repeat sealed text
    sh = set()
    for body in sealed_sections(sealed_text).values():
        w = _norm_words(body)
        sh |= {" ".join(w[i:i + SHINGLE]) for i in range(max(0, len(w) - SHINGLE + 1))}
    w = _norm_words(player_safe_text(card_text))
    hit = [" ".join(w[i:i + SHINGLE]) for i in range(max(0, len(w) - SHINGLE + 1)) if " ".join(w[i:i + SHINGLE]) in sh]
    if hit:
        probs.append(f"spoiler guard: the card's player-safe text repeats sealed text ('{hit[0][:50]}...')")
    d = P["dm"]
    if d.is_dir():
        for dd in sorted(d.glob("dm*")):
            if dd.name != f"dm{card}":
                continue
            sf = dd / "sealed.md"
            if sf.exists():
                own = set(sealed_sections(sealed_text))
                extra = set(sealed_sections(sf.read_text(encoding="utf-8"))) - own
                if extra:
                    probs.append(f"spoiler guard: {dd.name}/sealed.md has headings that are not card {card}'s: {sorted(extra)[:3]}")
    kb, detail = kit_bytes(root, card)
    if kb > KIT_CAP:
        probs.append(f"kit: the DM's always-read kit is {kb} bytes ({detail}); cap {KIT_CAP:,}. Shorten the rules profile "
                     "(rules_profile.py build fits it to the room left) or the supplies")
    return probs


def quick(root, card):
    """-> (problems, warnings) for the quick-check layer (beyond integrity)."""
    from hook_check import party_goal, FIELDS  # noqa
    from plan_cards import card_paths, front_matter, validate, sealed_sections  # noqa
    probs, warns = [], []
    from plan_cards import tier_mix_problems  # noqa
    errs = validate(root, card)
    probs += [e for e in errs if not e.startswith(INTEGRITY_PREFIXES)]
    probs += tier_mix_problems(root)
    c, s = card_paths(root, card)
    text = c.read_text(encoding="utf-8")
    lc = read_json(paths(root)["lifecycle"], {}) or {}
    legacy = lc.get("campaign_id") == "legacy-test-01" or (front_matter(text) or {}).get("pre_024") == "true"
    pg = party_goal(text)
    if not legacy:
        if pg is None:
            probs.append("opening hook: the card has no '## Party goal (player-safe)' section")
        else:
            missing = [f for f in FIELDS if f not in pg]
            if missing:
                probs.append(f"opening hook: Party goal is missing {missing}")
    sealed = s.read_text(encoding="utf-8") if s.exists() else ""
    st = read_json(paths(root)["state"], {}) or {}
    fire = any("fire" in " ".join(map(str, c_.get("spell_list", []) + c_.get("prepared_spells", []) + c_.get("features", []))).lower() or "Fireball" in json.dumps(c_) for c_ in st.get("party", []) if isinstance(c_, dict))
    for h, body in sealed_sections(sealed).items():
        if h.startswith("FIGHT_") and fire and re.search(r"burn easily|flammable|vulnerab\w* to fire|fire[- ]vulnerab", body, re.I):
            warns.append(f"{h}: foes burn or are fire-vulnerable and the party has fire spells; the fight may be trivial (tune it or add a counter)")
    probs += count_problems(text, sealed)
    from plan_cards import undersized_warning  # noqa
    uw_ = undersized_warning(root)  # 0.2.10 M2 (the owner): a warning, never a refusal
    if uw_:
        warns.append(uw_)
    import srd_data as D_  # 0.2.8 m39: an undead boss says whether it can be turned
    for h, body in sealed_sections(sealed).items():
        m_ = re.search(r"^fight: (\{.*\})\s*$", body, re.M)
        if not (h.startswith("FIGHT_") and m_):
            continue
        f_ = json.loads(m_.group(1))
        if not (f_.get("boss") or f_.get("set_piece")):
            continue
        names = {x["name"] for x in f_.get("monsters", [])} | {x["name"] for s_ in f_.get("stages") or [] for x in s_.get("monsters", [])}
        if any((D_.MONSTERS.get(n) or {}).get("family") == "undead" for n in names) and not re.search(r"^Turning:\s*(yes|no)\b", body, re.M | re.I):
            probs.append(f"{h}: undead in a boss fight; add a 'Turning: yes/no (WIS save +N)' line so the DM knows if Turn Undead works")
    return probs, warns


NUMW = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
        "a pair of": 2, "a dozen": 12}


COUNT_STOP = {"the", "a", "an", "of", "to", "and", "or", "spots", "spot", "sees", "see", "finds", "find", "hears", "hear", "notices",
              "notice", "reveals", "reveal", "beats", "beat", "against", "vs", "versus", "check", "save", "saves", "with", "for", "from", "at"}


def count_problems(card_text, sealed_text):
    """0.2.8 m9: a count the player-safe card text states for a fight creature matches the fight line (whole fight or stage 1)."""
    from plan_cards import sealed_sections  # noqa
    out = []
    safe = "\n".join(l for l in card_text.splitlines() if "GM-only:" not in l)
    for h, body in sealed_sections(sealed_text).items():
        m_ = re.search(r"^fight: (\{.*\})\s*$", body, re.M)
        if not (h.startswith("FIGHT_") and m_):
            continue
        f_ = json.loads(m_.group(1))
        groups = [f_.get("monsters", [])] + [s_.get("monsters", []) for s_ in f_.get("stages") or []]
        totals = {}
        for x in f_.get("monsters", []):
            totals[x["name"]] = totals.get(x["name"], 0) + x.get("count", 1)
        for name, n in totals.items():
            base = name.split()[-1]
            plural = re.escape(base) + "s?" + (f"|{re.escape(base[:-1])}ves" if base.lower().endswith("f") else "")
            rx = rf"\b(\d+|a dozen|a pair of|one|two|three|four|five|six|seven|eight|nine|ten)\s+(?:[a-z-]+\s+){{0,2}}(?:{plural})\b"
            for mm in re.finditer(rx, safe, re.I):
                # 0.2.9 (normal N1): "DC 13 Perception spots the goblin" is a check, not 13 goblins; words between the number and the
                # creature must be describing words, not a verb or "the"
                pre = safe[max(0, mm.start() - 12):mm.start()]
                if re.search(r"\b(DC|AC|HP|CR|level|lvl|\+|-)\s*$", pre, re.I):
                    continue
                between = mm.group(0).split()[1:-1] if mm.group(1).isdigit() or mm.group(1).lower() not in ("a dozen", "a pair of") else []
                if any(w.lower() in COUNT_STOP or w[0].isupper() for w in between):
                    continue
                said = int(mm.group(1)) if mm.group(1).isdigit() else NUMW[mm.group(1).lower()]
                ok_counts = {n} | {sum(x.get("count", 1) for x in g if x["name"] == name) for g in groups}
                if said in ok_counts or said <= 1:
                    continue
                # 0.2.9 (easy m9): "two kobold guards ... and two slingers" adds up within the sentence
                sent = next((x for x in re.split(r"(?<=[.!?\n])\s*", safe) if mm.group(0) in x), "")
                nums = [int(x) if x.isdigit() else NUMW[x.lower()] for x in re.findall(
                    r"(?<!DC )(?<!AC )\b(\d+|two|three|four|five|six|seven|eight|nine|ten)\s+(?=[a-z])", sent, re.I)]
                if sum(nums) in ok_counts or any(x in ok_counts for x in nums if x != said):
                    continue  # the sub-groups add up, or the same sentence already states the right total
                out.append(f"{h}: the card says '{mm.group(0)}' but the fight line has {n} {name} (fix the card text or the fight line)")
    return sorted(set(out))


def run_checks(root, card, only_integrity=False):
    t0 = time.time()
    ip = integrity(root, card)
    qp, qw = ([], []) if only_integrity else quick(root, card)
    return {"integrity_problems": ip, "quick_problems": qp, "warnings": qw, "seconds": round(time.time() - t0, 2)}


def effective_mode(root, left=None):
    setting = mode_in_force(root)
    from usage_guard import decide
    if setting == "full":
        d = decide(root, "full_test", left)
        if d["action"] == "downgrade_to_quick_check":
            return setting, "quick", d["line"]
    return setting, setting, ""


def gate(root, card, left=None):
    from lifecycle import add_step, last, load
    from plan_cards import card_paths as _cp
    if not _cp(root, card)[0].exists():  # 0.2.12 (easy B6): a clean error, not a traceback
        raise SystemExit(f"ERROR: card {card} is not installed (no cards/card_{card}.md); install it first: plan_cards.py install --src SRC --cards {card}")
    setting, eff, line = effective_mode(root, left)
    r = run_checks(root, card, only_integrity=(eff == "none"))
    r.update({"setting": setting, "mode": eff, "downgrade_line": line, "card": card})
    ok = not r["integrity_problems"] and not r["quick_problems"]
    r["passed"] = ok
    if eff == "full":
        r["next"] = (f"checks passed; now run the full test: qa_run.py prepare --card {card}, play it with qa_harness.py, then qa_run.py score"
                     if ok else "fix these first (they are cheap to fix before spending a full test)")
        return r
    lc = load(root)
    j = last(lc)
    from lifecycle import qa_fails, MAX_QA_LOOPS  # noqa
    if ok and j and j["card"] == card and j["step"] == "QA_FAILED" and qa_fails(lc, card) < MAX_QA_LOOPS:
        add_step(root, "QA", card)  # 0.2.7 (playtest easy B4 / brutal B8): a fixed card re-runs QA straight from QA_FAILED
        j = last(load(root))
    if ok:
        if j and j["card"] == card and j["step"] in ("PLANNED", "REVISED"):
            add_step(root, "QA", card)
        j = last(load(root))
        if j and j["card"] == card and j["step"] == "QA":
            add_step(root, "QA_PASSED", card, reason=f"card check ({eff}); integrity and spoiler checks ran")
        j = last(load(root))
        if j and j["card"] == card and j["step"] == "QA_PASSED":
            r["next"] = f"QA_PASSED journaled for card {card} ({'integrity checks only' if eff == 'none' else eff + ' check'}). spawn_dm.py prepare --card {card}"
        else:
            how = (f"QA failed {MAX_QA_LOOPS} times: the owner must approve another loop: "
                   f"lifecycle.py rollback --to QA --card {card} --reason \"<fixes>\" --extra-loop \"<who, when>\", then gate again"
                   if j and j["step"] == "QA_FAILED" else
                   f"step it there first (from VALIDATED or EXTENDED: step REVISING --card {card}, then step REVISED --card {card}), then gate again")
            r["next"] = (f"checks passed but nothing was journaled: card {card} is not at PLANNED, REVISED or QA_FAILED "
                         f"(journal says {j['step'] if j else 'empty'}); " + how)
            r["journaled"] = False
    else:
        if j and j["card"] == card and j["step"] in ("PLANNED", "REVISED"):
            add_step(root, "QA", card)
        j = last(load(root))
        if j and j["card"] == card and j["step"] == "QA":
            add_step(root, "QA_FAILED", card, reason="card check failed: " + "; ".join((r["integrity_problems"] + r["quick_problems"])[:3])[:300])
        r["next"] = (f"fix the problems in the card (or sealed block), then run gate again: from QA_FAILED it re-runs QA by itself "
                     f"(no step needed; at most {MAX_QA_LOOPS} failed loops before the owner must approve more)")
    return r


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("show")
    s = sub.add_parser("set"); s.add_argument("mode"); s.add_argument("--by", required=True)
    g = sub.add_parser("gate"); g.add_argument("--card", required=True); g.add_argument("--left", type=float)
    c = sub.add_parser("checks"); c.add_argument("--card", required=True); c.add_argument("--only", choices=["integrity"])
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    if a.cmd == "show":
        print(f"card_testing = {mode_in_force(root)} (1 full, 2 quick [default], 3 none)")
        print("always runs: integrity (state, registry vs canon, sealed pointers, spoiler guard, kit size)")
        print("quick adds: structure, fight budget, fights per card, opening hook, trivializer warning")
        print("full adds: the sandbox playthrough and scorer (more usage); low plan usage turns it into a quick check")
        return 0
    if a.cmd == "set":
        try:
            m = parse_mode(a.mode)
        except ValueError as e:
            raise SystemExit(f"ERROR: {e}")
        f = root / "settings.json"
        st = read_json(f, {}) or {}
        old = st.get("card_testing", DEFAULT)
        st["card_testing"] = m
        from cb_common import atomic_write_json
        atomic_write_json(f, st)
        append_jsonl(root / "shared" / "settings_log.jsonl", {"at": now_iso(root), "setting": "card_testing", "from": old, "to": m, "by": a.by})
        print(f"card_testing: {old} -> {m}"); return 0
    if a.cmd == "checks":
        r = run_checks(root, a.card, a.only == "integrity")
        print(json.dumps(r, indent=2))
        return 1 if r["integrity_problems"] or r["quick_problems"] else 0
    r = gate(root, a.card, a.left)
    print(json.dumps(r, indent=2))
    if r["downgrade_line"]:
        print("TELL THE PLAYER: " + r["downgrade_line"])
    return 0 if r["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
