---
name: campaign-scripts-6
description: Packed source of the Campaign Builder scripts, part 6 of 14. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 6 of 14)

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

<!-- FILE: scripts/lore_export.py sha256=555791ec006473d50a745fbf6a174835c745c1ae82c026cefbef9b8e6715748c -->
~~~~~~python
#!/usr/bin/env python3
"""World bible: the lore of a finished (or any) campaign, written to NEW files under <campaign>/export/ so a later campaign
in the same universe can reuse it. Nothing that already exists in the campaign folder is ever edited, moved or deleted.

  lore_export.py --root R export [--if-changed]     writes export/world_bible.json (both layers, builder side only) and
                                                      export/world_bible.md (revealed canon only, safe to read to anyone).
                                                      A later export writes world_bible_2.json / _2.md ... (never overwrites).
  lore_export.py --root R validate [--file F]       cross-checks the bible against the campaign's own registries, final state
                                                      and handoffs, and scans for sealed lore inside the revealed layer.
  lore_export.py --root R note --kind K ...         author notes, appended to export/world_bible_notes.jsonl (a new file):
        --kind faction --name N --text "state at the end"     --kind place --name N --text T
        --kind legacy --text "what the world remembers"       --kind timeline --text T [--day D]
        --kind item --name N --text "where it ended up"       --kind fate --npc NPC-ID --fate missing|alive|dead --text T
        --kind reveal --npc NPC-ID --text "what the player learned"   (moves that NPC's secret to the revealed layer)
        --kind sealed --text "author-only lore"
  lore_export.py --root R show                      prints the latest bible's revealed layer as readable text

Two layers. REVEALED canon is what the player saw: handoff decisions, met NPCs, the final state, the ride-time chart, the
interview's setting/tone answers, recaps, and author notes of the kinds above. SEALED lore (NPC secrets, unmet NPCs, the
plan's GM-only arc, sealed card sections, 'sealed' notes) stays in the builder-side file and goes only to the builder.
Backfill for a campaign that predates this feature: run `export` on it, then add `note` entries for factions and legacy.
"""
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_json, atomic_write_text, campaign_root, now_iso, paths, read_json, read_jsonl, sha256_file  # noqa: E402

SCHEMA = 1
NOTE_KINDS = {"faction", "place", "legacy", "timeline", "item", "fate", "reveal", "sealed"}
FATES = {"alive", "dead", "missing"}
STORY_ANSWERS = ["setting_type", "tone", "enemies", "lethality", "hard_lines", "humor", "story_fight_ratio", "setting", "twists"]
SHINGLE = 7


def norm(s):
    return " ".join(re.sub(r"[^a-z0-9' ]+", " ", str(s).lower().replace("’", "'")).split())


def shingles(text, n=SHINGLE):
    w = norm(text).split()
    return {" ".join(w[i:i + n]) for i in range(max(0, len(w) - n + 1))}


def export_dir(root):
    return Path(root) / "export"


def bible_files(root):
    """Existing bibles, oldest first: world_bible.json, world_bible_2.json, ..."""
    d = export_dir(root)
    if not d.is_dir():
        return []
    def key(p):
        m = re.fullmatch(r"world_bible(?:_(\d+))?\.json", p.name)
        return int(m.group(1) or 1) if m else None
    fs = [(key(p), p) for p in d.iterdir() if key(p) is not None]
    return [p for _, p in sorted(fs)]


def latest_bible(root):
    fs = bible_files(root)
    return fs[-1] if fs else None


def sections(text):
    """'## HEADING' -> body, for plan.md and sealed card files."""
    out, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"^##\s+(.*?)\s*$", line)
        if m:
            cur = m.group(1); out[cur] = []
        elif cur is not None:
            out[cur].append(line)
    return {k: "\n".join(v).strip() for k, v in out.items()}


def card_titles(root):
    out = {}
    for f in sorted(paths(root)["cards"].glob("card_*.md")):
        m = re.search(r'^title:\s*"?(.*?)"?\s*$', f.read_text(encoding="utf-8"), re.M)
        out[f.stem.split("_")[1]] = m.group(1) if m else ""
    return out


def places_from(chart_text):
    out = []
    for line in (chart_text or "").splitlines():
        m = re.match(r"^\s*(.+?)\s+<->\s+(.+?)\s{2,}", line)
        if m:
            out += [m.group(1).strip(), m.group(2).strip()]
    return out


