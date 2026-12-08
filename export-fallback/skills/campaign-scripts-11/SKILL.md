---
name: campaign-scripts-11
description: Packed source of the Campaign Builder scripts, part 11 of 14. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 11 of 14)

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

<!-- FILE: scripts/rules_profile.py sha256=be4a4c564f82657d748d27a3182e884ff5ad12f16246cd5acdcdc9c7bd2b726a -->
~~~~~~python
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
        m = re.search(r"^## Player-established facts.*?$(.*?)(?=^## |\Z)", canon, re.M | re.S)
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
~~~~~~

<!-- FILE: scripts/spawn_dm.py sha256=ba374917e1fe35c8fa5a70cf139ad1737eca07e03f927b34c791f44c16eac29f -->
~~~~~~python
#!/usr/bin/env python3
"""Builder: set up DM(n) for one card, in two steps, so the journal never claims a bot exists before it does.

  spawn_dm.py prepare --card 02
      Requires QA_PASSED for that card and pinned supplies. Builds dm/dmNN/ (card.md, sealed.md with only this card's
      sections, kit/ = that DM's supply files copied per the pinned manifest and sha256-checked, startup.md). Writes NO
      journal entry. Idempotent: never overwrites an existing startup.md. Prints the path of the bot request.
  spawn_dm.py confirm-created --card 02 --bot-id ID
      Run AFTER the bot has actually been created. Verifies the folder and kit, then journals SPAWNING and DM_ACTIVE
      (bot id recorded as confirmed), resets the card notes, and prints the START line to send to the DM.

If the bot was never created (or a journal shows DM_ACTIVE without confirmation): lifecycle.py rollback --to QA ...
"""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_text, campaign_root, paths, read_json, settings  # noqa: E402
from lifecycle import add_step, last, load  # noqa: E402
from plan_cards import front_matter, sync_shared_registry  # noqa: E402
from supplies import kit as make_kit, kit_verify  # noqa: E402

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "dm_startup.md"


def _difficulty_line(root):
    from difficulty import DESCRIBE, DEFAULT, get_tier
    t = get_tier(root)
    return f"{t} ({DESCRIBE[t]})" if t else f"{DEFAULT}, the default for campaigns made before 0.2.6 ({DESCRIBE[DEFAULT]})"


def build_folder(real_root, card, dest_root, template=TEMPLATE):
    """Build dm/dmNN under dest_root for the card: card, sealed sections, kit (from real_root's pinned supplies), startup.md.
    Used by `prepare` (dest_root == real_root) and by qa_run.py (dest_root == the QA sandbox), so QA grades a DM that is
    instructed exactly as the real one will be."""
    P = paths(real_root)
    lc = load(real_root)
    if not lc.get("supplies_version"):
        raise SystemExit("ERROR: supplies are not pinned; run `supplies.py --root R pin` first")
    d = paths(dest_root)["dm"] / f"dm{card}"
    d.mkdir(parents=True, exist_ok=True)
    created = "recorded existing"
    if not (d / "startup.md").exists():
        shutil.copyfile(P["cards"] / f"card_{card}.md", d / "card.md")
        shutil.copyfile(P["sealed"] / f"card_{card}.md", d / "sealed.md")
        fm = front_matter((d / "card.md").read_text(encoding="utf-8"))
        s = settings(real_root)
        text = Path(template).read_text(encoding="utf-8")
        for k, v in {"{{CARD}}": card, "{{TITLE}}": fm["title"], "{{CAMPAIGN_ID}}": lc["campaign_id"],
                     "{{KIT_VERSION}}": lc["supplies_version"], "{{KIT_DIR}}": str(d / "kit"), "{{ROOT}}": str(dest_root),
                     "{{DM}}": f"dm{card}", "{{CAP}}": str(s["dm_message_cap"]),
                     "{{SCRIPTS}}": s.get("scripts_dir") or str(Path(__file__).resolve().parent),
                     "{{DICE_COMPANION}}": s.get("dice_companion_url") or "(not chosen)",
                     "{{DIFFICULTY}}": _difficulty_line(real_root)}.items():
            text = text.replace(k, v)
        atomic_write_text(d / "startup.md", text)
        created = "created"
    if kit_verify(d / "kit"):  # missing or damaged kit (first time, or an interrupted earlier run)
        make_kit(real_root, card, d / "kit")
    return d, created


