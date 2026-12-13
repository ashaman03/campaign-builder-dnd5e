#!/usr/bin/env python3
"""Adapter: read a campaign this builder did NOT make (shaped like ~/campaigns/starter: canon.md with per-row Tag lines,
npcs_index.json, state.json, map.md, lore.md, recap.md, sealed/ folder) READ-ONLY and produce the same world bible the builder's own
campaigns export (revealed canon vs sealed lore), plus an import report of what could and could not be mapped.

  foreign_import.py report --source SRC --out DIR     writes DIR/import_report.md (COUNTS ONLY, no sealed text) and
                                                       DIR/world_bible.json (both layers: builder side only). Nothing is written under SRC.
  foreign_import.py bible  --source SRC --out DIR     same files; use this when the bible will feed lore_import.py
  foreign_import.py validate --bible FILE              internal checks (pronouns/gender, fates, no secret key, no sealed text in the revealed layer)

Mapping (nothing is guessed; what does not fit is counted under 'unmapped' in the report):
  canon.md rows '### NPC-nnn Name' / PLC- / FAC- / FCT- with a '- Tag:' line: Tag starting PLAYER-SAFE -> revealed; any other tag
    (GM-ONLY, GM-ONLY until met / found / named) -> sealed. 'Timeline (short)' lines '- Day N (PLAYER-SAFE|GM-ONLY): text' likewise.
  npcs_index.json: pronoun, alive, place and what the party knows, matched to NPC rows by canon_id (or name). Index entries with no
    PLAYER-SAFE canon row are NOT revealed; they go to the sealed layer as unmet.
  state.json: party names/levels/classes, items (notable ones), location and day, open threads. Read-only.
  sealed/*.md, plan-like arc files: sealed layer (count and file count only in the report).
  map.md mile matrix and lore.md headings: revealed (places and setting). recap.md: revealed.
Files named *.bak*, archive/, tests/, drafts/, player_requests/, rolllog.jsonl, state_archive.json, *.py are never read.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_json, atomic_write_text, now_iso  # noqa: E402
import lore_export as LE  # noqa: E402

ROW = re.compile(r"^### ((?:NPC|PLC|FAC|FCT)-\d+)\s*(.*?)\s*$")
TAG = re.compile(r"^- Tag:\s*(.*)$")
FIELD = re.compile(r"^- (Notes|Role|Truth[^:]*|[A-Z][A-Za-z ]{1,24}):\s*(.*)$")
TL = re.compile(r"^- Day (\d+) \(([^)]*)\):\s*(.*)$")
PRON = [(re.compile(r"\bhe/him\b", re.I), "he/him", "male"), (re.compile(r"\bshe/her\b", re.I), "she/her", "female"),
        (re.compile(r"\bthey/them\b", re.I), "they/them", "nonbinary")]


def read(p):
    return Path(p).read_text(encoding="utf-8", errors="replace") if Path(p).is_file() else ""


def parse_canon(text):
    """-> rows [{id, kind, name, safe, tag, fields, text}], timeline [{day, safe, text}]"""
    rows, tl, cur, sec = [], [], None, ""
    for line in text.splitlines():
        m2 = re.match(r"^## (.*)$", line)
        if m2:
            sec = m2.group(1).strip(); cur = None
            continue
        m = ROW.match(line)
        if m and not sec.startswith("Timeline"):
            rid, rest = m.group(1), m.group(2)
            name = re.sub(r"\s*\((?:GM-ONLY|PLAYER-SAFE)[^)]*\)\s*$", "", rest).strip()
            cur = {"id": rid, "kind": rid.split("-")[0], "name": name, "header_note": rest[len(name):].strip(), "safe": None, "tag": "", "fields": {}, "section": sec}
            rows.append(cur)
            continue
        if cur is not None:
            t = TAG.match(line)
            if t:
                cur["tag"] = t.group(1).strip(); cur["safe"] = cur["tag"].upper().startswith("PLAYER-SAFE") and "GM-ONLY" not in cur["header_note"].upper()
                continue
            f = FIELD.match(line)
            if f:
                cur["fields"][f.group(1)] = f.group(2).strip()
        if sec.startswith("Timeline"):
            tm = TL.match(line)
            if tm:
                tl.append({"day": int(tm.group(1)), "safe": tm.group(2).upper().startswith("PLAYER-SAFE"), "text": tm.group(3).strip()})
    return rows, tl


def pronoun_of(txt):
    for rx, p, g in PRON:
        if rx.search(txt or ""):
            return p, g
    return None, None


def clean_name(n):
    return re.sub(r"\s*\(.*?\)\s*", " ", n).strip()


def build(src):
    src = Path(src)
    canon_text = read(src / "canon.md")
    rows, tl = parse_canon(canon_text)
    idx = {}
    try:
        idx = json.loads(read(src / "npcs_index.json") or "{}")
    except json.JSONDecodeError:
        idx = {}
    by_cid = {v.get("canon_id"): v for v in idx.values() if isinstance(v, dict) and v.get("canon_id")}
    by_name = {k.lower(): v for k, v in idx.items()}
    state = {}
    try:
        state = json.loads(read(src / "state.json") or "{}")
    except json.JSONDecodeError:
        pass
    party_names = {str(c.get("name")).lower() for c in (state.get("party") or []) if isinstance(c, dict)}
    un = {"npc_no_pronoun": [], "npc_untagged": [], "rows_untagged": [], "files_not_read": []}
    npcs, unmet, places, factions, facts, sealed_rows = [], [], [], [], [], []
    for r in rows:
        if r["safe"] is None:
            un["rows_untagged"].append(r["id"]); continue
        text = " ".join(v for v in r["fields"].values())
        if r["kind"] == "NPC" and clean_name(r["name"]).lower() in party_names:
            continue  # the party's own rows (NPC-001..004 style) are the party, not NPCs
        if r["kind"] == "NPC":
            ix = by_cid.get(r["id"]) or by_name.get(clean_name(r["name"]).lower()) or {}
            pr, g = pronoun_of(text)
            if not pr and ix.get("pronoun"):
                pr = {"he": "he/him", "she": "she/her", "they": "they/them"}.get(ix["pronoun"])
                g = {"he/him": "male", "she/her": "female", "they/them": "nonbinary"}.get(pr)
            if not r["safe"]:
                sealed_rows.append({"id": r["id"], "kind": "NPC", "name": r["name"], "tag": r["tag"].split("(")[0].strip(), "text": text})
                unmet.append({"id": r["id"], "name": r["name"], "pronouns": pr, "gender": g, "role": r["fields"].get("Role")})
                continue
            if not pr:
                un["npc_no_pronoun"].append(r["id"])
            alive = ix.get("alive")
            fate = "alive" if alive is True else "dead" if alive is False else "unknown"
            npcs.append({"id": r["id"], "name": clean_name(r["name"]), "gender": g, "pronouns": pr, "role": r["fields"].get("Role") or ix.get("title") or "",
                         "fate": fate, "location": ix.get("place"), "relationship_to_party": ix.get("known") or r["fields"].get("Notes", ""),
                         "last_seen_day": None})
        elif r["kind"] == "PLC":
            (places if r["safe"] else sealed_rows).append({"name": clean_name(r["name"]), "region": None, "known_from": "canon.md", "text": r["fields"].get("Notes", "")}
                                                          if r["safe"] else {"id": r["id"], "kind": "PLC", "name": r["name"], "tag": r["tag"], "text": text})
        elif r["kind"] == "FAC":
            (factions if r["safe"] else sealed_rows).append({"name": clean_name(r["name"]), "state_at_end": r["fields"].get("Notes", "")}
                                                            if r["safe"] else {"id": r["id"], "kind": "FAC", "name": r["name"], "tag": r["tag"], "text": text})
        else:
            if r["safe"]:
                facts.append({"id": r["id"], "title": r["name"], "text": r["fields"].get("Notes", "")})
            else:
                sealed_rows.append({"id": r["id"], "kind": "FCT", "name": r["name"], "tag": r["tag"], "text": text})
    # index entries with no PLAYER-SAFE canon row are not revealed
    safe_cids = {n["id"] for n in npcs}
    for k, v in idx.items():
        if isinstance(v, dict) and v.get("canon_id") not in safe_cids and clean_name(k).lower() not in {n["name"].lower() for n in npcs}:
            un["npc_untagged"].append(v.get("canon_id") or k)
            unmet.append({"id": v.get("canon_id") or k, "name": k, "pronouns": None, "gender": None, "role": v.get("title"),
                          "index_known": v.get("known")})
    ride = ""
    mm = read(src / "map.md")
    m = re.search(r"^## Mile matrix.*?$(.*?)(?=^## |\Z)", mm, re.M | re.S)
    if m:
        ride = m.group(0).strip()
    lore = read(src / "lore.md")
    lore_heads = re.findall(r"^## (.+)$", lore, re.M)
    safe_tl = [t for t in tl if t["safe"]]
    timeline = [{"chapter": "canon", "title": "canon timeline (short)", "day_at_end": max([t["day"] for t in safe_tl], default=None),
                 "events": [f"Day {t['day']}: {t['text']}" for t in safe_tl]}] if safe_tl else []
    sealed_tl = [f"Day {t['day']}: {t['text']}" for t in tl if not t["safe"]]
    party = state.get("party") or []
    members = []
    for c in party:
        if not isinstance(c, dict) or not c.get("name"):
            continue
        members.append({"id": str(c["name"]).lower(), "name": c["name"], "pronouns": None, "class": c.get("current_class") or c.get("class") or "",
                        "level": c.get("level"), "fate": "alive"})
    rules_txt = read(src / "RULES.md")
    lock = re.search(r"((?:[A-Z][a-z]+(?:, | and )?)+) are (?:ALL|all) \*\*(he/him|she/her|they/them)\*\*", rules_txt)
    locked = []
    if lock:
        locked = [n for n in re.findall(r"[A-Z][a-z]+", lock.group(1))]
        for mbr in members:
            if mbr["name"] in locked:
                mbr["pronouns"] = lock.group(2)
    items = []
    for it in (state.get("items") or []):
        if isinstance(it, dict) and it.get("rarity") in ("legendary", "very rare", "artifact") and it.get("name"):
            items.append({"name": it["name"], "holder": it.get("owner") or "unknown", "status": f"{it.get('rarity')}, carried"})
    threads = [{"id": str(t.get("id", i)), "text": t.get("text") or str(t), "type": t.get("type")} for i, t in enumerate(state.get("open_threads") or []) if isinstance(t, (dict, str)) and (isinstance(t, str) or t.get("text"))]
    loc = {"region": None, "place": state.get("location"), "day": state.get("today")}
    sealed_files = []
    sd = src / "sealed"
    if sd.is_dir():
        for f in sorted(sd.glob("*.md")):
            if ".bak" in f.name:
                continue
            sealed_files.append({"card": "foreign", "id": f.stem, "text": f.read_text(encoding="utf-8", errors="replace")})
    recap = read(src / "recap.md").strip()
    names = [{"name": n["name"], "kind": "npc"} for n in npcs] + [{"name": p["name"], "kind": "place"} for p in places] + \
            [{"name": f["name"], "kind": "faction"} for f in factions] + [{"name": m["name"], "kind": "party"} for m in members]
    safe_text = " ".join(" ".join(r["fields"].values()) + " " + r["name"] for r in rows if r["safe"]) + " " + " ".join(t["text"] for t in tl if t["safe"])
    exempt = sorted({LE.shash(x) for x in LE.shingles(safe_text)})
    sealed = {"exempt_shingles": exempt, "npc_secrets": [], "unmet_npcs": unmet, "arc": "", "sealed_sections": sealed_files + [{"card": "canon", "id": r["id"], "text": r["text"]} for r in sealed_rows if r["text"]] +
              ([{"card": "canon", "id": "timeline-gm", "text": "\n".join(sealed_tl)}] if sealed_tl else []),
              "author_notes": [], "rule": "builder (author) side only: never into a DM kit, a DM folder or any player-facing text unless the new campaign's cards reveal it in play"}
    # safe by default: anything in the revealed layer that shares a 7-word run with sealed-only text is held back for author review
    quarantined = []
    ride_found = bool(ride)
    def held(where, ident, text):
        if text and LE.leaks(text, sealed):
            quarantined.append({"where": where, "id": ident, "text": text}); return True
        return False
    for n in npcs:
        if held("npc.relationship", n["id"], n.get("relationship_to_party")):
            n["relationship_to_party"] = "(held back for author review)"
        for fld in ("role", "location"):
            if held(f"npc.{fld}", n["id"], n.get(fld)):
                n[fld] = ""
    facts[:] = [f for f in facts if not held("canon_fact", f["id"], f["text"])]
    for t in timeline:
        t["events"] = [e for e in t["events"] if not held("timeline", t["chapter"], e)]
    if held("ride_time_chart", "map.md", ride):
        ride = ""
    sealed["quarantined"] = quarantined
    bible = {"schema": LE.SCHEMA, "campaign_id": src.name, "foreign": True, "exported_at": now_iso(), "layers": ["revealed", "sealed"],
             "source": {"folder": str(src), "canon_md_sha256": LE.hashlib.sha256(canon_text.encode()).hexdigest(), "read_only": True},
             "revealed": {"setting": {"lore_sections": lore_heads}, "premise_player_safe": "", "end": loc, "places": places, "ride_time_chart": ride,
                          "factions": factions, "npcs": npcs, "timeline": timeline, "items": items,
                          "party_legacy": {"members": members, "remembered_for": [], "author_notes": [], "locked_pronouns": locked},
                          "open_threads": threads, "names": names, "recaps": [{"file": "recap.md", "text": recap}] if recap else [],
                          "canon_facts": facts},
             "sealed": sealed}
    stats = {"npcs_revealed": len(npcs), "npcs_sealed_or_unmet": len(unmet), "places_revealed": len(places), "factions_revealed": len(factions),
             "facts_revealed": len(facts), "timeline_events_revealed": len(safe_tl), "timeline_events_sealed": len(sealed_tl),
             "canon_rows_sealed_other": sum(1 for r in sealed_rows if r["kind"] != "NPC"), "sealed_files": len(sealed_files),
             "party_members": len(members), "party_pronouns_from_rules": sum(1 for m_ in members if m_["pronouns"]), "items_revealed": len(items),
             "open_threads": len(threads), "ride_time_chart_found": ride_found, "recap_found": bool(recap), "lore_sections": len(lore_heads),
             "quarantined_for_review": len(quarantined),
             "unmapped": {k: len(v) for k, v in un.items() if k != "files_not_read"}}
    return bible, stats, un


def validate_bible(b):
    """Internal checks that need no campaign folder: pronouns/gender, fates, keys, and sealed text inside the revealed layer."""
    errs, warns = [], []
    r = b["revealed"]
    for e in r["npcs"]:
        if e.get("gender") in ("male", "female") and e.get("pronouns") not in ({"male": {"he/him"}, "female": {"she/her"}}[e["gender"]]):
            errs.append(f"{e['id']} {e['name']}: pronouns {e.get('pronouns')} vs gender {e.get('gender')}")
        if e["fate"] not in LE.FATES | {"unknown"}:
            errs.append(f"{e['id']}: bad fate {e['fate']}")
    ids = [e["id"] for e in r["npcs"]]
    if len(ids) != len(set(ids)):
        errs.append("duplicate NPC ids")
    seen = {}
    for n in r["names"]:
        k = n["name"].lower()
        if k in seen and seen[k] != n["kind"]:
            errs.append(f"name {n['name']!r} used as both {seen[k]} and {n['kind']}")
        seen[k] = n["kind"]
    def keys(x):
        if isinstance(x, dict):
            for k, v in x.items():
                yield k; yield from keys(v)
        elif isinstance(x, list):
            for v in x:
                yield from keys(v)
    if "secret" in set(keys(r)):
        errs.append("a 'secret' field in the revealed layer")
    for l in LE.revealed_leaks(b):
        errs.append(f"sealed text inside the revealed layer: '{l[:40]}...'")
    if not r["npcs"]:
        warns.append("no revealed NPCs mapped")
    nop = [e["id"] for e in r["npcs"] if not e.get("pronouns")]
    if nop:
        warns.append(f"{len(nop)} revealed NPC(s) with no pronoun in the files: they are written by name only until the author sets one")
    return errs, warns


def report_md(src, stats, errs, warns, un):
    u = stats["unmapped"]
    L = ["# Foreign campaign import report (counts only; no sealed content)", "", f"Source: {src} (read-only; nothing was written there)", "",
         "## Mapped to revealed canon",
         f"- NPCs: {stats['npcs_revealed']}", f"- Places: {stats['places_revealed']}", f"- Factions: {stats['factions_revealed']}",
         f"- Canon facts: {stats['facts_revealed']}", f"- Timeline events: {stats['timeline_events_revealed']}",
         f"- Party members: {stats['party_members']} (pronouns found in the rules for {stats['party_pronouns_from_rules']})",
         f"- Notable items: {stats['items_revealed']}", f"- Open threads: {stats['open_threads']}", f"- Lore sections (headings): {stats['lore_sections']}",
         f"- Ride-time/mile chart found: {stats['ride_time_chart_found']}; recap found: {stats['recap_found']}", "",
         "## Kept on the sealed (builder) side",
         f"- NPCs not yet met or GM-only: {stats['npcs_sealed_or_unmet']}", f"- Other GM-only canon rows: {stats['canon_rows_sealed_other']}",
         f"- Timeline events tagged GM-ONLY: {stats['timeline_events_sealed']}", f"- Files in sealed/: {stats['sealed_files']}", "",
         "## Unmapped (needs a human decision; not guessed)",
         f"- Revealed NPCs with no pronoun in the files: {u['npc_no_pronoun']}",
         f"- Revealed items held back because they overlap sealed-only text (author review): {stats['quarantined_for_review']}",
         f"- Canon rows with no Tag line: {u['rows_untagged']}", f"- NPC index entries with no PLAYER-SAFE canon row (treated as sealed): {u['npc_untagged']}",
         "- Factions have no end-of-campaign state unless the FAC row has Notes; party sheets are not converted (they use another sheet format), only names/levels/classes.",
         "", "## Validation of the produced bible", f"- problems: {len(errs)}"] + [f"  - {e[:120]}" for e in errs] + [f"- warnings: {len(warns)}"] + [f"  - {w}" for w in warns]
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("report", "bible"):
        s = sub.add_parser(n); s.add_argument("--source", required=True); s.add_argument("--out", required=True)
    v = sub.add_parser("validate"); v.add_argument("--bible", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "validate":
        b = json.loads(Path(a.bible).read_text(encoding="utf-8"))
        errs, warns = validate_bible(b)
        for w in warns: print(f"WARN: {w}")
        for e in errs: print(f"PROBLEM: {e}")
        return 1 if errs else 0
    src, out = Path(a.source).resolve(), Path(a.out).resolve()
    if not src.is_dir():
        raise SystemExit(f"ERROR: {src} is not a folder")
    if out == src or src in out.parents or out in src.parents:
        raise SystemExit("ERROR: --out must be outside the source folder (the source is read-only) and not contain it")
    bible, stats, un = build(src)
    errs, warns = validate_bible(bible)
    out.mkdir(parents=True, exist_ok=True)
    atomic_write_json(out / "world_bible.json", bible)
    atomic_write_text(out / "import_report.md", report_md(src, stats, errs, warns, stats["unmapped"]))
    atomic_write_json(out / "import_stats.json", stats)
    print(json.dumps(stats, indent=2))
    print(f"validation: {len(errs)} problem(s), {len(warns)} warning(s)")
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main())