def read_notes(root):
    return read_jsonl(export_dir(root) / "world_bible_notes.jsonl")


def build(root):
    root = Path(root)
    P = paths(root)
    state = read_json(P["state"])
    if state is None:
        raise SystemExit("ERROR: no shared/state.json; nothing to export")
    iv = read_json(P["builder"] / "interview.json", {}) or {}
    answers = {k: v["value"] for k, v in (iv.get("answers") or {}).items()}
    shared_reg = {n["id"]: n for n in (read_json(P["npc_shared"], {"npcs": []}) or {"npcs": []})["npcs"]}
    canon = {n["id"]: n for n in (read_json(P["canon"] / "npc_registry.json", {"npcs": []}) or {"npcs": []})["npcs"]}
    handoffs = [(f, read_json(f)) for f in sorted(P["handoffs"].glob("handoff_*.json"))]
    notes = read_notes(root)
    titles = card_titles(root)
    chart = P["map_times"].read_text(encoding="utf-8") if P["map_times"].exists() else ""
    met = {n["id"]: n for n in state.get("npcs_met", [])}
    for _, h in handoffs:
        for n in h.get("npcs_met", []):
            met.setdefault(n["id"], n)
    rec_notes = {n["npc"]: n for n in notes if n["kind"] == "reveal" and n.get("npc")}
    fate_notes = {n["npc"]: n for n in notes if n["kind"] == "fate"}

    npcs, unmet = [], []
    for nid in sorted(set(canon) | set(shared_reg) | set(met)):
        reg = {**canon.get(nid, {}), **shared_reg.get(nid, {}), **met.get(nid, {})}
        reg.pop("secret", None)
        if nid not in met and nid not in shared_reg:
            c = canon.get(nid, {})
            unmet.append({k: c.get(k) for k in ("id", "name", "gender", "pronouns", "role", "location") if c.get(k)} | ({"secret": c["secret"]} if c.get("secret") else {}))
            continue
        alive = reg.get("alive", True)
        fate = "alive" if alive is True else "dead" if alive is False else str(alive)
        if nid in fate_notes and fate_notes[nid]["fate"] == "missing" and fate == "alive":
            fate = "missing"
        e = {"id": nid, "name": reg.get("name"), "gender": reg.get("gender"), "pronouns": reg.get("pronouns"), "role": reg.get("role"),
             "fate": fate, "location": reg.get("location"), "relationship_to_party": reg.get("stance"),
             "last_seen_day": reg.get("last_seen_day")}
        if reg.get("age") is not None:
            e["age"] = reg["age"]
        if nid in fate_notes:
            e["fate_note"] = fate_notes[nid]["text"]
        if nid in rec_notes:
            e["revealed_secret"] = rec_notes[nid]["text"]
        npcs.append(e)

    loc = state["location"]
    places, seen = [], set()
    def add_place(name, why):
        if name and name.lower() not in seen:
            seen.add(name.lower()); places.append({"name": name, "region": None, "known_from": why})
    for n in places_from(chart):
        add_place(n, "ride-time chart")
    add_place(loc.get("place"), "final location")
    for _, h in handoffs:
        add_place((h.get("location") or {}).get("place"), f"handoff {h.get('card')}")
    for e in npcs:
        for part in re.split(r",", e.get("location") or "")[:1]:
            add_place(part.strip(), "NPC location")
    for p in places:
        p["region"] = loc.get("region")
    for n in notes:
        if n["kind"] == "place":
            add_place(n.get("name"), "author note")
            [p.update({"text": n["text"]}) for p in places if p["name"].lower() == n["name"].lower()]

    timeline, seen_t = [], set()
    for f, h in handoffs:
        c = h["card"]
        ev = [d["text"] for d in h.get("player_decisions", [])]
        for t in ev:
            seen_t.add(t)
        timeline.append({"chapter": c, "title": titles.get(c, ""), "day_at_end": (h.get("location") or {}).get("day"), "events": ev})
    cur = (read_json(P["notes"], {}) or {}).get("player_decisions", [])
    extra = [d["text"] for d in cur if d["text"] not in seen_t]
    if extra:
        timeline.append({"chapter": "now", "title": "since the last handoff", "day_at_end": loc.get("day"), "events": extra})
    for n in notes:
        if n["kind"] == "timeline":
            timeline.append({"chapter": "note", "title": "author note", "day_at_end": n.get("day"), "events": [n["text"]]})

    items = []
    for c in state["party"]:
        for i in c.get("single_use_items", []):
            items.append({"name": i["name"], "holder": c["name"], "status": "used up" if i.get("expended") else "unused, carried"})
    for g in state["party_shared"].get("loose_gear", []):
        items.append({"name": g if isinstance(g, str) else g.get("name", str(g)), "holder": "the party (loose gear)", "status": "carried"})
    for m in state["party_shared"].get("mount_history", []):
        items.append({"name": f"{m['name']} the {m['type']}", "holder": "the party", "status": f"gone: {m.get('gone', '')}"})
    for n in notes:
        if n["kind"] == "item":
            items.append({"name": n["name"], "holder": "see note", "status": n["text"]})

    def dead(c):
        return any(str(x).strip().lower() == "dead" for x in c.get("conditions", []))
    remembered = [e for t in timeline for e in t["events"]]
    legacy = {"members": [{"id": c["id"], "name": c["name"], "pronouns": c["pronouns"], "class": c["class"], "level": c.get("level"),
                           "fate": "dead" if dead(c) else "alive"} for c in state["party"]],
              "remembered_for": remembered, "author_notes": [n["text"] for n in notes if n["kind"] == "legacy"]}
    threads = [{"id": t["id"], "text": t["text"], "type": t.get("type")} for t in state.get("open_threads", [])]
    factions = [{"name": n["name"], "state_at_end": n["text"]} for n in notes if n["kind"] == "faction"]
    recaps = []
    for f in sorted(P["recaps"].glob("*.md")):
        recaps.append({"file": f.name, "text": f.read_text(encoding="utf-8").strip()})

    names = []
    def add_name(n, kind):
        if n:
            names.append({"name": n, "kind": kind})
    for e in npcs: add_name(e["name"], "npc")
    for c in state["party"]: add_name(c["name"], "party")
    for p in places: add_name(p["name"], "place")
    for f in factions: add_name(f["name"], "faction")

    # sealed layer
    plan = P["builder"] / "plan.md"
    plan_secs = sections(plan.read_text(encoding="utf-8")) if plan.exists() else {}
    arc = next((v for k, v in plan_secs.items() if k.lower().startswith("arc")), "")
    peek = next((v for k, v in plan_secs.items() if k.lower().startswith("peek")), "")
    sealed_sections = []
    for f in sorted(P["sealed"].glob("card_*.md")):
        for head, body in sections(f.read_text(encoding="utf-8")).items():
            sealed_sections.append({"card": f.stem.split("_")[1], "id": head, "text": body})
    secrets = []
    for nid, c in sorted(canon.items()):
        if c.get("secret") and nid not in rec_notes:
            secrets.append({"id": nid, "name": c.get("name"), "secret": c["secret"]})
    sealed = {"npc_secrets": secrets, "unmet_npcs": unmet, "arc": arc, "sealed_sections": sealed_sections,
              "author_notes": [n["text"] for n in notes if n["kind"] == "sealed"],
              "rule": "builder (author) side only: never into a DM kit, a DM folder or any player-facing text unless the new campaign's cards reveal it in play"}

    bible = {
        "schema": SCHEMA, "campaign_id": state["campaign_id"], "exported_at": now_iso(root), "layers": ["revealed", "sealed"],
        "source": {"state_sha256": sha256_file(P["state"]), "handoffs": {f.name: sha256_file(f) for f, _ in handoffs},
                   "notes_sha256": hashlib.sha256(json.dumps(notes, sort_keys=True).encode()).hexdigest()},
        "revealed": {
            "setting": {k: answers[k] for k in STORY_ANSWERS if k in answers},
            "premise_player_safe": peek,
            "end": {"region": loc.get("region"), "place": loc.get("place"), "day": loc.get("day")},
            "places": places, "ride_time_chart": chart, "factions": factions, "npcs": npcs, "timeline": timeline,
            "items": items, "party_legacy": legacy, "open_threads": threads, "names": names, "recaps": recaps,
        },
        "sealed": sealed,
    }
    return bible