def prepare(root, card):
    lc = load(root)
    ad = lc.get("active_dm") or {}
    if ad.get("card") == card and ad.get("confirmed"):
        return paths(root)["dm"] / f"dm{card}", "exists", f"dm{card} already active (bot {ad.get('bot')}); nothing created"
    j = last(lc)
    if j is None or j["card"] != card or j["step"] not in ("QA_PASSED", "SPAWNING"):
        raise SystemExit(f"ERROR: card {card} has not passed QA (last step: {j and j['step']} card {j and j['card']})")
    d, created = build_folder(root, card, root)
    sync_shared_registry(root, card)
    return d, created, f"folder ready: {d} (no bot yet, nothing journaled)"


def confirm_created(root, card, bot_id):
    if not (bot_id or "").strip():
        raise SystemExit("ERROR: --bot-id is required: confirm only after the bot really exists")
    P = paths(root)
    lc = load(root)
    ad = lc.get("active_dm") or {}
    if ad.get("card") == card and ad.get("confirmed"):
        if ad.get("bot") != bot_id:
            raise SystemExit(f"ERROR: card {card} already has confirmed bot {ad.get('bot')}; not recording {bot_id}")
        return "already confirmed", _start_line(lc, card, P)
    j = last(lc)
    if j is None or j["card"] != card or j["step"] not in ("QA_PASSED", "SPAWNING"):
        raise SystemExit(f"ERROR: card {card} is not ready to confirm (last step: {j and j['step']} card {j and j['card']})")
    d = P["dm"] / f"dm{card}"
    if not (d / "startup.md").exists() or kit_verify(d / "kit"):
        raise SystemExit(f"ERROR: dm/dm{card} is not prepared (startup.md or kit missing/damaged); run `spawn_dm.py prepare` first")
    if j["step"] == "QA_PASSED":
        add_step(root, "SPAWNING", card)
    add_step(root, "DM_ACTIVE", card, bot=bot_id, confirmed=True)
    subprocess.run([sys.executable, str(Path(__file__).with_name("campaign.py")), "--root", str(root), "notes-reset"],
                   check=True, capture_output=True)
    return "confirmed", _start_line(load(root), card, P)


def _start_line(lc, card, P):
    return f"START campaign={lc['campaign_id']} card={card} state={P['state']} supplies={lc['supplies_version']}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare"); p.add_argument("--card", required=True)
    c = sub.add_parser("confirm-created"); c.add_argument("--card", required=True); c.add_argument("--bot-id", required=True)
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    if a.cmd == "prepare":
        d, created, msg = prepare(root, a.card)
        print(f"{created}: {d}")
        print(msg)
        if created != "exists":
            print(f"BOT REQUEST: create one DM bot named 'DM {a.card}' whose instructions are {d / 'startup.md'}; "
                  f"then run: spawn_dm.py --root {root} confirm-created --card {a.card} --bot-id <id>")
        return 0
    status, start = confirm_created(root, a.card, a.bot_id)
    print(f"{status}: bot {a.bot_id} for card {a.card}")
    print(start)
    return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

