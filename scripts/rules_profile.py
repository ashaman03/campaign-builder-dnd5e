#!/usr/bin/env python3
"""Rules profile: the player's standing table rules and preferences, carried into a new campaign with where each came from.

  rules_profile.py --root NEW build [--source-root OLD] [--source-folder DIR] [--interview-from OLD]
        Writes NEW/shared/rules_profile.json (every rule with provenance) and NEW/shared/rules_profile.md (short; the DMs of the
        new campaign get it in their kit as CB-DM-RULES-PROFILE). Reads the source READ-ONLY. Sources, in order:
          1. the player's interview answers (NEW's own, or OLD's builder/interview.json)
          2. the source campaign's rule files: shared/rulings.md (builder campaigns) or RULES.md, rulings.md, rules/*.md and the
             player-established facts of canon.md (a campaign the builder did not make, e.g. starter)
          3. standing preferences the builder adds with `add` (each with the player's words and date)
  rules_profile.py --root NEW add --topic T --text "rule" --source "who said it, when"
  rules_profile.py --root NEW show

Each rule: id, topic, text, provenance [{kind, where}], found_in_source (true when the source's own files state it). A rule that the
source files do not mention is still listed when the player's interview or a recorded preference supports it, and is marked so.
Source lines that match no known topic are counted as unmapped, not guessed.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_json, atomic_write_text, campaign_root, now_iso, paths, read_json  # noqa: E402

MAX_MD_BYTES = 3600
TOPICS = [
    # (topic, regex over the source text, generic rule text used when the source states it)
    ("crits", r"nat(?:ural)?\s*20|\bcrit", "A natural 20 is a critical hit for everyone, player and foes alike; a crit doubles the damage dice."),
    ("damage_rolls", r"every damage|own roll|separate roll|damage[^.\n]{0,40}(?:its own|each|own) roll|roll[^.\n]{0,30}damage", "Every damage number comes from its own logged roll; never type a number from memory."),
    ("npc_names", r"fresh[- ]name|distinct|unique name|name_check|duplicate name|uncommon name", "NPC names are distinct: no two characters share an uncommon name; check every new name before using it."),
    ("pronouns", r"pronoun", "Pronouns are locked to the sheets and the NPC registry; scan every he/she/his/her before each send."),
    ("corrections", r"(?:correct|fix)[^.\n]{0,60}(?:favor|mistake|error)|cheat|DM-error|self[- ]correct", "A rules mistake that favors the player is corrected, not kept."),
    ("spoilers", r"spoiler|sealed|GM-only", "No spoilers: sealed material is opened only through the lookup the card names, one heading at a time."),
    ("travel", r"ride[- ]time|travel time|mile matrix|travel chart", "Travel times come from the ride-time chart only and stay consistent; partial legs are prorated."),
    ("files_first", r"files before|never ask[^.\n]{0,40}files", "Check the files before asking the player something the files answer."),
    ("status_block", r"status block", "Every reply ends with the status block (day, time, place, HP, gold, party)."),
]
INTERVIEW_RULES = [
    ("who_rolls", "rolls", "Who rolls: {v}."), ("address", "address", "Address the player as: {v}."), ("tone", "tone", "Tone: {v}."),
    ("enemies", "enemies", "Enemies: {v}."), ("lethality", "lethality", "Lethality: {v}."), ("hard_lines", "hard_lines", "Hard lines (never include): {v}."),
    ("self_correct", "corrections", "Self-correct DM errors that favored the player: {v}."), ("retcons", "other", "Retcons: {v}."),
    ("crits", "crits", "Crits: {v}."), ("status_block", "status_block", "Status block: {v}."), ("recommendations", "other", "Recommendations when stuck: {v}."), ("bookkeeping", "other", "Shops, downtime and bookkeeping: {v}."), ("narration", "other", "Narration: {v}."),
    ("house_rules", "other", "House rules: {v}."), ("banned", "other", "Banned or forced: {v}."), ("humor", "tone", "Humor: {v}."),
]
SKIP_VALUES = {"none", "none stated", "default", "", "default status block"}


def read(p):
    p = Path(p)
    return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""


def source_texts(root=None, folder=None):
    """[(label, text)] of the source's own rule files. Never reads state, logs, sealed or backup files."""
    out = []
    if root:
        out.append(("shared/rulings.md", read(Path(root) / "shared" / "rulings.md")))
    if folder:
        f = Path(folder)
        for n in ("RULES.md", "rulings.md"):
            out.append((n, read(f / n)))
        for p in sorted((f / "rules").glob("*.md")) if (f / "rules").is_dir() else []:
            if ".bak" not in p.name:
                out.append((f"rules/{p.name}", read(p)))
        canon = read(f / "canon.md")
        m = re.search(r"^## [A-Za-z][\w. '-]*-established facts.*?$(.*?)(?=^## |\Z)", canon, re.M | re.S)
        if m:
            out.append(("canon.md#player-established-facts", m.group(1)))
    return [(k, v) for k, v in out if v]