def write_bible(root, bible, md=True):
    d = export_dir(root); d.mkdir(parents=True, exist_ok=True)
    n = 1
    while (d / ("world_bible.json" if n == 1 else f"world_bible_{n}.json")).exists():
        n += 1
    stem = "world_bible" if n == 1 else f"world_bible_{n}"
    atomic_write_json(d / f"{stem}.json", bible)
    if md:
        atomic_write_text(d / f"{stem}.md", render_md(bible))
    return d / f"{stem}.json"


def render_md(b):
    r = b["revealed"]
    L = [f"# World bible: {b['campaign_id']} (revealed canon only)", "",
         f"_Exported {b['exported_at']}. This file holds only what the player saw. Sealed lore is in the builder-side JSON and is never copied here._", ""]
    s = r["setting"]
    if s:
        L += ["## Setting and tone"] + [f"- {k.replace('_', ' ')}: {v}" for k, v in s.items()] + [""]
    if r.get("premise_player_safe"):
        L += ["## Premise (player-safe)", r["premise_player_safe"], ""]
    L += [f"## Where it ended\nDay {r['end']['day']}, {r['end']['place']} ({r['end']['region']})", ""]
    L += ["## Places"] + [f"- {p['name']}" + (f": {p['text']}" if p.get("text") else "") for p in r["places"]] + [""]
    if r["ride_time_chart"]:
        L += ["## Ride-time chart", r["ride_time_chart"].strip(), ""]
    L += ["## Factions (state at the end)"] + ([f"- {f['name']}: {f['state_at_end']}" for f in r["factions"]] or ["- none recorded"]) + [""]
    L += ["## People"]
    for n in r["npcs"]:
        L.append(f"- {n['name']} ({n['pronouns']}), {n['role']}. Fate: {n['fate']}. Relationship to the party: {n['relationship_to_party']}."
                 + (f" {n['revealed_secret']}" if n.get("revealed_secret") else "") + (f" {n['fate_note']}" if n.get("fate_note") else ""))
    L += ["", "## What happened (canon timeline)"]
    for t in r["timeline"]:
        L.append(f"- Chapter {t['chapter']}: {t['title']}" + (f" (day {t['day_at_end']})" if t.get("day_at_end") else ""))
        L += [f"  - {e}" for e in t["events"]]
    L += ["", "## Notable items and where they ended up"] + [f"- {i['name']}: {i['status']} ({i['holder']})" for i in r["items"]]
    pl = r["party_legacy"]
    L += ["", "## The party's legacy"] + [f"- {m['name']} ({m['pronouns']}), {m['class']}, {m['fate']}" for m in pl["members"]]
    L += [f"- {x}" for x in pl["author_notes"]]
    L += ["", "## Open threads"] + ([f"- {t['id']}: {t['text']}" for t in r["open_threads"]] or ["- none"])
    return "\n".join(L) + "\n"