<!-- FILE: scripts/srd_data.py sha256=99ea69ea6a6e99dc623f1b6de588aedce0e87a87f94365e96c32686e0718db1c -->
~~~~~~python
"""Rules data for sheet rebuilds and fight rescaling: D&D 5e 2014 (SRD 5.1 names and numbers).
UNVERIFIED: typed in by the author, not diffed against the SRD text. `party_build.py` and `rescale.py` print this reminder.
Coverage is deliberately small: levels 1-5, classes Fighter (Champion), Rogue (Thief), Cleric (Life), Wizard (Evocation).
Anything outside the tables is refused with a clear message, never guessed.
"""
LEVEL_RANGE = (1, 5)
SKILL_ABILITY = {
    "Acrobatics": "dex", "Animal Handling": "wis", "Arcana": "int", "Athletics": "str", "Deception": "cha", "History": "int",
    "Insight": "wis", "Intimidation": "cha", "Investigation": "int", "Medicine": "wis", "Nature": "int", "Perception": "wis",
    "Performance": "cha", "Persuasion": "cha", "Religion": "int", "Sleight of Hand": "dex", "Stealth": "dex", "Survival": "wis",
}
ARMOR = {  # name: (base AC, kind, dex cap or None)
    "Leather armor": (11, "light", None), "Studded leather armor": (12, "light", None), "Chain shirt": (13, "medium", 2),
    "Scale mail": (14, "medium", 2), "Breastplate": (14, "medium", 2), "Half plate": (15, "medium", 2),
    "Chain mail": (16, "heavy", 0), "Splint": (17, "heavy", 0), "Plate": (18, "heavy", 0),
}
WEAPONS = {  # name: (damage die, kind, finesse, versatile die)
    "Longsword": ("1d8", "melee", False, "1d10"), "Shortsword": ("1d6", "melee", True, None), "Mace": ("1d6", "melee", False, None),
    "Quarterstaff": ("1d6", "melee", False, "1d8"), "Shortbow": ("1d6", "ranged", False, None), "Dagger": ("1d4", "melee", True, None),
    "Rapier": ("1d8", "melee", True, None), "Light crossbow": ("1d8", "ranged", False, None),
}
SIMPLE = {"Mace", "Quarterstaff", "Dagger", "Shortbow", "Light crossbow"}
FULL_CASTER_SLOTS = {1: {1: 2}, 2: {1: 3}, 3: {1: 4, 2: 2}, 4: {1: 4, 2: 3}, 5: {1: 4, 2: 3, 3: 2}}