def interview_answers(root):
    iv = read_json(Path(root) / "builder" / "interview.json") if root else None
    return {k: v for k, v in ((iv or {}).get("answers") or {}).items()}


def locked_pronouns(texts):
    for label, t in texts:
        m = re.search(r"((?:[A-Z][a-z]+(?:, | and )?)+) are (?:ALL|all) \*\*(he/him|she/her|they/them)\*\*", t)
        if m:
            return [n for n in re.findall(r"[A-Z][a-z]+", m.group(1))], m.group(2), label
    return [], None, None


def build(new, source_root=None, source_folder=None, interview_from=None):
    new = Path(new)
    texts = source_texts(source_root, source_folder)
    rules, n = [], 0
    def add(topic, text, prov, found):
        nonlocal n
        n += 1
        rules.append({"id": f"R-{n:02d}", "topic": topic, "text": text, "provenance": prov, "found_in_source": found})
    for topic, rx, generic in TOPICS:
        hits = []
        for label, t in texts:
            c = len(re.findall(rx, t, re.I))
            if c:
                hits.append({"kind": "source file", "where": label, "matching_lines": c})
        if hits:
            add(topic, generic, hits, True)
    names, pr, where = locked_pronouns(texts)
    if names:
        add("pronoun_locks", f"{', '.join(names)}: all {pr}. Never use another pronoun for them.", [{"kind": "source file", "where": where}], True)
    ans = {}
    for r in (interview_from, new):
        if r:
            ans.update(interview_answers(r))
    for qid, topic, tmpl in INTERVIEW_RULES:
        v = ans.get(qid)
        if v and str(v["value"]).strip().lower() not in SKIP_VALUES:
            add(topic, tmpl.format(v=v["value"]), [{"kind": "interview answer", "where": qid, "from": v.get("source", "player")}], False)
    from difficulty import get_tier, DESCRIBE
    tier = get_tier(new)
    if tier:  # 0.2.6: the campaign's fight difficulty reaches every DM
        add("difficulty", f"Fight difficulty: {tier}. {DESCRIBE[tier]}. Run each sealed fight exactly as written.",
            [{"kind": "setting", "where": "difficulty_tier"}], False)
    for r in (new, ):
        extra = read_json(paths(r)["shared"] / "rules_profile_added.json", []) or []
        for e in extra:
            add(e["topic"], e["text"], [{"kind": "player said", "where": e["source"]}], False)
    covered = {r["topic"] for r in rules}
    unmapped = 0
    for label, t in texts:
        for line in t.splitlines():
            if line.startswith("- ") and not any(re.search(rx, line, re.I) for _, rx, _ in TOPICS) and not re.search(r"pronoun", line, re.I):
                unmapped += 1
    prof = {"schema": 1, "built_at": now_iso(new), "rules": rules, "topics_covered": sorted(covered),
            "source_files_read": [k for k, _ in texts], "unmapped_source_lines": unmapped,
            "note": "unmapped source lines were not carried; they stay in the source folder (read-only)"}
    return prof


KIT_CAP = 16000