def revealed_strings(bible):
    """Every string of the revealed layer except reveal-note text (explicitly declared player-safe)."""
    out = []
    def walk(x, key=None):
        if isinstance(x, dict):
            for k, v in x.items():
                if k != "revealed_secret":
                    walk(v, k)
        elif isinstance(x, list):
            for v in x:
                walk(v, key)
        elif isinstance(x, str):
            out.append(x)
    walk(bible["revealed"])
    return out


def sealed_phrases(sealed):
    """Texts that must not appear in revealed/player/DM text: secrets, GM-only arc, sealed sections, author notes."""
    out = [s["secret"] for s in sealed.get("npc_secrets", [])]
    out += [u["secret"] for u in sealed.get("unmet_npcs", []) if u.get("secret")]
    out += [q["text"] for q in sealed.get("quarantined", [])]
    out += [sealed.get("arc", "")] + [s["text"] for s in sealed.get("sealed_sections", [])] + list(sealed.get("author_notes", []))
    return [t for t in out if t and len(norm(t).split()) >= 3]


def shash(sh):
    return hashlib.sha1(sh.encode()).hexdigest()[:12]


_PH_CACHE = {}
_SEAL_CACHE = {}


def phrase_hashes(p):
    h = _PH_CACHE.get(p)
    if h is None:
        h = _PH_CACHE[p] = frozenset(shash(x) for x in shingles(p))
    return h


def find_leaks(text, phrases, exempt=None):
    """Sealed phrases (whole, or sharing a 7-word run) found in text. `exempt` = hashed 7-word runs that are legitimately public
    (a foreign campaign's sealed notes restate its public canon). Returns the offending phrase starts."""
    exempt = exempt if isinstance(exempt, (set, frozenset)) else set(exempt or ())
    nt = norm(text)
    th = {shash(x) for x in shingles(text)}
    out = []
    for p in phrases:
        ph = phrase_hashes(p)
        if (not ph and norm(p) in nt) or ((ph - exempt) & th):
            out.append(p.strip().splitlines()[0][:80])
    return out