SPELLS = {  # name: (level, wizard?, cleric?)  SRD 5.1 spells up to level 3 that these classes can use
    # cantrips
    "Acid Splash": (0, 1, 0), "Chill Touch": (0, 1, 0), "Dancing Lights": (0, 1, 0), "Fire Bolt": (0, 1, 0), "Light": (0, 1, 1),
    "Mage Hand": (0, 1, 0), "Mending": (0, 1, 1), "Message": (0, 1, 0), "Minor Illusion": (0, 1, 0), "Poison Spray": (0, 1, 0),
    "Prestidigitation": (0, 1, 0), "Ray of Frost": (0, 1, 0), "Shocking Grasp": (0, 1, 0), "True Strike": (0, 1, 0),
    "Guidance": (0, 0, 1), "Resistance": (0, 0, 1), "Sacred Flame": (0, 0, 1), "Spare the Dying": (0, 0, 1), "Thaumaturgy": (0, 0, 1),
    # level 1
    "Alarm": (1, 1, 0), "Burning Hands": (1, 1, 0), "Charm Person": (1, 1, 0), "Color Spray": (1, 1, 0), "Comprehend Languages": (1, 1, 0),
    "Detect Magic": (1, 1, 1), "Disguise Self": (1, 1, 0), "Expeditious Retreat": (1, 1, 0), "False Life": (1, 1, 0),
    "Feather Fall": (1, 1, 0), "Find Familiar": (1, 1, 0), "Fog Cloud": (1, 1, 0), "Grease": (1, 1, 0), "Identify": (1, 1, 0),
    "Jump": (1, 1, 0), "Longstrider": (1, 1, 0), "Mage Armor": (1, 1, 0), "Magic Missile": (1, 1, 0),
    "Protection from Evil and Good": (1, 1, 1), "Shield": (1, 1, 0), "Silent Image": (1, 1, 0), "Sleep": (1, 1, 0),
    "Thunderwave": (1, 1, 0), "Unseen Servant": (1, 1, 0), "Witch Bolt": (1, 1, 0),
    "Bane": (1, 0, 1), "Bless": (1, 0, 1), "Command": (1, 0, 1), "Create or Destroy Water": (1, 0, 1), "Cure Wounds": (1, 0, 1),
    "Detect Evil and Good": (1, 0, 1), "Detect Poison and Disease": (1, 0, 1), "Guiding Bolt": (1, 0, 1), "Healing Word": (1, 0, 1),
    "Inflict Wounds": (1, 0, 1), "Purify Food and Drink": (1, 0, 1), "Sanctuary": (1, 0, 1), "Shield of Faith": (1, 0, 1),
    # level 2
    "Alter Self": (2, 1, 0), "Arcane Lock": (2, 1, 0), "Blur": (2, 1, 0), "Darkness": (2, 1, 0), "Darkvision": (2, 1, 0),
    "Detect Thoughts": (2, 1, 0), "Flaming Sphere": (2, 1, 0), "Gust of Wind": (2, 1, 0), "Hold Person": (2, 1, 1),
    "Invisibility": (2, 1, 0), "Knock": (2, 1, 0), "Levitate": (2, 1, 0), "Mirror Image": (2, 1, 0), "Misty Step": (2, 1, 0),
    "Scorching Ray": (2, 1, 0), "See Invisibility": (2, 1, 0), "Shatter": (2, 1, 0), "Suggestion": (2, 1, 0), "Web": (2, 1, 0),
    "Aid": (2, 0, 1), "Augury": (2, 0, 1), "Calm Emotions": (2, 0, 1), "Enhance Ability": (2, 0, 1), "Lesser Restoration": (2, 0, 1),
    "Prayer of Healing": (2, 0, 1), "Silence": (2, 0, 1), "Spiritual Weapon": (2, 0, 1), "Warding Bond": (2, 0, 1), "Zone of Truth": (2, 0, 1),
    # level 3
    "Animate Dead": (3, 1, 1), "Blink": (3, 1, 0), "Counterspell": (3, 1, 0), "Dispel Magic": (3, 1, 1), "Fear": (3, 1, 0),
    "Fireball": (3, 1, 0), "Fly": (3, 1, 0), "Haste": (3, 1, 0), "Hypnotic Pattern": (3, 1, 0), "Lightning Bolt": (3, 1, 0),
    "Major Image": (3, 1, 0), "Slow": (3, 1, 0), "Stinking Cloud": (3, 1, 0), "Tongues": (3, 1, 1), "Vampiric Touch": (3, 1, 0),
    "Beacon of Hope": (3, 0, 1), "Create Food and Water": (3, 0, 1), "Daylight": (3, 0, 1), "Mass Healing Word": (3, 0, 1),
    "Remove Curse": (3, 1, 1), "Revivify": (3, 0, 1), "Spirit Guardians": (3, 0, 1), "Speak with Dead": (3, 0, 1),
}
LIFE_DOMAIN = {1: ["Bless", "Cure Wounds"], 3: ["Lesser Restoration", "Spiritual Weapon"], 5: ["Beacon of Hope", "Revivify"]}