def room(root=None):
    """0.2.6: bytes left for the rules profile in the DM's always-read kit = 16,000 - dm-all (the campaign's pinned version when
    pinned, else the installed supplies), capped at MAX_MD_BYTES."""
    from cb_common import cb_home
    base = None
    if root:
        P = paths(root)
        ver = (read_json(P["lifecycle"], {}) or {}).get("supplies_version")
        snap = P["supplies_pinned"] / ver if ver else None
        if snap and (snap / "manifest.json").exists():
            base = sum((snap / i["path"].split("/", 1)[1]).stat().st_size for i in read_json(snap / "manifest.json")["items"] if i["audience"] == "dm-all")
    if base is None:
        m = read_json(cb_home() / "supplies" / "manifest.json") or {"items": []}
        base = sum((cb_home() / i["path"]).stat().st_size for i in m["items"] if i["audience"] == "dm-all")
    return max(0, min(MAX_MD_BYTES, KIT_CAP - base))


HEAD = ["# Rules profile (this player's standing table rules; read every session)", "",
        "Where this file and a kit rule agree, they agree; where it adds, follow it. Full answers: shared/rules_profile.json.", ""]


def render_md(prof, max_bytes=MAX_MD_BYTES):
    """Every rule gets a line; NO rule is ever dropped (0.2.6). If the text is over max_bytes, the longest rule texts are shortened
    (ending with '...') until it fits; the full text stays in rules_profile.json. Raises if even short lines cannot fit."""
    rules = [(r["text"], r["provenance"][0]["where"]) for r in prof["rules"]]
    def build(texts):
        return "\n".join(HEAD + [f"- {tx} (from {w})" for tx, (_, w) in zip(texts, rules)]) + "\n"
    texts = [tx for tx, _ in rules]
    out = build(texts)
    MIN = 60  # a shortened rule keeps at least 60 characters plus "..."
    while len(out.encode()) > max_bytes:
        # hard lines, pronoun locks, address and difficulty are shortened last
        prot = {k for k, r in enumerate(prof["rules"]) if r["topic"] in ("hard_lines", "pronoun_locks", "address", "difficulty")}
        can = [k for k in range(len(texts)) if len(texts[k]) > MIN + 3]
        cand = [k for k in can if k not in prot] or can
        if not cand:
            raise SystemExit(f"ERROR: the rules profile ({len(rules)} rules) cannot fit in {max_bytes} bytes even shortened; "
                             "trim the kit supplies (never raise the cap, never drop a rule)")
        i = max(cand, key=lambda k: len(texts[k]))
        over = len(out.encode()) - max_bytes
        cut = max(MIN, len(texts[i]) - max(20, over + 4))
        texts[i] = texts[i][:cut].rstrip(" ,.;") + "..."
        out = build(texts)
    return out


def write(new, prof):
    P = paths(new)
    P["shared"].mkdir(parents=True, exist_ok=True)
    md = render_md(prof, room(new))
    prof["kit_bytes"] = len(md.encode())
    prof["shortened"] = sum(1 for line in md.splitlines() if line.startswith("- ") and "... (from " in line)
    atomic_write_json(P["shared"] / "rules_profile.json", prof)
    atomic_write_text(P["shared"] / "rules_profile.md", md)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build"); b.add_argument("--source-root"); b.add_argument("--source-folder"); b.add_argument("--interview-from")
    ad = sub.add_parser("add"); ad.add_argument("--topic", required=True); ad.add_argument("--text", required=True); ad.add_argument("--source", required=True)
    sub.add_parser("show")
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    if a.cmd == "add":
        f = paths(root)["shared"] / "rules_profile_added.json"
        cur = read_json(f, []) or []
        cur.append({"topic": a.topic, "text": a.text, "source": a.source, "at": now_iso(root)})
        paths(root)["shared"].mkdir(parents=True, exist_ok=True)
        atomic_write_json(f, cur)
        print("added; run `build` again to regenerate the profile"); return 0
    if a.cmd == "build":
        prof = build(root, a.source_root, a.source_folder, a.interview_from)
        write(root, prof)
        print(f"rules profile: {len(prof['rules'])} rules ({prof.get('kit_bytes')} bytes, {prof.get('shortened', 0)} shortened, none dropped), topics {prof['topics_covered']}, source files read {len(prof['source_files_read'])}, "
              f"unmapped source lines {prof['unmapped_source_lines']}")
        return 0
    print(read(paths(root)["shared"] / "rules_profile.md") or "no rules profile"); return 0


if __name__ == "__main__":
    sys.exit(main())
