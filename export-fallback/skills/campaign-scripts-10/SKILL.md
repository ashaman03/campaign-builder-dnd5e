---
name: campaign-scripts-10
description: Packed source of the Campaign Builder scripts, part 10 of 20. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 10 of 20)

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

<!-- FILE: scripts/lore_import.py sha256=bffd11d98b4bc4752923a80c19aac1c36d1c36e4892ec7268aa4291a2da88ff6 -->
~~~~~~python
#!/usr/bin/env python3
"""Import an earlier campaign's world bible into a NEW campaign (same universe, different time). Never writes to the old campaign.

  lore_import.py --root NEW import --from OLD --years +25|-40 [--party-role legend|present|none] [--bible FILE]
      Reads OLD's latest export/world_bible*.json (validates it first; refuses on problems), applies the time shift, and writes
        NEW/shared/lore.json          DM-visible: the revealed canon, time-shifted, plus the player-safe "gap" section
        NEW/builder/lore_sealed.json  builder only: sealed lore carried as-is, plus anything hidden because it is in the new era's future
        NEW/builder/lore_import_report.md  builder only: what changed and what still needs the author's decision
        NEW/builder/lore_log.jsonl    every import/override/gap note, appended
  lore_import.py --root NEW set-fate --npc ID --fate alive|dead|missing [--note T]   author override of a time-shift result
  lore_import.py --root NEW gap-note --text T                                         add a player-safe line to the gap section
  lore_import.py --root NEW leakcheck                                                  sealed lore must not appear in anything a DM or the player can read
  lore_import.py --root NEW show [--section S]

Time shift (deterministic, so a re-run gives the same answer):
  forward (+N): NPCs age N years (age is the NPC's `age`, else an assumed 40, marked 'assumed'); a living NPC may have died of age:
    chance 0 up to age 55, then 2.5% per year over 55 (98% cap), rolled from a hash of campaign id + NPC id + years; dead stay dead;
    missing stay missing (author decides). The old party becomes legend (or stays present with --party-role present, option 2+3).
    Factions: the end-of-campaign state is kept as 'state then'; what they are now is for the author to decide.
    Timeline, items and old hooks become history ("N years ago").
  backward (-N): the old campaign's events are in this era's FUTURE: they move to the builder-only file. NPCs are N years younger
    (not yet born if that is below 0), alive, and have not met the party. Factions, items, legend and threads are hidden.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import append_jsonl, atomic_write_json, atomic_write_text, campaign_root, ensure_layout, now_iso, paths, read_json  # noqa: E402
import lore_export as LE  # noqa: E402

ASSUMED_AGE = 40


def parse_years(text):
    m = re.fullmatch(r"\s*([+-]?)\s*(\d{1,4})\s*", str(text))
    if not m or int(m.group(2)) == 0:
        raise SystemExit(f"ERROR: --years must be like +25 or -40 (not 0): got {text!r}")
    return -int(m.group(2)) if m.group(1) == "-" else int(m.group(2))


def roll(campaign_id, npc_id, years):
    h = hashlib.sha256(f"{campaign_id}|{npc_id}|{years}".encode()).hexdigest()
    return int(h[:8], 16) % 10000 / 10000


def p_dead_of_age(age):
    return 0.0 if age <= 55 else min(0.98, (age - 55) * 0.025)


def shift(bible, years, party_role):
    r = bible["revealed"]
    cid = bible["campaign_id"]
    fwd = years > 0
    n = abs(years)
    when = f"{n} years" + (" after" if fwd else " before")
    pending, gap, future = [], [], {}
    npcs = []
    for e in r["npcs"]:
        x = dict(e)
        age = e.get("age")
        assumed = age is None
        base = ASSUMED_AGE if assumed else age
        tag = " (age assumed)" if assumed else ""
        if fwd:
            na = base + n
            x["age_now"], x["age_assumed"] = na, assumed
            if e["fate"] == "alive":
                if na > 100 or roll(cid, e["id"], years) < p_dead_of_age(na):
                    x["fate"] = "dead"; x["fate_note"] = f"died of age in the {n} years since"
                    gap.append(f"{e['name']} has died in the {n} years since.")
                else:
                    gap.append(f"{e['name']} ({e['role']}) is about {na} now{tag}.")
            elif e["fate"] == "missing":
                pending.append(f"{e['name']} was missing at the end: decide what became of them (`set-fate`).")
            x["relationship_to_party"] = f"{e['relationship_to_party']} (as of {n} years ago)" if e.get("relationship_to_party") else ""
            npcs.append(x)
        else:
            na = base - n
            if na < 0:
                future.setdefault("not_yet_born_npcs", []).append({"id": e["id"], "name": e["name"], "age_then": na})
                continue
            x.update({"age_now": na, "age_assumed": assumed, "fate": "alive", "relationship_to_party": "has not met the party yet"})
            if e.get("revealed_secret"):
                future.setdefault("hidden_revealed", []).append({"id": e["id"], "revealed_secret": x.pop("revealed_secret")})
            x.pop("fate_note", None)
            npcs.append(x)
            if e["fate"] != "alive":
                future.setdefault("later_fates", []).append({"id": e["id"], "name": e["name"], "fate": e["fate"]})
    places = []
    chap_places = {}
    for p in r["places"]:
        q = dict(p)
        txt = " ".join(ev for t in r["timeline"] for ev in t["events"])
        if fwd and p["name"].lower() in txt.lower():
            chap_places[p["name"]] = [t["chapter"] for t in r["timeline"] if any(p["name"].lower() in ev.lower() for ev in t["events"])]
            q["era_note"] = f"the scene of events {n} years ago; it may have changed since"
            gap.append(f"{p['name']} was the scene of events {n} years ago.")
        elif not fwd:
            q["era_note"] = f"as it stood {n} years before the earlier campaign; later changes have not happened yet"
        places.append(q)
    out = {"setting": r["setting"], "premise_old_campaign": r.get("premise_player_safe", ""), "places": places,
           "ride_time_chart": r["ride_time_chart"], "npcs": npcs}
    if fwd:
        out["factions"] = [{"name": f["name"], "state_then": f["state_at_end"], "state_now": "unknown (the author decides)"} for f in r["factions"]]
        for f in r["factions"]:
            pending.append(f"Faction {f['name']}: write what it is now (`gap-note`); it was: {f['state_at_end']}")
        out["canon_facts"] = r.get("canon_facts", [])
        out["history"] = [{"years_ago": n, "chapter": t["chapter"], "title": t["title"], "events": t["events"]} for t in r["timeline"]]
        out["items"] = [dict(i, note=f"last known {n} years ago") for i in r["items"]]
        out["old_hooks"] = [dict(t, note=f"unresolved {n} years ago") for t in r["open_threads"]]
        if party_role == "legend":
            out["legend"] = {"years_ago": n, "members": r["party_legacy"]["members"], "remembered_for": r["party_legacy"]["remembered_for"],
                             "notes": r["party_legacy"]["author_notes"]}
            gap.append(f"The old party is {n} years gone; the world tells it as legend: " + ", ".join(m["name"] for m in r["party_legacy"]["members"]) + ".")
        elif party_role == "present":
            out["party_continues"] = {"years_passed": n, "members": [m["name"] for m in r["party_legacy"]["members"]]}
            gap.append(f"{n} years have passed for the party as well.")
    else:
        out["factions"] = [{"name": f["name"], "state": f"as it stood {n} years before the earlier campaign (the author decides)"} for f in r["factions"]]
        for f in r["factions"]:
            pending.append(f"Faction {f['name']}: write its state {n} years before the earlier campaign (`gap-note`).")
        future.update({"canon_facts": r.get("canon_facts", []), "history": r["timeline"], "items": r["items"], "open_threads": r["open_threads"], "party_legacy": r["party_legacy"],
                       "factions_at_end": r["factions"], "note": f"the earlier campaign is {n} years in this era's future"})
        gap.append(f"This is {n} years before the earlier campaign. None of its events have happened.")
    out["names"] = r["names"]
    out["gap"] = {"years": years, "direction": "forward" if fwd else "back", "when": when + " the earlier campaign",
                  "party_role": party_role if fwd else "none", "lines": [g.strip() for g in gap if g.strip()]}
    return out, future, pending, chap_places


def do_import(old, new, years_text, party_role, bible_file=None):
    old_given = old is not None
    old, new = Path(old or "."), Path(new)
    years = parse_years(years_text)
    if old_given and old.resolve() == new.resolve():
        raise SystemExit("ERROR: --from and --root are the same folder")
    bf = Path(bible_file) if bible_file else LE.latest_bible(old)
    if not bf or not bf.exists():
        raise SystemExit(f"ERROR: {old} has no world bible; run `lore_export.py --root {old} export` (it only adds files under export/)")
    bible = json.loads(bf.read_text(encoding="utf-8"))
    if bible.get("foreign"):
        from foreign_import import validate_bible
        errs, _ = validate_bible(bible)
    else:
        errs, _ = LE.validate(old, bf)
    if errs:
        raise SystemExit("ERROR: the world bible does not validate; nothing imported:\n  " + "\n  ".join(errs))
    P = ensure_layout(new)
    if (P["shared"] / "lore.json").exists():
        raise SystemExit("ERROR: shared/lore.json already exists in the new campaign; not overwriting")
    lore, future, pending, chap_places = shift(bible, years, party_role)
    lore.update({"schema": 1, "from_campaign": bible["campaign_id"], "source_bible": bf.name, "source_bible_sha256": LE.sha256_file(bf),
                 "imported_at": now_iso(new), "layer": "revealed canon, time-shifted (DM-visible; no sealed lore)"})
    sealed = {"schema": 1, "from_campaign": bible["campaign_id"], "years": years, "sealed": bible["sealed"], "future_of_this_era": future,
              "rule": "builder side only. Never into a DM kit, DM folder, shared/ or player text unless this campaign's cards reveal it in play."}
    atomic_write_json(P["shared"] / "lore.json", lore)
    atomic_write_json(P["builder"] / "lore_sealed.json", sealed)
    rep = [f"# Lore import report (builder only)", "", f"From {bible['campaign_id']} ({bf.name}), shift {years:+d} years, party role {lore['gap']['party_role']}.", "",
           "## What changed in the gap (player-safe lines, also in shared/lore.json)"] + [f"- {l}" for l in lore["gap"]["lines"]] + \
          ["", "## Needs the author's decision"] + ([f"- {p}" for p in pending] or ["- nothing"]) + \
          ["", "## Hidden from the DM (sealed lore and this era's future)", f"- {len(bible['sealed'].get('npc_secrets', []))} NPC secrets, "
           f"{len(bible['sealed'].get('unmet_npcs', []))} unmet NPCs, {len(bible['sealed'].get('sealed_sections', []))} sealed card sections, "
           f"future-of-era keys: {sorted(future)}"]
    atomic_write_text(P["builder"] / "lore_import_report.md", "\n".join(rep) + "\n")
    append_jsonl(P["builder"] / "lore_log.jsonl", {"at": now_iso(new), "op": "import", "from": bible["campaign_id"], "years": years,
                                                      "party_role": lore["gap"]["party_role"], "bible_sha256": lore["source_bible_sha256"]})
    leaks = leakcheck(new)
    if leaks:
        raise SystemExit("ERROR: sealed lore reached a player/DM-readable file:\n  " + "\n  ".join(leaks))
    return lore, pending


def readable_files(root):
    """Everything a DM or the player can read: shared/, recaps/, DM folders (kit + startup, not sealed.md/card.md), carry notes."""
    P = paths(root)
    out = [f for f in P["shared"].rglob("*") if f.is_file() and f.name not in ("rolllog.jsonl",)]
    out += [f for f in P["recaps"].rglob("*") if f.is_file()]
    for f in P["dm"].rglob("*"):
        if f.is_file() and f.name not in ("sealed.md", "card.md"):
            out.append(f)
    carry = P["builder"] / "carry"
    out += [f for f in carry.rglob("*") if f.is_file()] if carry.is_dir() else []
    return out


def leakcheck(root):
    root = Path(root)
    P = paths(root)
    sf = P["builder"] / "lore_sealed.json"
    if not sf.exists():
        return []
    sealed = read_json(sf)["sealed"]
    bad = []
    for f in readable_files(root):
        try:
            text = f.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for l in LE.leaks(text, sealed):
            bad.append(f"{f.relative_to(root)}: '{l}'")
    return bad


def load_lore(root):
    f = paths(root)["shared"] / "lore.json"
    d = read_json(f)
    if d is None:
        raise SystemExit("ERROR: no shared/lore.json in this campaign")
    return f, d


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("import"); i.add_argument("--from", dest="old"); i.add_argument("--years", required=True)
    i.add_argument("--party-role", choices=["legend", "present", "none"], default="legend"); i.add_argument("--bible")
    sf = sub.add_parser("set-fate"); sf.add_argument("--npc", required=True); sf.add_argument("--fate", required=True, choices=sorted(LE.FATES)); sf.add_argument("--note", default="")
    gn = sub.add_parser("gap-note"); gn.add_argument("--text", required=True)
    sub.add_parser("leakcheck")
    sh = sub.add_parser("show"); sh.add_argument("--section")
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    P = paths(root)
    if a.cmd == "import":
        lore, pending = do_import(a.old, root, a.years, a.party_role, a.bible)
        print(f"imported {lore['from_campaign']} lore, shift {lore['gap']['years']:+d} years: {len(lore['npcs'])} NPCs, {len(lore['places'])} places")
        for l in lore["gap"]["lines"]: print(f"  gap: {l}")
        for p in pending: print(f"  TODO: {p}")
        return 0
    if a.cmd == "set-fate":
        f, d = load_lore(root)
        e = next((x for x in d["npcs"] if x["id"] == a.npc), None)
        if not e:
            raise SystemExit(f"ERROR: {a.npc} is not in this campaign's lore")
        e["fate"] = a.fate
        if a.note: e["fate_note"] = a.note
        atomic_write_json(f, d)
        append_jsonl(P["builder"] / "lore_log.jsonl", {"at": now_iso(root), "op": "set-fate", "npc": a.npc, "fate": a.fate, "note": a.note})
        print(f"{a.npc} -> {a.fate}"); return 0
    if a.cmd == "gap-note":
        f, d = load_lore(root)
        sf = P["builder"] / "lore_sealed.json"
        if sf.exists():
            bad = LE.leaks(a.text, read_json(sf)["sealed"])
            if bad:
                raise SystemExit("ERROR: that line contains sealed lore, so it was NOT added: " + "; ".join(bad))
        d["gap"]["lines"].append(a.text.strip())
        atomic_write_json(f, d)
        append_jsonl(P["builder"] / "lore_log.jsonl", {"at": now_iso(root), "op": "gap-note", "text": a.text})
        print("gap note added"); return 0
    if a.cmd == "leakcheck":
        bad = leakcheck(root)
        print("\n".join(f"LEAK {b}" for b in bad) if bad else "leakcheck OK: no sealed lore in any DM- or player-readable file")
        return 1 if bad else 0
    if a.cmd == "show":
        f, d = load_lore(root)
        print(json.dumps(d if not a.section else d.get(a.section), indent=2, ensure_ascii=False)); return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

<!-- FILE: scripts/name_check.py sha256=396da1c1b27282b35629dbe5dd95853c38b4e8dfbc36bba6128ae4ce7546d831 -->
~~~~~~python
#!/usr/bin/env python3
"""Rejects duplicate or confusable uncommon names.
  name_check.py check "Maran Vell" --root R      (checks against party + shared NPC registry + builder canon)
  name_check.py registry FILE                     (checks every name in a registry against the others)
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import campaign_root, paths, read_json  # noqa: E402