PRIMARY = {"Fighter": "str", "Rogue": "dex", "Cleric": "wis", "Wizard": "int"}
SUBCLASS = {"Fighter": "Champion", "Rogue": "Thief", "Cleric": "Life", "Wizard": "Evocation"}  # the only ones in the tables
CLASSES = {
    "Fighter": {"die": 10, "saves": ["str", "con"], "pick": 2,
                "skills": ["Acrobatics", "Animal Handling", "Athletics", "History", "Insight", "Intimidation", "Perception", "Survival"],
                "armor": {"light", "medium", "heavy"}, "shield": True, "default_armor": "Chain mail"},
    "Rogue": {"die": 8, "saves": ["dex", "int"], "pick": 4,
              "skills": ["Acrobatics", "Athletics", "Deception", "Insight", "Intimidation", "Investigation", "Perception",
                         "Performance", "Persuasion", "Sleight of Hand", "Stealth"],
              "armor": {"light"}, "shield": False, "default_armor": "Leather armor"},
    "Cleric": {"die": 8, "saves": ["wis", "cha"], "pick": 2,
               "skills": ["History", "Insight", "Medicine", "Persuasion", "Religion"],
               "armor": {"light", "medium"}, "shield": True, "default_armor": "Scale mail", "caster": "wis"},
    "Wizard": {"die": 6, "saves": ["int", "wis"], "pick": 2,
               "skills": ["Arcana", "History", "Insight", "Investigation", "Medicine", "Religion"],
               "armor": set(), "shield": False, "default_armor": None, "caster": "int"},
}
DEFAULT_CANTRIPS = {
    "Cleric": ["Sacred Flame", "Guidance", "Spare the Dying", "Light", "Thaumaturgy"],
    "Wizard": ["Fire Bolt", "Mage Hand", "Prestidigitation", "Ray of Frost", "Light"],
}
DEFAULT_PREPARED = {
    "Cleric": ["Healing Word", "Guiding Bolt", "Shield of Faith", "Sanctuary", "Prayer of Healing", "Aid", "Spirit Guardians",
               "Dispel Magic", "Mass Healing Word", "Command", "Hold Person", "Silence"],
    "Wizard": ["Magic Missile", "Shield", "Detect Magic", "Mage Armor", "Misty Step", "Scorching Ray", "Fireball", "Counterspell",
               "Thunderwave", "Web", "Sleep", "Burning Hands", "Invisibility", "Lightning Bolt", "Dispel Magic", "Hold Person"],
}
# Feature text is a short paraphrase of the 2014 PHB; the DM reads these on the sheet instead of recalling them.
FEATURES = {
    "Fighter": {
        1: [("Fighting Style: Dueling", "+2 damage with a melee weapon held in one hand and no other weapon (a shield is fine)."),
            ("Second Wind", "Bonus action: regain 1d10 + fighter level HP. Once per short or long rest.")],
        2: [("Action Surge", "Once per short or long rest: take one extra action on your turn (not another Attack bonus action).")],
        5: [("Extra Attack", "Attack twice, not once, when you take the Attack action.")],
    },
    "Rogue": {
        1: [("Sneak Attack", "Once per turn, +{sneak}d6 damage with a finesse or ranged weapon if you have advantage or an ally is within 5 ft of the target."),
            ("Expertise", "Double proficiency bonus on the chosen skills / thieves' tools."),
            ("Thieves' Cant", "A secret mix of dialect, jargon, and code; you can hide messages in apparently normal conversation.")],
        2: [("Cunning Action", "Bonus action: Dash, Disengage, or Hide.")],
        5: [("Uncanny Dodge", "Reaction: halve the damage of one attack from an attacker you can see.")],
    },
    "Cleric": {
        1: [("Spellcasting", "Wisdom casting. Prepares WIS mod + level spells; domain spells are always prepared.")],
        2: [("Channel Divinity", "Once per short or long rest (twice from level 6): Turn Undead, or the domain option.")],
        5: [("Destroy Undead", "Turned undead of CR 1/2 or lower are destroyed.")],
    },
    "Wizard": {
        1: [("Spellcasting", "Intelligence casting from a spellbook. Prepares INT mod + level spells."),
            ("Arcane Recovery", "Once per day on a short rest: recover expended slots totalling up to half your wizard level (rounded up), none of 6th level or higher.")],
    },
}
SUBCLASS_FEATURES = {
    "Champion": {3: [("Improved Critical", "Weapon attacks score a critical hit on a roll of 19 or 20.")]},
    "Thief": {3: [("Fast Hands", "Cunning Action bonus action can also be Sleight of Hand, use thieves' tools, or Use an Object."),
                  ("Second-Story Work", "Climbing costs no extra movement; running jumps add DEX mod feet.")]},
    "Life": {1: [("Disciple of Life", "Healing spells of level 1+ heal an extra 2 + spell level HP."),
                 ("Bonus Proficiency: heavy armor", "Proficient with heavy armor.")],
             2: [("Channel Divinity: Preserve Life", "Action: restore up to 5 x cleric level HP total, split among creatures within 30 ft, each no higher than half their max HP.")]},
    "Evocation": {2: [("Evocation Savant", "Half cost and time to copy evocation spells into the spellbook."),
                      ("Sculpt Spells", "When you cast an evocation spell, protect 1 + spell level creatures you can see from it.")]},
}