def leaks(text, sealed):
    """Leak check against a whole sealed layer (phrases + its exempt hashes)."""
    key = id(sealed)
    cache = _SEAL_CACHE.get(key)
    if cache is None or cache[0] is not sealed:
        cache = _SEAL_CACHE[key] = (sealed, sealed_phrases(sealed), frozenset(sealed.get("exempt_shingles") or ()))
    return find_leaks(text, cache[1], cache[2])


def revealed_leaks(b):
    """Leak scan, one string at a time (joining strings would invent 7-word runs across item boundaries)."""
    found = []
    for t in revealed_strings(b):
        if len(t) > 20:
            found += leaks(t, b["sealed"])
    return list(dict.fromkeys(found))


def validate(root, file=None):
    root = Path(root)
    P = paths(root)
    f = Path(file) if file else latest_bible(root)
    if not f or not f.exists():
        return ["no world bible found (run `lore_export.py export`)"], []
    b = read_json(f)
    errs, warns = [], []
    for k in ("schema", "campaign_id", "revealed", "sealed", "source"):
        if k not in b:
            errs.append(f"missing key {k}")
    if errs:
        return errs, warns
    r = b["revealed"]
    canon = {n["id"]: n for n in (read_json(P["canon"] / "npc_registry.json", {"npcs": []}) or {"npcs": []})["npcs"]}
    shared = {n["id"]: n for n in (read_json(P["npc_shared"], {"npcs": []}) or {"npcs": []})["npcs"]}
    state = read_json(P["state"])
    met = {n["id"]: n for n in state.get("npcs_met", [])}
    pron_of = {"male": {"he/him"}, "female": {"she/her"}}
    for e in r["npcs"]:
        nid = e["id"]
        truth = {**canon.get(nid, {}), **shared.get(nid, {}), **met.get(nid, {})}
        for fld in ("name", "pronouns", "gender", "role"):
            if truth.get(fld) is not None and e.get(fld) != truth.get(fld):
                errs.append(f"{nid} {e.get('name')}: {fld} is {e.get(fld)!r} in the bible but {truth.get(fld)!r} in the campaign registry")
        if e.get("gender") in pron_of and e.get("pronouns") not in pron_of[e["gender"]]:
            errs.append(f"{nid} {e.get('name')}: pronouns {e.get('pronouns')!r} do not match gender {e.get('gender')!r}")
        if e["fate"] not in FATES:
            errs.append(f"{nid}: fate {e['fate']!r} is not one of {sorted(FATES)}")
        alive = truth.get("alive", True)
        if alive is False and e["fate"] != "dead":
            errs.append(f"{nid} {e.get('name')}: registry says dead, bible says {e['fate']}")
        if alive is True and e["fate"] == "dead":
            errs.append(f"{nid} {e.get('name')}: registry says alive, bible says dead")
    ids = [e["id"] for e in r["npcs"]]
    if len(ids) != len(set(ids)):
        errs.append("duplicate NPC ids in the bible")
    for n in met.values():
        if n["id"] not in ids:
            errs.append(f"met NPC {n['id']} {n['name']} is missing from the bible")
    for h in sorted(P["handoffs"].glob("handoff_*.json")):
        for n in read_json(h).get("npcs_met", []):
            e = next((x for x in r["npcs"] if x["id"] == n["id"]), None)
            if e and (e["name"] != n["name"] or e["pronouns"] != n["pronouns"]):
                errs.append(f"{h.name}: {n['id']} is {n['name']} ({n['pronouns']}) but the bible has {e['name']} ({e['pronouns']})")
    for m in r["party_legacy"]["members"]:
        c = next((x for x in state["party"] if x["id"] == m["id"]), None)
        if not c or c["name"] != m["name"] or c["pronouns"] != m["pronouns"]:
            errs.append(f"party member {m['name']}: does not match the final state sheet")
    seen = {}
    for n in r["names"]:
        k = n["name"].lower()
        if k in seen and seen[k] != n["kind"]:
            errs.append(f"name {n['name']!r} is used for both a {seen[k]} and a {n['kind']}")
        seen[k] = n["kind"]
    def keys(x):
        if isinstance(x, dict):
            for k, v in x.items():
                yield k
                yield from keys(v)
        elif isinstance(x, list):
            for v in x:
                yield from keys(v)
    if "secret" in set(keys(r)):
        errs.append("a 'secret' field in the revealed layer: a canon entry was copied without removing it")
    leaks_ = revealed_leaks(b)
    for l in leaks_:
        errs.append(f"sealed lore appears in the revealed layer: '{l}'. Either the player learned it (add a `note --kind reveal`) or remove it")
    if not r["factions"]:
        warns.append("no factions recorded: add them with `lore_export.py note --kind faction` before a same-universe campaign")
    if not r["party_legacy"]["author_notes"]:
        warns.append("no legacy note: add what the world remembers with `note --kind legacy`")
    cur = {"state_sha256": sha256_file(P["state"])}
    if b["source"]["state_sha256"] != cur["state_sha256"]:
        warns.append("the campaign state changed after this export; export again (a new numbered file is written)")
    return errs, warns


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export"); e.add_argument("--if-changed", action="store_true")
    v = sub.add_parser("validate"); v.add_argument("--file")
    n = sub.add_parser("note"); n.add_argument("--kind", required=True, choices=sorted(NOTE_KINDS)); n.add_argument("--name"); n.add_argument("--text")
    n.add_argument("--npc"); n.add_argument("--fate", choices=sorted(FATES)); n.add_argument("--day", type=int)
    sub.add_parser("show")
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    if a.cmd == "note":
        if a.kind in ("faction", "place", "item") and not (a.name and a.text):
            raise SystemExit(f"ERROR: --kind {a.kind} needs --name and --text")
        if a.kind in ("legacy", "timeline", "sealed") and not a.text:
            raise SystemExit(f"ERROR: --kind {a.kind} needs --text")
        if a.kind in ("fate", "reveal"):
            if not a.npc or not a.text or (a.kind == "fate" and not a.fate):
                raise SystemExit(f"ERROR: --kind {a.kind} needs --npc, --text" + (" and --fate" if a.kind == "fate" else ""))
        entry = {"at": now_iso(root), "kind": a.kind}
        entry.update({k: v for k, v in {"name": a.name, "text": a.text, "npc": a.npc, "fate": a.fate, "day": a.day}.items() if v is not None})
        from cb_common import append_jsonl
        append_jsonl(export_dir(root) / "world_bible_notes.jsonl", entry)
        print(f"noted ({a.kind}); run `export` again to include it"); return 0
    if a.cmd == "export":
        old = latest_bible(root)
        b = build(root)
        if a.if_changed and old:
            ob = read_json(old)
            if ob.get("source") == b["source"]:
                print(f"unchanged since {old}; nothing written"); return 0
        f = write_bible(root, b)
        errs, warns = validate(root, f)
        print(f"wrote {f} and {f.with_suffix('.md')}")
        for w in warns: print(f"WARN: {w}")
        for x in errs: print(f"PROBLEM: {x}")
        return 1 if errs else 0
    if a.cmd == "validate":
        errs, warns = validate(root, a.file)
        for w in warns: print(f"WARN: {w}")
        for x in errs: print(f"PROBLEM: {x}")
        print("world bible OK" if not errs else f"{len(errs)} problem(s)")
        return 1 if errs else 0
    if a.cmd == "show":
        f = latest_bible(root)
        if not f:
            raise SystemExit("ERROR: no world bible; run export")
        print(f.with_suffix(".md").read_text(encoding="utf-8")); return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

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

<!-- FILE: scripts/name_check.py sha256=a6cd60605441d4086b0c8c8c8b1428d39e60fa6205cb794b6ddde615158c88b5 -->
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


def check_name(name, others):
    problems = []
    mine = tokens(name)
    for other in others:
        if other.strip().lower() == name.strip().lower():
            problems.append(f"'{name}' is already used")
            continue
        for t in mine:
            for u in tokens(other):
                if t == u:
                    problems.append(f"'{t}' in '{name}' duplicates '{other}'")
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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("name")
    r = sub.add_parser("registry"); r.add_argument("file")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        probs = check_name(a.name, all_names(campaign_root(a.root)))
    else:
        reg = json.loads(Path(a.file).read_text(encoding="utf-8"))
        names = [n["name"] for n in reg.get("npcs", [])] + [n["name"] for n in reg.get("party", [])]
        probs = []
        for i, n in enumerate(names):
            probs += check_name(n, names[:i])
    if probs:
        print("REJECT:\n  " + "\n  ".join(probs)); return 1
    print("names OK"); return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