COMMON = {"the", "of", "old", "young", "brother", "sister", "mother", "father", "captain", "sir", "lady", "lord",
          "anna", "john", "tom", "will", "mary", "jon", "ben", "sam", "kate", "rose", "jack", "ann", "the elder"}


def _lev(a, b):
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def tokens(name):
    return [t for t in "".join(ch if ch.isalpha() else " " for ch in name.lower()).split() if t not in COMMON and len(t) >= 3]


def check_name(name, others, family=None):
    """others: names, or registry entries (dicts with "name" and optional "family").
    0.2.7 (playtest m1/m8): relatives may share a family surname when BOTH entries declare it ("family": "Ellery");
    every other repeated or confusable uncommon name is still refused."""
    problems = []
    mine = tokens(name)
    fam = (family or "").strip().lower() or None
    for other in others:
        ofam = None
        if isinstance(other, dict):
            fv = other.get("family")
            if fv is not None and not isinstance(fv, str):  # 0.2.8 m5: "family": true crashed install
                problems.append(f"registry entry {other.get('name', '?')}: 'family' must be the shared surname as text, e.g. \"family\": \"Ashby\" (not {json.dumps(fv)})")
                fv = None
            ofam = (fv or "").strip().lower() or None
            other = other.get("name", "")
        if other.strip().lower() == name.strip().lower():
            problems.append(f"'{name}' is already used")
            continue
        for t in mine:
            for u in tokens(other):
                if t == u and fam and ofam == fam and t == fam:
                    continue  # same declared family: the shared surname is allowed
                if t == u:
                    problems.append(f"'{t}' in '{name}' duplicates '{other}'" + ("" if fam or ofam else
                                    " (relatives may share a surname: give both entries the same family)"))
                elif len(t) >= 5 and len(u) >= 5 and _lev(t, u) <= 1:
                    problems.append(f"'{t}' in '{name}' is confusable with '{u}' in '{other}'")
                elif len(t) >= 4 and len(u) >= 4 and t[:3] == u[:3] and t[-2:] == u[-2:] and abs(len(t) - len(u)) <= 1:
                    problems.append(f"'{t}' in '{name}' looks like '{u}' in '{other}'")
    return sorted(set(problems))