# SRD monsters used by fight rescaling: name -> data. `family` groups creatures that can stand in for each other without
# changing the story; rescale_ok false means "different story" (intelligent, a boss, a changed element) and is never auto-picked.
MONSTERS = {
    "Wolf": {"cr": "1/4", "family": "wolves", "ac": 13, "hp": 11, "stat": "bite +4, 2d4+2, knock prone DC 11 STR; pack tactics", "rescale_ok": True},
    "Dire Wolf": {"cr": "1", "family": "wolves", "ac": 14, "hp": 37, "stat": "bite +5, 2d6+3, knock prone DC 13 STR; pack tactics", "rescale_ok": True},
    "Worg": {"cr": "1/2", "family": "wolves", "ac": 13, "hp": 26, "stat": "bite +5, 2d6+3, knock prone DC 13 STR", "rescale_ok": False},
    "Winter Wolf": {"cr": "3", "family": "wolves", "ac": 13, "hp": 75, "stat": "bite +6, 2d6+4, prone DC 14 STR; cold breath 4d8 DC 12 DEX (recharge 5-6)", "rescale_ok": False},
    "Awakened Shrub": {"cr": "0", "family": "awakened plants", "ac": 9, "hp": 10, "stat": "rake +1, 1d4-1, vulnerable to fire", "rescale_ok": True},
    "Twig Blight": {"cr": "1/8", "family": "awakened plants", "ac": 13, "hp": 4, "stat": "claws +3, 1d4+1, vulnerable to fire", "rescale_ok": False},
    "Vine Blight": {"cr": "1/2", "family": "awakened plants", "ac": 12, "hp": 26, "stat": "constrict +4, 2d6+2, grapple DC 12; entangle", "rescale_ok": False},
    "Awakened Tree": {"cr": "2", "family": "awakened plants", "ac": 13, "hp": 59, "stat": "slam +6, 3d6+4, vulnerable to fire", "rescale_ok": True},
    "Shambling Mound": {"cr": "5", "family": "awakened plants", "ac": 15, "hp": 136, "stat": "two slams +7, 2d8+4, engulf", "rescale_ok": False},
}
~~~~~~

