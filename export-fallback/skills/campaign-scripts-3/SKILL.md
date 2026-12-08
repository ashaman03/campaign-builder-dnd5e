---
name: campaign-scripts-3
description: Packed source of the Campaign Builder scripts, part 3 of 14. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 3 of 14)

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

<!-- FILE: scripts/difficulty.py sha256=671cdb6f2d04db41ac863ddf2ed881f1071eaa764a7869ac0ab2c17852c96f86 -->
~~~~~~python
#!/usr/bin/env python3
"""Fight difficulty (0.2.6, player request): the campaign's difficulty tier, settings.json "difficulty_tier".

Interview question `difficulty_tier` (Standard and Custom): easy / normal / hard / brutal (default hard). Free-text synonyms map
("deadly", "punishing", "lethal" -> brutal; "challenging", "tough" -> hard; "medium", "standard" -> normal; "casual", "gentle" -> easy).
Each tier maps to DMG 2014 encounter bands (party size x per-character XP thresholds, group multiplier):

  tier     regular fights        set pieces (sealed fight line "set_piece": true or "boss": true)
  easy     Easy (Medium ok)      Medium or Hard
  normal   Medium or Hard        Hard or Deadly
  hard     Hard (Medium ok)      Deadly
  brutal   Hard or Deadly        Deadly
Tolerance: across the campaign at least half of the regular fights sit in the tier's main band (easy: Easy, normal: Medium,
hard: Hard; brutal: Hard or Deadly). Winnable: no fight ever exceeds 1.3 x the Deadly threshold, a card with 2+ fights is never all
Deadly, and every sealed fight lists its clever-play levers and a winnable path (plan_cards.py validate checks all of it).

  difficulty.py --root R show
  difficulty.py --root R set brutal --by "player's words"    (logged in shared/settings_log.jsonl)
  difficulty.py parse "make it punishing"                    -> brutal
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import append_jsonl, atomic_write_json, campaign_root, now_iso, paths, read_json  # noqa: E402

TIERS = {
    "easy":   {"regular": ("easy", "medium"), "set_piece": ("medium", "hard"), "main": ("easy",)},
    "normal": {"regular": ("medium", "hard"), "set_piece": ("hard", "deadly"), "main": ("medium",)},
    "hard":   {"regular": ("medium", "hard"), "set_piece": ("deadly",), "main": ("hard",)},
    "brutal": {"regular": ("hard", "deadly"), "set_piece": ("deadly",), "main": ("hard", "deadly")},
}
DEFAULT = "hard"
DESCRIBE = {
    "easy": "Easy fights (DMG Easy, some Medium); set pieces Medium or Hard",
    "normal": "Normal fights (DMG Medium or Hard); set pieces Hard or Deadly",
    "hard": "Hard fights (DMG Hard, some Medium); set pieces Deadly",
    "brutal": "Brutal fights (DMG Hard or Deadly); set pieces Deadly, never over 1.3x Deadly; always winnable",
}
SYN = [  # checked in order; first match wins
    ("brutal", r"brutal|deadly|punishing|lethal|merciless|savage|nightmare|very hard|extreme|insane|unforgiving|hardcore|\b4\b"),
    ("easy", r"\beasy\b|casual|gentle|relaxed|forgiving|story mode|\blight\b|\blow\b|beginner|\b1\b"),
    ("normal", r"normal|medium|standard|moderate|average|balanced|middle|\b2\b"),
    ("hard", r"\bhard\b|challenging|tough|difficult|real challenge|\b3\b"),
]
NEG = re.compile(r"\b(not|no|never|don'?t|nothing|without|isn'?t)\b[^.,;]{0,20}$")


def parse_tier(text):
    """Map an answer to easy|normal|hard|brutal. Raises ValueError when unclear or when the only match is negated ('not brutal')."""
    s = " ".join(str(text or "").lower().replace("’", "'").split())
    if s in TIERS:
        return s
    hits = []
    for tier, rx in SYN:
        for m in re.finditer(rx, s):
            if NEG.search(s[:m.start()]):
                continue  # "not too brutal" does not pick brutal
            hits.append((m.start(), tier))
    tiers = {t for _, t in hits}
    if len(tiers) == 1:
        return tiers.pop()
    if len(tiers) > 1:
        raise ValueError(f"'{text}' names more than one difficulty ({', '.join(sorted(tiers))}); ask: easy, normal, hard or brutal?")
    raise ValueError(f"could not read a difficulty (easy, normal, hard or brutal) from '{text}'; ask again")


def get_tier(root):
    """settings.json difficulty_tier; None for campaigns made before 0.2.6 (no tier check for them)."""
    v = (read_json(Path(root) / "settings.json", {}) or {}).get("difficulty_tier")
    return v if v in TIERS else None


def is_set_piece(fight):
    return bool(fight.get("set_piece") or fight.get("boss"))


def allowed(tier, fight):
    return TIERS[tier]["set_piece" if is_set_piece(fight) else "regular"]


def set_tier(root, value, by):
    t = parse_tier(value)
    p = Path(root) / "settings.json"
    s = read_json(p, {}) or {}
    before = s.get("difficulty_tier")
    s["difficulty_tier"] = t
    atomic_write_json(p, s)
    append_jsonl(paths(root)["shared"] / "settings_log.jsonl", {"at": now_iso(root), "key": "difficulty_tier", "before": before, "after": t, "by": by})
    return before, t


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("show")
    st = sub.add_parser("set"); st.add_argument("tier"); st.add_argument("--by", required=True)
    pa = sub.add_parser("parse"); pa.add_argument("text")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "parse":
            print(parse_tier(a.text)); return 0
        root = campaign_root(a.root)
        if a.cmd == "show":
            t = get_tier(root)
            print(f"difficulty_tier {t}: {DESCRIBE[t]}" if t else f"difficulty_tier not set (campaign made before 0.2.6): {DESCRIBE[DEFAULT]}")
        else:
            b, t = set_tier(root, a.tier, a.by)
            print(f"difficulty_tier {b} -> {t}: {DESCRIBE[t]}. Cards already written keep their fights; re-check them with plan_cards.py validate.")
    except ValueError as ex:
        print(f"ERROR: {ex}", file=sys.stderr); return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

<!-- FILE: scripts/foreign_import.py sha256=2e0afa51cee20368ac76e704702228c42984a91374c080cd6907a4f6ae1c8b3e -->
~~~~~~python
#!/usr/bin/env python3
"""Adapter: read a campaign this builder did NOT make (shaped like ~/campaigns/sample: canon.md with per-row Tag lines,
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
Files named *.bak*, archive/, tests/, drafts/, kim_requests/, rolllog.jsonl, state_archive.json, *.py are never read.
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
~~~~~~

<!-- FILE: scripts/handoff.py sha256=f075f3fb1847a299b05a4114c6f43555f7a6c91775504b03f641e1e196852a37 -->
~~~~~~python
#!/usr/bin/env python3
"""Writes and validates handoffs; refuses inconsistent ones. Facts only, pulled from state.json,
so numbers can't be mistyped. Atomic: .tmp -> validate -> rename -> .done marker.

  handoff.py write --card 01 [--status mid_card --resume-point "..."] [--next-hint "..."]
      prints: HANDOFF_READY campaign=<id> card=<NN> file=<path> sha=<hash>
  handoff.py validate FILE [--offline]     (offline: skip live state/roll-log comparison)
"""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import (SCHEMA_VERSION, atomic_write_json, campaign_root, now_iso, paths,  # noqa: E402
                       read_json, read_jsonl, sha256_file)
from campaign import check_state  # noqa: E402

REQUIRED = ["schema_version", "campaign_id", "card", "status", "written_at", "party", "party_shared", "npcs_met",
            "location", "open_threads", "player_decisions", "rulings", "dm_errors_corrected", "deviations_from_card",
            "do_not_invent", "tone_notes", "sealed_in_play", "integrity"]
CHAR_REQUIRED = ["id", "name", "pronouns", "class", "hp", "ac", "abilities", "conditions", "limited_use",
                 "equipment", "single_use_items", "gold"]
NPC_REQUIRED = ["id", "name", "gender", "pronouns", "role", "location", "stance", "alive", "last_seen_day", "stat_ref"]


def build(root, card, status="complete", resume_point=None):
    p = paths(root)
    state = read_json(p["state"])
    notes = read_json(p["notes"], {}) or {}
    h = {
        "schema_version": SCHEMA_VERSION, "campaign_id": state["campaign_id"], "card": card, "status": status,
        "written_at": now_iso(root), "party": state["party"], "party_shared": state["party_shared"],
        "npcs_met": state["npcs_met"],
        "location": {k: state["location"][k] for k in ("region", "place", "day", "time", "hour", "clock_hours", "travel_position")},
        "open_threads": state["open_threads"],
    }
    for k in ("player_decisions", "rulings", "dm_errors_corrected", "deviations_from_card", "do_not_invent", "sealed_in_play"):
        h[k] = notes.get(k, [])
    h["tone_notes"] = notes.get("tone_notes", "")
    if status == "mid_card":
        h["resume_point"] = resume_point
    h["integrity"] = {"state_sha256": sha256_file(p["state"]), "roll_log_lines": len(read_jsonl(p["rolllog"])),
                      "validator_passed": False}
    return h


def validate(h, root=None, offline=False):
    errs = []
    for k in REQUIRED:
        if k not in h:
            errs.append(f"missing field: {k}")
    if errs:
        return errs
    if h["schema_version"] != SCHEMA_VERSION:
        errs.append(f"schema_version {h['schema_version']} != {SCHEMA_VERSION}")
    if not (isinstance(h["card"], str) and len(h["card"]) == 2 and h["card"].isdigit()):
        errs.append("card must be a two-digit string like '02'")
    if h["status"] not in ("complete", "mid_card"):
        errs.append("status must be complete or mid_card")
    if h["status"] == "mid_card" and not h.get("resume_point"):
        errs.append("mid_card handoff needs a resume_point")
    if not h["party"]:
        errs.append("party is empty")
    for c in h["party"]:
        for k in CHAR_REQUIRED:
            if k not in c:
                errs.append(f"{c.get('name', '?')}: missing {k}")
    for n in h["npcs_met"]:
        for k in NPC_REQUIRED:
            if k not in n:
                errs.append(f"NPC {n.get('id', '?')}: missing {k}")
    loc = h["location"]
    for k in ("region", "place", "day", "time"):
        if k not in loc:
            errs.append(f"location missing {k}")
    for t in h["open_threads"]:
        if "id" not in t or "text" not in t:
            errs.append("open thread missing id or text")
    # same invariants the live state must satisfy (0-charge items marked expended, slots, prepared spells...)
    errs += check_state({"party": h["party"], "party_shared": h["party_shared"], "location": loc}, h["npcs_met"])
    ig = h["integrity"]
    for k in ("state_sha256", "roll_log_lines", "validator_passed"):
        if k not in ig:
            errs.append(f"integrity missing {k}")
    if not offline and root is not None and not errs:
        p = paths(root)
        if sha256_file(p["state"]) != ig["state_sha256"]:
            errs.append("integrity: state.json hash does not match the handoff (state changed or handoff edited)")
        if len(read_jsonl(p["rolllog"])) != ig["roll_log_lines"]:
            errs.append("integrity: roll log length does not match the handoff")
        live = read_json(p["state"])
        mirror = {"party": live["party"], "party_shared": live["party_shared"], "npcs_met": live["npcs_met"],
                  "open_threads": live["open_threads"],
                  "location": {k: live["location"][k] for k in ("region", "place", "day", "time", "hour", "clock_hours", "travel_position")}}
        for k, v in mirror.items():
            if h.get(k) != v:
                errs.append(f"integrity: {k} block differs from state.json")
        from dice import verify  # noqa
        ok, msg = verify(root)
        if not ok:
            errs.append(f"integrity: roll log {msg}")
    return errs


def handoff_paths(root, card):
    d = paths(root)["handoffs"]
    return d / f"handoff_{card}.json", d / f"handoff_{card}.json.tmp", d / f"handoff_{card}.done", d / f"handoff_{card}.ack"


def write(root, card, status="complete", resume_point=None):
    final, tmp, done, _ = handoff_paths(root, card)
    if done.exists():
        raise SystemExit(f"ERROR: handoff {card} already written ({done.name} exists)")
    h = build(root, card, status, resume_point)
    atomic_write_json(tmp, h)
    errs = validate(read_json(tmp), root)
    if errs:
        rej = tmp.with_suffix(".rejected")
        os.replace(tmp, rej)
        return None, errs
    h["integrity"]["validator_passed"] = True
    atomic_write_json(tmp, h)
    os.replace(tmp, final)
    done.write_text(now_iso(root) + "\n", encoding="utf-8")
    return final, []


def ready_line(root, card, final):
    h = read_json(final)
    return f"HANDOFF_READY campaign={h['campaign_id']} card={card} file={final} sha={sha256_file(final)[:16]}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("write"); w.add_argument("--card", required=True)
    w.add_argument("--status", default="complete", choices=["complete", "mid_card"]); w.add_argument("--resume-point")
    v = sub.add_parser("validate"); v.add_argument("file"); v.add_argument("--offline", action="store_true")
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    if a.cmd == "write":
        final, errs = write(root, a.card, a.status, a.resume_point)
        if errs:
            print("HANDOFF REFUSED (fix state, then write again):\n  " + "\n  ".join(errs))
            return 2
        print(ready_line(root, a.card, final))
        return 0
    h = read_json(a.file)
    errs = validate(h, root, offline=a.offline)
    if errs:
        print("INVALID:\n  " + "\n  ".join(errs)); return 1
    print("VALID"); return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

<!-- FILE: scripts/hook_check.py sha256=e4eb7f095567bc441ce42ffabab67bbac335e7a212a5ee83b5977407aec8e394 -->
~~~~~~python
#!/usr/bin/env python3
"""Opening-hook check for the DM's first reply of a card (turn 1, the welcome). Read-only.

The welcome must orient the player, in a few lines, from the card's `## Party goal (player-safe)` section:
  - Why here: why the party is there
  - What they want: the job, the payoff or personal stake
  - Party thoughts: what one or two party members are thinking or suspect (in character, no spoilers)
  - First moves: one or two obvious first moves
then "Your call.", then the status block. Word cap for the welcome: 300 (status block not counted).

  hook_check.py --root SANDBOX --card 01 --file welcome.txt
Exit 0 = hook present, 3 = missing parts (listed). The QA scorer uses the same function.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reply_check import split_status  # noqa: E402

FIELDS = ["Why here", "What they want", "Party thoughts", "First moves"]
STOP = set("""a an the and or of to in on at for with from by is are was were be been it its this that these those you your yours they them
their he she his her him we our us as but if than then so not no nor do does did have has had will would can could should may might
what which who whom whose there here into over under about after before again more most some any all each every one two three four
only just very too also up down out off own same such other another when where why how while because until""".split())
THOUGHT = re.compile(r"\b(think\w*|suspect\w*|wonder\w*|reckon\w*|doubt\w*|mistrust\w*|uneas\w*|worr\w*|doesn'?t like|does not like|"
                     r"has a bad feeling|bad feeling|eyes narrow|narrows? (his|her|their) eyes|frown\w*|gut|hunch|feels?|feeling)\b", re.I)
MOVES = re.compile(r"\b(you (can|could|might)|options?:|first moves?|pay|lean on|talk to|ask|walk|keep walking|confront|go down|"
                   r"head|look|follow|approach)\b", re.I)
WELCOME_CAP = 300


def party_goal(card_text):
    m = re.search(r"^## Party goal \(player-safe\)\s*$(.*?)(?=^## |\Z)", card_text, re.M | re.S)
    if not m:
        return None
    out = {}
    for line in m.group(1).splitlines():
        mm = re.match(r"^\s*-\s*(Why here|What they want|Party thoughts|First moves):\s*(.+)$", line)
        if mm:
            out[mm.group(1)] = mm.group(2).strip()
    return out


def words(text):
    return {w for w in re.findall(r"[a-z][a-z'-]{3,}", text.lower()) if w not in STOP}


def hook_problems(welcome, card_text, party_names):
    """[] when the welcome has the hook. Each problem names the missing part."""
    body = split_status(welcome)[0]
    probs = []
    goal = party_goal(card_text)
    if goal is None:
        return ["the card has no '## Party goal (player-safe)' section (builder: add one)"]
    low = body.lower()
    # why here: share content words with the card's own line.
    # what they want: the same, AND a stated want (a want/goal word), since scene words alone (gate, road) are not a goal.
    WANT = re.compile(r"\b(want\w*|after|looking for|seek\w*|hoping|hope|goal|job|pay|paid|reward|coin|gold|work|earn|stake)\b", re.I)
    if "What they want" in goal and not WANT.search(body):
        probs.append("opening hook: 'What they want' missing (no stated goal, job, payoff or stake)")
    for field, need in (("Why here", 2), ("What they want", 1)):
        if field not in goal:
            probs.append(f"card's Party goal has no '{field}:' line")
            continue
        hit = words(goal[field]) & words(body)
        if len(hit) < need:
            probs.append(f"opening hook: '{field}' missing (the welcome shares {len(hit)} content word(s) with the card's line; needs {need})")
    # party thoughts: a party member named in the same sentence as a thinking/suspecting verb
    named = False
    for sent in re.split(r"(?<=[.!?])\s+|\n", body):
        if THOUGHT.search(sent) and any(re.search(rf"\b{re.escape(n)}\b", sent) for n in party_names):
            named = True
            break
    if not named:
        probs.append("opening hook: no party member's thought or suspicion (name one or two party members and what they think or suspect)")
    # first moves: a list, or an invitation with at least two action words
    bullets = len(re.findall(r"^\s*[-*] ", body, re.M))
    if bullets < 1 and len(set(m.group(0).lower() for m in MOVES.finditer(body))) < 2:
        probs.append("opening hook: no obvious first moves (offer one or two)")
    lines = [l.strip() for l in body.rstrip().splitlines() if l.strip()]
    if not lines or lines[-1] != "Your call.":
        probs.append("opening hook: the welcome must end with 'Your call.' (then the status block)")
    n = len(body.split())
    if n > WELCOME_CAP:
        probs.append(f"welcome is {n} words; cap {WELCOME_CAP} (status block not counted)")
    return probs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", required=True, help="campaign root or QA sandbox")
    ap.add_argument("--card", required=True)
    ap.add_argument("--file", required=True)
    a = ap.parse_args(argv)
    root = Path(a.root)
    card = root / "dm" / f"dm{a.card}" / "card.md"
    from cb_common import read_json
    st = read_json(root / "shared" / "state.json")
    names = [c["name"] for c in st["party"]]
    probs = hook_problems(Path(a.file).read_text(encoding="utf-8"), card.read_text(encoding="utf-8"), names)
    if probs:
        print("PROBLEMS:\n  " + "\n  ".join(probs))
        return 3
    print("opening hook OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

<!-- FILE: scripts/idea.py sha256=f1c1e7dc57b945c901c67d5c98ccf0a645456693a1ec8768cb7b1647dd5a397e -->
~~~~~~python
#!/usr/bin/env python3
"""Parse a player's free-text campaign idea (sent to the builder at any time) into what the builder needs.

  idea.py parse --text "..." [--campaigns-dir ~/campaigns] [--root NEW]
        prints JSON: source campaign (folder name or path found in the text, else null), options (fresh / party / universe, a combo is
        fine), years (signed; a range such as 80-100 uses its middle and is marked), party mode hints, the player-safe premise, the
        sealed sentences (secrets and mysteries the player wants revealed in play: author side only), and `ask`: the ONLY questions
        still missing (confirm_secrets: story facts guessed to be secrets; confirm with the player). With --root it also writes NEW/builder/carry/idea.md (player-safe) and NEW/builder/idea_sealed.md (author only).

It never starts a campaign and never guesses a source: when no folder is named the answer is `ask: ["source"]`.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_text, paths  # noqa: E402

SEALED_RX = re.compile(r"\b(sealed|secret|mystery|mysteries|hidden|revealed? in play|never revealed|twist|unrevealed|to be revealed|is real|are real|actually|turns out|secretly|the truth|in truth|the real|behind it all)\b", re.I)
PARTY_RX = re.compile(r"\b(same (?:characters|party|heroes|four|group|crew)|previous (?:characters|party)|old (?:characters|party)|original (?:characters|party|heroes)|bring back (?:the|my))\b", re.I)
NEWPARTY_RX = re.compile(r"\b(new (?:party|characters|heroes|group|crew)|different (?:party|characters))\b", re.I)
UNIVERSE_RX = re.compile(r"\b(same (?:universe|world|land|realm|setting|continent|region|country)|years? (?:after|later|before|earlier|prior|on)|generations? (?:after|later|before)|set in the same)\b", re.I)
FRESH_RX = re.compile(r"\b(unrelated|brand[- ]new world|totally new|completely new|fresh start|new world)\b", re.I)
SETUP_RX = re.compile(r"\b(I|I'd|I'm|we|we'd|my|me|us|our|want|wants|like|love|prefer|wish|please|let's|maybe|could|should|would|can|"
                      r"campaign|adventure|story|stories|game|setting|world|universe|land|realm|party|characters|heroes|level|levels|tone|"
                      r"grimdark|heroic|dark|gritty|fights?|combat|same|new|fresh|years?|later|earlier|start|play|playing|focus|theme|vibe|"
                      r"style|feel|like in|inspired)\b", re.I)
YEARS_RX = re.compile(r"(\d{1,4})(?:\s*(?:-|–|to)\s*(\d{1,4}))?\s*years?\s+(after|later|before|earlier|prior to|on from)", re.I)


def split_sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def find_source(text, campaigns_dir):
    cd = Path(campaigns_dir).expanduser()
    m = re.search(r"(/[\w./~-]*/campaigns/[\w-]+)", text) or re.search(r"(~/campaigns/[\w-]+)", text)
    if m:
        return str(Path(m.group(1)).expanduser())
    if cd.is_dir():
        names = sorted([p.name for p in cd.iterdir() if p.is_dir()], key=len, reverse=True)
        low = text.lower()
        for n in names:
            if re.search(rf"\b{re.escape(n.lower())}\b", low) and n.lower() not in ("new", "retired", "archive_notes"):
                return str(cd / n)
    return None


def parse(text, campaigns_dir="~/campaigns"):
    t = " ".join(text.split())
    src = find_source(t, campaigns_dir)
    opts = []
    party = bool(PARTY_RX.search(t)) and not NEWPARTY_RX.search(t)
    uni = bool(UNIVERSE_RX.search(t)) or bool(src and not party)
    if party:
        opts.append("party")
    if uni:
        opts.append("universe")
    if not opts:
        opts = ["fresh"] if (FRESH_RX.search(t) or not src) else ["universe"]
    years, rng, note = None, None, ""
    m = YEARS_RX.search(t)
    if m:
        lo = int(m.group(1)); hi = int(m.group(2)) if m.group(2) else lo
        sign = -1 if m.group(3).lower() in ("before", "earlier", "prior to") else 1
        years = sign * ((lo + hi) // 2)
        if hi != lo:
            rng = [sign * lo, sign * hi]
            note = f"a range ({lo}-{hi}) was given; its middle ({abs(years)}) is used: confirm or change"
    sents = split_sentences(t)
    sealed = [s for s in sents if SEALED_RX.search(s)]
    # 0.2.6 (B4): a later sentence that states a story fact (not a request about the campaign's setup) is treated as a secret
    # by default, e.g. "The grey heart had a twin." The builder confirms these with the player (ask: confirm_secrets).
    guessed = [s for i, s in enumerate(sents) if i > 0 and s not in sealed and not SETUP_RX.search(s)]
    sealed += guessed
    safe = [s for s in sents if s not in sealed]
    ask = []
    if guessed:
        ask.append("confirm_secrets")
    if ("universe" in opts or "party" in opts) and not src:
        ask.append("source")
    if "universe" in opts and years is None:
        ask.append("years")
    if "party" in opts:
        ask.append("party_mode")
    return {"source_campaign": src, "options": opts, "years": years, "years_range": rng, "years_note": note,
            "premise_player_safe": " ".join(safe)[:900], "sealed_sentences": sealed, "ask": ask, "free_text": t}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("parse"); p.add_argument("--text", required=True); p.add_argument("--campaigns-dir", default="~/campaigns"); p.add_argument("--root")
    a = ap.parse_args(argv)
    r = parse(a.text, a.campaigns_dir)
    if a.root:
        P = paths(a.root)
        (P["builder"] / "carry").mkdir(parents=True, exist_ok=True)
        atomic_write_text(P["builder"] / "carry" / "idea.md", "# The player's idea (player-safe part)\n\n" + (r["premise_player_safe"] or "(none)") + "\n")
        atomic_write_text(P["builder"] / "idea_sealed.md", "# The player's sealed idea lines (author only; revealed in play)\n\n" + "\n".join(f"- {s}" for s in r["sealed_sentences"]) + "\n")
    print(json.dumps({k: v for k, v in r.items() if k != "free_text"}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

