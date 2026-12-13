---
name: campaign-scripts-9
description: Packed source of the Campaign Builder scripts, part 9 of 20. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 9 of 20)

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

<!-- FILE: scripts/lookup.py sha256=0a54bc482fc874ff5deeccc921227dddcee8eed32258071caab3d9edb40ad50c -->
~~~~~~python
#!/usr/bin/env python3
"""Returns ONE sealed section for the DM, and records that it was opened. The DM may only open headings
its own card points to (`lookup gm HEADING` lines in dm/dmNN/card.md).

  lookup.py --dm dm02 gm FIGHT_02_A
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import append_jsonl, atomic_write_json, campaign_root, now_iso, paths, read_json  # noqa: E402

POINTER = re.compile(r"lookup gm ([A-Z0-9_]+)")


def allowed(root, dm):
    card = paths(root)["dm"] / dm / "card.md"
    if not card.exists():
        raise SystemExit(f"ERROR: {card} not found")
    return set(POINTER.findall(card.read_text(encoding="utf-8"))), card


def section(text, heading):
    m = re.search(rf"^## {re.escape(heading)}\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1).strip() if m else None


def open_sealed(root, dm, heading):
    ok, card = allowed(root, dm)
    if heading not in ok:
        raise SystemExit(f"ERROR: {heading} is not referenced by {dm}'s card; refusing")
    num = dm[-2:]
    sealed = paths(root)["dm"] / dm / "sealed.md"
    if not sealed.exists():
        raise SystemExit(f"ERROR: no sealed file for {dm}")
    body = section(sealed.read_text(encoding="utf-8"), heading)
    if body is None:
        raise SystemExit(f"ERROR: heading {heading} not found in sealed file")
    append_jsonl(paths(root)["sealed_opened"], {"at": now_iso(root), "dm": dm, "heading": heading})
    notes_p = paths(root)["notes"]
    notes = read_json(notes_p, {}) or {}
    notes.setdefault("sealed_in_play", [])
    if heading not in notes["sealed_in_play"]:
        notes["sealed_in_play"].append(heading)
        atomic_write_json(notes_p, notes)
    return body


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root"); ap.add_argument("--dm", required=True)
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gm"); g.add_argument("heading")
    a = ap.parse_args(argv)
    print(open_sealed(campaign_root(a.root), a.dm, a.heading)); return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

<!-- FILE: scripts/lore_export.py sha256=55503f2cf4b1f06d483b44aad73439d5e712f12d8d6d03ff963ec300eab28206 -->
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
    for f in sorted(paths(root)["cards"].glob("card_[0-9][0-9].md")):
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


SEALED_ID = re.compile(r"\b(?:FIGHT|SCENE|CLUE|SECRET|TWIST|REVEAL|STAGE)_[0-9]{2}(?:_[A-Z0-9]+)*\b")


def player_text(s):
    """0.2.7 (playtest brutal B10): exported 'what the player saw' text never carries DM-side heading ids or the word 'sealed'."""
    s = SEALED_ID.sub("", str(s))
    s = re.sub(r"\b(?:the )?sealed\b ?", "", s, flags=re.I)
    s = re.sub(r"\(\s*\)", "", s)
    s = re.sub(r"\s{2,}", " ", s).strip(" ;,")
    return s


def ratio_label(v):
    try:
        from plan_cards import ratio_bucket
        b = ratio_bucket(v)
    except Exception:
        b = None
    return {"story-heavy": "story-heavy", "balanced": "even split", "fight-heavy": "fight-heavy"}.get(b, v)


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
        if name and "(" in name and ")" not in name:  # 0.2.8 m15: "the Third Lantern waystation (after the raid" -> the place only
            name = name.split("(")[0].strip()
        if name and name.lower() not in seen:
            seen.add(name.lower()); places.append({"name": name, "region": None, "known_from": why})
    for n in places_from(chart):
        add_place(n, "ride-time chart")
    add_place(loc.get("place"), "final location")
    for _, h in handoffs:
        add_place((h.get("location") or {}).get("place"), f"handoff {h.get('card')}")
    for e in npcs:
        for part in re.split(r",", e.get("location") or "")[:1]:
            part = part.strip()
            # 0.2.7 (playtest normal m5): "with the party at Gullet Reach" is where a person is, not a place name
            mm = re.match(r"^(?:with (?:the )?party|travel+ing with (?:the )?party|on the road)(?:\s+(?:at|in|near)\s+(.+))?$", part, re.I)
            if mm:
                part = (mm.group(1) or "").strip()
            add_place(part, "NPC location")
    for p in places:
        p["region"] = loc.get("region")
    for n in notes:
        if n["kind"] == "place":
            add_place(n.get("name"), "author note")
            [p.update({"text": n["text"]}) for p in places if p["name"].lower() == n["name"].lower()]

    timeline, seen_t = [], set()
    for f, h in handoffs:
        c = h["card"]
        ev = [player_text(d["text"]) for d in h.get("player_decisions", [])]
        for t in ev:
            seen_t.add(t)
        timeline.append({"chapter": c, "title": titles.get(c, ""), "day_at_end": (h.get("location") or {}).get("day"), "events": ev})
    cur = (read_json(P["notes"], {}) or {}).get("player_decisions", [])
    extra = [player_text(d["text"]) for d in cur if player_text(d["text"]) not in seen_t]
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
                           "fate": "dead" if dead(c) else "alive"} for c in state["party"]]
                          + [{"id": f["id"], "name": f["name"], "pronouns": (f.get("sheet") or {}).get("pronouns", ""),  # 0.2.8 M3: the fallen
                              "class": (f.get("sheet") or {}).get("class", ""), "level": (f.get("sheet") or {}).get("level"),
                              "fate": (f"fell on Day {f.get('day')}: {player_text(f.get('reason', ''))}" if f.get("dead", True) else f"left the party: {player_text(f.get('reason', ''))}"),  # 0.2.9 (N-R3-6)
                              "fallen": True} for f in state.get("fallen", [])],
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
    opened = set()  # 0.2.7 (playtest normal m5): sealed headings the DM opened in play are things the player learned
    for _, h in handoffs:
        opened |= {str(x).split()[0] for x in h.get("sealed_in_play", []) if str(x).strip()}
    opened |= {str(x).split()[0] for x in (read_json(P["notes"], {}) or {}).get("sealed_in_play", []) if str(x).strip()}
    sealed_sections = []
    for f in sorted(P["sealed"].glob("card_[0-9][0-9].md")):
        for head, body in sections(f.read_text(encoding="utf-8")).items():
            sealed_sections.append({"card": f.stem.split("_")[1], "id": head, "text": body} | ({"opened_in_play": True} if head in opened else {}))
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
            "setting": {k: ratio_label(answers[k]) if k == "story_fight_ratio" else answers[k] for k in STORY_ANSWERS if k in answers},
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
    out += [sealed.get("arc", "")] + [s["text"] for s in sealed.get("sealed_sections", []) if not s.get("opened_in_play")] + list(sealed.get("author_notes", []))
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
        if m.get("fallen"):
            continue  # 0.2.8 M3: checked against state["fallen"], not the living sheet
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
    import json as _json  # 0.2.9 (N-R3-6): no sealed heading id anywhere in the revealed layer (the fallen and legacy text too)
    for id_ in sorted(set(SEALED_ID.findall(_json.dumps(r)))):
        errs.append(f"a sealed heading id ({id_}) is in the revealed layer (party legacy / fallen text?); rewrite it in story words")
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