def all_names(root):
    p = paths(root)
    names = []
    st = read_json(p["state"], {}) or {}
    names += [c["name"] for c in st.get("party", [])]
    names += [n["name"] for n in (read_json(p["npc_shared"], {"npcs": []}) or {"npcs": []})["npcs"]]
    canon = read_json(p["canon"] / "npc_registry.json", {"npcs": []}) or {"npcs": []}
    names += [n["name"] for n in canon["npcs"]]
    return sorted(set(names))


def all_entries(root):
    p = paths(root)
    st = read_json(p["state"], {}) or {}
    out = [{"name": c["name"]} for c in st.get("party", [])]
    out += list((read_json(p["npc_shared"], {"npcs": []}) or {"npcs": []})["npcs"])
    out += list((read_json(p["canon"] / "npc_registry.json", {"npcs": []}) or {"npcs": []})["npcs"])
    seen, res = set(), []
    for e in out:
        k = e["name"].strip().lower()
        if k not in seen:
            seen.add(k); res.append(e)
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("name"); c.add_argument("--family", default="")
    c.add_argument("--root", dest="root_sub", default=None, help="0.2.8 m4: --root works after the subcommand too")
    r = sub.add_parser("registry"); r.add_argument("file")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        probs = check_name(a.name, all_entries(campaign_root(a.root or a.root_sub)), family=a.family or None)
    else:
        reg = json.loads(Path(a.file).read_text(encoding="utf-8"))
        names = list(reg.get("npcs", [])) + list(reg.get("party", []))
        probs = []
        for i, n in enumerate(names):
            probs += check_name(n["name"], names[:i], family=n.get("family"))
    if probs:
        print("REJECT:\n  " + "\n  ".join(probs)); return 1
    print("names OK"); return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