<!-- FILE: scripts/supplies.py sha256=36456fa9504ef531c18351d2327d12a1ee5a449678a6818155ecdfa813b580f3 -->
~~~~~~python
#!/usr/bin/env python3
"""Supplies: every rule pack is a labeled file under $CB_HOME/supplies/, listed in supplies/manifest.json.
Audiences: builder (the builder reads these itself), dm-all (every DM), dm-ondemand (every DM, but read only when the topic comes up; not counted in the dm-all size cap), dm-card-NN (only the DM for card NN).

  supplies.py list [--audience builder|dm-all|dm-card-NN]
  supplies.py verify                          manifest vs files (ids, paths, audiences, sha256, no unlisted files)
  supplies.py refresh --version X             after editing a supply file: recompute sha256, set versions (build/maintenance)
  supplies.py --root R pin [--version X]      snapshot the DM-audience items into R/builder/supplies_pinned/X/ (never edited)
  supplies.py --root R kit --card NN --dest D copy that DM's kit (dm-all + dm-card-NN) from the pinned snapshot into D, plus KIT.md
  supplies.py kit-verify --dest D             a DM checks its own kit copy (exit 0 = every file present and unaltered)
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_json, atomic_write_text, campaign_root, cb_home, paths, read_json, sha256_file  # noqa: E402

AUD_RE = re.compile(r"^(builder|dm-all|dm-ondemand|dm-card-\d\d)$")
ITEM_KEYS = ("id", "version", "audience", "path", "purpose")
PREFIX = {"builder": "CB-BUILDER-", "dm-all": "CB-DM-", "dm-ondemand": "CB-DM-"}


def load_manifest(home):
    m = read_json(Path(home) / "supplies" / "manifest.json")
    if m is None:
        raise SystemExit(f"ERROR: no supplies/manifest.json under {home}")
    return m


def verify(home, manifest=None):
    home = Path(home)
    m = manifest or load_manifest(home)
    errs, seen = [], set()
    if not m.get("supplies_version"):
        errs.append("manifest has no supplies_version")
    for it in m.get("items", []):
        iid = it.get("id", "?")
        for k in ITEM_KEYS:
            if not it.get(k):
                errs.append(f"{iid}: missing {k}")
        if iid in seen:
            errs.append(f"{iid}: duplicate id")
        seen.add(iid)
        aud = it.get("audience", "")
        if not AUD_RE.match(aud):
            errs.append(f"{iid}: bad audience {aud!r}")
            continue
        if it.get("path") != f"supplies/{aud}/{iid}.md":
            errs.append(f"{iid}: path must be supplies/{aud}/{iid}.md, got {it.get('path')}")
        if not iid.startswith(PREFIX.get(aud, "CB-DM-")):
            errs.append(f"{iid}: id must start with {PREFIX.get(aud, 'CB-DM-')}")
        f = home / it.get("path", "")
        if not f.is_file():
            errs.append(f"{iid}: file missing {it.get('path')}")
        elif sha256_file(f) != it.get("sha256"):
            errs.append(f"{iid}: sha256 differs (file edited without `supplies.py refresh`)")
        elif not f.read_text(encoding="utf-8").startswith(f"# {iid}\n"):
            errs.append(f"{iid}: file does not start with its own label '# {iid}'")
    listed = {it.get("path") for it in m.get("items", [])}
    for f in sorted((home / "supplies").glob("*/*.md")):
        if f.relative_to(home).as_posix() not in listed:
            errs.append(f"unlisted supply file {f.relative_to(home).as_posix()}")
    return errs


def select(m, audiences):
    items = [it for it in m["items"] if it["audience"] in audiences]
    return sorted(items, key=lambda it: (it["audience"] != "dm-all", it["audience"], it.get("order", 999), it["id"]))


def refresh(home, version):
    home = Path(home)
    m = load_manifest(home)
    m["supplies_version"] = version
    for it in m["items"]:
        f = home / it["path"]
        if not f.is_file():
            raise SystemExit(f"ERROR: {it['id']}: file missing {it['path']}")
        s = sha256_file(f)
        if s != it.get("sha256"):
            it["version"] = version
            it["sha256"] = s
    atomic_write_json(home / "supplies" / "manifest.json", m)
    return verify(home)


def pin(root, home, version=None):
    P = paths(root)
    m = load_manifest(home)
    errs = verify(home, m)
    if errs:
        raise SystemExit("ERROR: supplies do not verify:\n  " + "\n  ".join(errs))
    version = version or m["supplies_version"]
    dst = P["supplies_pinned"] / version
    if dst.exists():
        raise SystemExit(f"ERROR: supplies {version} already pinned for this campaign; use a new version")
    items = [it for it in m["items"] if it["audience"] != "builder"]
    for it in items:
        (dst / it["audience"]).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(home) / it["path"], dst / it["path"].split("/", 1)[1])
    pm = {"schema": m.get("schema", 1), "supplies_version": version, "items": items}
    atomic_write_json(dst / "manifest.json", pm)
    lc = read_json(P["lifecycle"])
    if lc is not None:
        lc["supplies_version"] = version
        atomic_write_json(P["lifecycle"], lc)
    return dst, len(items)


def kit(root, card, dest):
    """Copy DM card's kit from the campaign's pinned snapshot (per its manifest), verify, write KIT.md."""
    P = paths(root)
    lc = read_json(P["lifecycle"]) or {}
    version = lc.get("supplies_version")
    if not version:
        raise SystemExit("ERROR: supplies are not pinned for this campaign; run `supplies.py pin` first")
    snap = P["supplies_pinned"] / version
    pm = read_json(snap / "manifest.json")
    if pm is None:
        raise SystemExit(f"ERROR: pinned snapshot {snap} has no manifest")
    items = select(pm, {"dm-all", "dm-ondemand", f"dm-card-{card}"})
    if not items:
        raise SystemExit("ERROR: no DM items in the pinned manifest")
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for it in items:
        src = snap / it["path"].split("/", 1)[1]
        if sha256_file(src) != it["sha256"]:
            raise SystemExit(f"ERROR: pinned {it['id']} was altered (sha256)")
        shutil.copyfile(src, dest / f"{it['id']}.md")
    rp = Path(root) / "shared" / "rules_profile.md"
    if rp.is_file():  # 0.2.5: a campaign carried over from earlier play ships the player's standing rules in every DM's kit
        shutil.copyfile(rp, dest / "CB-DM-RULES-PROFILE.md")
        items = list(items) + [{"id": "CB-DM-RULES-PROFILE", "version": "campaign", "audience": "dm-all",
                                "purpose": "This player's standing table rules carried from earlier play (campaign file shared/rules_profile.md).",
                                "sha256": sha256_file(dest / "CB-DM-RULES-PROFILE.md")}]
    kit_items = [{k: it[k] for k in ("id", "version", "audience", "purpose", "sha256")} for it in items]
    atomic_write_json(dest / "kit_manifest.json", {"supplies_version": version, "card": card, "items": kit_items})
    always = [it for it in items if it["audience"] != "dm-ondemand"]
    ondemand = [it for it in items if it["audience"] == "dm-ondemand"]
    lines = [f"# KIT for the DM of card {card} (supplies {version})", "",
             "Read every file below, in this order, at the start of every session. CB-DM-CORE first.", ""]
    lines += [f"{i}. `{it['id']}.md`: {it['purpose']}" for i, it in enumerate(always, 1)]
    if ondemand:
        lines += ["", "## On demand (do NOT read at session start; open only when the topic comes up)", ""]
        lines += [f"- `{it['id']}.md`: {it['purpose']}" for it in ondemand]
    atomic_write_text(dest / "KIT.md", "\n".join(lines) + "\n")
    errs = kit_verify(dest)
    if errs:
        raise SystemExit("ERROR: kit copy failed verification: " + "; ".join(errs))
    return items, version


def kit_verify(dest):
    dest = Path(dest)
    km = read_json(dest / "kit_manifest.json")
    if km is None:
        return [f"no kit_manifest.json in {dest}"]
    errs = []
    if not (dest / "KIT.md").is_file():
        errs.append("KIT.md missing")
    for it in km["items"]:
        f = dest / f"{it['id']}.md"
        if not f.is_file():
            errs.append(f"{it['id']}: missing")
        elif sha256_file(f) != it["sha256"]:
            errs.append(f"{it['id']}: altered")
    return errs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root"); ap.add_argument("--home")
    sub = ap.add_subparsers(dest="cmd", required=True)
    ls = sub.add_parser("list"); ls.add_argument("--audience")
    sub.add_parser("verify")
    rf = sub.add_parser("refresh"); rf.add_argument("--version", required=True)
    pn = sub.add_parser("pin"); pn.add_argument("--version")
    k = sub.add_parser("kit"); k.add_argument("--card", required=True); k.add_argument("--dest", required=True)
    kv = sub.add_parser("kit-verify"); kv.add_argument("--dest", required=True)
    a = ap.parse_args(argv)
    home = Path(a.home).resolve() if a.home else cb_home()
    if a.cmd == "list":
        for it in sorted(load_manifest(home)["items"], key=lambda i: (i["audience"], i.get("order", 999))):
            if not a.audience or it["audience"] == a.audience:
                print(f"{it['id']}\t{it['audience']}\t{it['path']}\t{it['purpose']}")
        return 0
    if a.cmd == "verify":
        errs = verify(home)
        if errs:
            print("PROBLEMS:\n  " + "\n  ".join(errs)); return 1
        print(f"supplies OK: {len(load_manifest(home)['items'])} items, version {load_manifest(home)['supplies_version']}"); return 0
    if a.cmd == "refresh":
        errs = refresh(home, a.version)
        print("PROBLEMS:\n  " + "\n  ".join(errs) if errs else f"refreshed to {a.version}"); return 1 if errs else 0
    if a.cmd == "kit-verify":
        errs = kit_verify(a.dest)
        if errs:
            print("KIT PROBLEMS: " + "; ".join(errs)); return 1
        print(f"KIT OK {len(read_json(Path(a.dest) / 'kit_manifest.json')['items'])} files"); return 0
    root = campaign_root(a.root)
    if a.cmd == "pin":
        dst, n = pin(root, home, a.version)
        print(f"supplies pinned at {dst} ({n} DM items)"); return 0
    items, version = kit(root, a.card, a.dest)
    print(f"kit for card {a.card}: {len(items)} files, supplies {version}, at {a.dest}"); return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

