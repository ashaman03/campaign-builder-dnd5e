---
name: campaign-scripts-11
description: Packed source of the Campaign Builder scripts, part 11 of 20. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 11 of 20)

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

<!-- FILE: scripts/new_campaign.py sha256=5a04789a5d40af7d114b61cd522da8fccbb3cbb52d835a3e34231e8a3e519853 -->
~~~~~~python
#!/usr/bin/env python3
"""New campaign from a finished one (or from an idea): options, carry-over, self-check, package for a fresh builder bot, naming.

Options the player can pick (any one, a combo, or free text):
  fresh     a whole new, unrelated campaign (normal full interview)
  party     the same party: sheets, gear, features, pronouns exactly as in the files (keep level and gear, or restart at level 1-5)
  universe  the same world at a different time: revealed lore, time-shifted (--years +N / -N); a new party unless combined with `party`
The old campaign folder is READ-ONLY here: this script writes only into the NEW campaign folder (and, for a campaign this builder made,
new files under OLD/export/ for the world bible). Source campaigns this builder did not make are read-only too (--source-folder).

  new_campaign.py menu                                     the player-facing text
  new_campaign.py check --old-root OLD --options party,universe [--chat-messages N] [--old-share PCT] [--mode new-campaign|mid-campaign]
        the scripted self-check: run it myself, or create a fresh builder bot? (also: lifecycle.py new-campaign-check)
  new_campaign.py create --old-root OLD | --source-folder DIR  --new-id ID --options ... [--party-mode keep|restart --level N --dead exclude]
        [--years +N --party-role legend|present|none] [--idea-text T] [--decision self|new_builder] [--left PCT]
  new_campaign.py package-build --root R [--kind new|handoff]    startup.md + PACKAGE.json (the manifest) for a fresh builder bot
  new_campaign.py package-check --root R                         proves the package is complete (see below); exit 0 = complete
  new_campaign.py request-bot --root R / bot-result --root R --ok --bot-id ID | --failed --reason T     create-the-bot protocol
  new_campaign.py handoff-builder --root R --reason T            mid-campaign: package this builder's campaign for a fresh builder
  new_campaign.py status --root R
Package manifest (builder/new_builder/PACKAGE.json) and package-check: every listed file exists and matches its sha256; the supplies
snapshot is pinned and equals the installed version; startup.md has no placeholder, names the root, and never points at the old folder;
lineage matches what is present (universe -> shared/lore.json and builder/lore_sealed.json; party -> carry/party.json); a rules profile
exists; sealed lore is only author-side (builder/lore_sealed.json) and leakcheck passes on everything a DM or the player can read;
carried pronouns/genders are consistent and every carried name is distinct; every pre-filled interview answer is a real question id.

Hands-off: the player's only action is opening the bot the builder names. If creating the bot fails the builder retries once, then
tells the player in one line and keeps running the campaign itself.
"""
import argparse
import copy
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import (append_jsonl, atomic_write_json, atomic_write_text, campaign_root, cb_home, ensure_layout, now_iso, paths,  # noqa: E402
                       read_json, sha256_file)

SOFT_MESSAGES = 300
HARD_MESSAGES = 500
UNRELATED_SHARE = 25.0
UNRELATED_CHAT = 150
MID_HANDOFF_MESSAGES = 350
HARD_BYTES = 50 * 1024 * 1024
NAME_PREFIX = "Campaign Builder for D&D 5e - "  # 0.2.6 (the owner 9:52 PM): trademark-safe fan-tool form; "&" in display names only
MAX_TITLE = 40
OPTIONS = ("fresh", "party", "universe")
PREF_IDS = ["experience", "who_rolls", "dice_companion", "address", "hard_lines", "fight_pacing", "card_testing", "narration", "bookkeeping",
            "status_block", "self_correct", "crits", "retcons", "mid_questions", "house_rules", "banned", "recommendations", "difficulty_tier"]
STORY_IDS = ["setting_type", "tone", "enemies", "setting", "humor", "lethality", "story_fight_ratio", "twists"]

MENU = """Your campaign is finished. What would you like next? You can pick one, mix them, or just describe what you want.
  1) A whole new, unrelated campaign (a fresh world and a fresh party).
  2) A new campaign with the same characters (keep their level and gear, or start them over at a level from 1 to 5).
  3) A new campaign in the same world, set at a different time (tell me how many years later or earlier).
Examples of mixing: 2 + 3 is the same characters in the same world years later. Or describe your own idea in a few sentences.
I'll bring over what you choose, show you the carried answers so you can change them, and only ask what is missing."""


def tree_stat_hash(root, skip_export=False):
    """Cheap proof a folder was not touched: path, size, mtime of every file (skip_export: ignore OLD/export/, where the bible is written)."""
    h = hashlib.sha256()
    for dp, dn, fn in os.walk(root):
        dn.sort()
        if skip_export and Path(dp) == Path(root):
            dn[:] = [d for d in dn if d != "export"]
        for f in sorted(fn):
            p = Path(dp) / f
            try:
                st = p.stat()
            except OSError:
                continue
            h.update(f"{p.relative_to(root)}|{st.st_size}|{st.st_mtime_ns}\n".encode())
    return h.hexdigest()


def tree_bytes(root):
    return sum((Path(dp) / f).stat().st_size for dp, _, fn in os.walk(root) for f in fn if (Path(dp) / f).exists())


def clean_title(title):
    """0.2.6 (B7): keep letters of any alphabet (accents stay: "Éowyn's Rest"), digits, spaces and ' ’ : , . & ! -; drop the rest.
    A title with no letter or digit is empty (refused)."""
    import unicodedata
    t = re.sub(r"[\x00-\x1f\x7f]", " ", unicodedata.normalize("NFC", str(title)))
    t = "".join(ch for ch in t if ch.isalnum() or ch in " '’:,.&!-")
    t = " ".join(t.split()).strip(" -")
    if len(t) > MAX_TITLE:
        cut = t[:MAX_TITLE].rsplit(" ", 1)[0] or t[:MAX_TITLE]
        t = cut.strip(" -:,.")
    if not any(ch.isalnum() for ch in t):
        return ""
    return t


def slug(title):
    """File, folder and id names: ASCII 'dnd' style, never '&' (0.2.6)."""
    import unicodedata
    s = unicodedata.normalize("NFKD", clean_title(title)).encode("ascii", "ignore").decode().lower().replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "campaign"


def build_name(title):
    t = clean_title(title)
    if not t:
        raise SystemExit("ERROR: the campaign title is empty after cleaning; the builder keeps its default name until a title is set")
    return NAME_PREFIX + t


# ------------------------------------------------------------------ self-check
def check(old_root=None, options=("fresh",), chat_messages=None, old_share=None, mode="new-campaign", handoff_failed=False, size_bytes=None):
    opts = [o for o in options if o in OPTIONS] or ["fresh"]
    carries = "party" in opts or "universe" in opts
    reasons, decision = [], "self"
    if size_bytes is None and old_root and Path(old_root).is_dir():
        size_bytes = tree_bytes(old_root)
    factors = {"options": opts, "carries_party_or_world": carries, "chat_messages": chat_messages, "old_campaign_share_percent": old_share,
               "old_campaign_bytes": size_bytes, "mode": mode}
    if mode == "mid-campaign":
        if chat_messages is not None and chat_messages >= MID_HANDOFF_MESSAGES:
            decision = "new_builder"; reasons.append(f"my chat is long ({chat_messages} messages, limit {MID_HANDOFF_MESSAGES}) and everything I need is in the campaign files")
        elif size_bytes and size_bytes >= HARD_BYTES:
            decision = "new_builder"; reasons.append("the campaign state is very large")
        else:
            reasons.append("my chat is still light enough to keep going")
    elif (chat_messages is not None and chat_messages >= HARD_MESSAGES) or (size_bytes and size_bytes >= HARD_BYTES):
        decision = "new_builder"; reasons.append("I'm near my size limits (chat or campaign state)")
    elif not carries:
        if (old_share is not None and old_share >= UNRELATED_SHARE) or (chat_messages is not None and chat_messages >= UNRELATED_CHAT):
            decision = "new_builder"
            reasons.append("this is unrelated to the last story, and my chat is full of that story, so names and places could bleed into the new one")
        else:
            reasons.append("this is unrelated, but my chat holds very little of the old story, so there is no bleed-through risk")
    else:
        if chat_messages is not None and chat_messages >= SOFT_MESSAGES:
            decision = "new_builder"; reasons.append(f"my chat is long ({chat_messages} messages); the carried party and lore come from files, so a fresh builder loses nothing")
        else:
            reasons.append("the carried party and lore come from files, so I can run it myself without mixing anything up")
    if handoff_failed and decision == "new_builder":
        decision = "self"; reasons.append("a separate builder could not be created, so I'm running it myself")
    line = ("I'll run this new campaign myself" if decision == "self" else "I'm setting up a fresh builder for this new campaign") + ": " + reasons[0] + "."
    if mode == "mid-campaign":
        line = ("I'll keep running this campaign myself" if decision == "self" else "I'm handing this campaign to a fresh builder so it stays sharp") + ": " + reasons[0] + "."
    return {"decision": decision, "reasons": reasons, "factors": factors, "line": line}


# ------------------------------------------------------------------ party carry
def is_dead(c):
    return any(str(x).strip().lower() == "dead" for x in c.get("conditions", []))


def rest_sheet(c):
    c = copy.deepcopy(c)
    c["hp"]["cur"] = c["hp"]["max"]; c["hp"]["temp"] = 0
    c["conditions"] = []
    for k, v in (c.get("spell_slots") or {}).items():
        v["used"] = 0
    for lu in c.get("limited_use", []):
        lu["uses"] = lu["max"]
    return c


def restart_sheet(c, level):
    """Rebuild a played sheet at `level` (1-5) from its own build record; refuses sheets with no usable record."""
    import party_build as PB
    b = c.get("build") or {}
    src = copy.deepcopy(c)
    cls, lvl, sub = PB.parse_class(b.get("from") or c["class"])
    if lvl > 3:
        raise SystemExit(f"ERROR: {c['name']} has no source record at level 1-3 (class {c['class']}); use --party-mode keep, or hand-write the sheet")
    src["class"] = b.get("from") or c["class"]
    ab = dict(c["abilities"])
    for e in b.get("asi", []):
        for k, v in (e.get("increase") or {}).items():
            ab[k] -= v
    src["abilities"] = ab
    choices = {"subclass": b.get("subclass") or sub}
    if b.get("asi"):
        choices["asi"] = b["asi"]
    sheet, _, _ = PB.build_sheet(src, level, {k: v for k, v in choices.items() if v})
    sheet["pronouns"] = c["pronouns"]
    sheet["id"], sheet["name"] = c["id"], c["name"]
    return sheet


def carry_party(old_root, mode, level, dead):
    st = read_json(paths(old_root)["state"])
    if st is None:
        raise SystemExit("ERROR: the old campaign has no shared/state.json")
    members = st["party"]
    deads = [c["name"] for c in members if is_dead(c)]
    if deads and dead != "exclude":
        raise SystemExit(f"ERROR: {deads} died in the old campaign. Ask the player: leave them out (--dead exclude) or hand-write a return. Nothing carried.")
    members = [c for c in members if not is_dead(c)]
    if not members:
        raise SystemExit("ERROR: no living party members to carry")
    if mode == "restart":
        if not 1 <= int(level) <= 5:
            raise SystemExit("ERROR: --level must be 1 to 5")
        out = [restart_sheet(c, int(level)) for c in members]
        shared = {"gold": 0}
        if st["party_shared"].get("formation"):
            shared["formation"] = st["party_shared"]["formation"]
    else:
        out = [rest_sheet(c) for c in members]
        shared = copy.deepcopy(st["party_shared"])
    ids = {c["id"] for c in out}
    if "formation" in shared:
        f = shared["formation"]
        shared["formation"] = {k: [i for i in v if i in ids] for k, v in f.items()}
    problems = []
    from campaign import check_state
    probe = {"schema_version": 1, "campaign_id": "probe", "party": out, "party_shared": shared,
             "location": {"region": "r", "place": "p", "day": 1, "hour": 8, "time": "morning", "clock_hours": 0, "travel_position": None},
             "open_threads": [], "npcs_met": []}
    problems = check_state(probe)
    if problems:
        raise SystemExit("ERROR: carried party invalid:\n  " + "\n  ".join(problems))
    return {"party": out, "party_shared": shared}, deads


# ------------------------------------------------------------------ create
def interview_of(root):
    iv = read_json(paths(root)["builder"] / "interview.json") if root else None
    return {k: v["value"] for k, v in ((iv or {}).get("answers") or {}).items()}


def is_builder_campaign(root):
    return (Path(root) / "builder" / "lifecycle.json").exists() or (Path(root) / "shared" / "state.json").exists()


def create(a):
    opts = [o.strip() for o in a.options.split(",") if o.strip()]
    bad = [o for o in opts if o not in OPTIONS]
    if bad:
        raise SystemExit(f"ERROR: unknown option(s) {bad}; use {list(OPTIONS)} (free-text ideas go in --idea-text)")
    if "fresh" in opts and len(opts) > 1:
        raise SystemExit("ERROR: 'fresh' is the unrelated option and cannot be mixed with party/universe")
    old = Path(a.old_root).resolve() if a.old_root else None
    foreign = Path(a.source_folder).resolve() if a.source_folder else None
    src = old or foreign
    carries = ("party" in opts) or ("universe" in opts)
    if carries and not src:
        raise SystemExit("ERROR: party/universe needs --old-root (a campaign this builder made) or --source-folder (any other campaign)")
    if foreign and "party" in opts:
        raise SystemExit("ERROR: sheets from a campaign this builder did not make are not converted; use universe (lore) and build the new party")
    if "universe" in opts and not a.years:
        raise SystemExit("ERROR: universe needs --years +N or -N (how far forward or back in time)")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", a.new_id):
        raise SystemExit(f"ERROR: bad new campaign id {a.new_id!r}")
    new = (src.parent if src else Path.home() / "campaigns") / a.new_id
    if a.new_root:
        new = Path(a.new_root).resolve()
    if new.exists():
        raise SystemExit(f"ERROR: {new} already exists; nothing is overwritten")
    if src and (new == src or src in new.parents):
        raise SystemExit("ERROR: the new campaign cannot live inside the source")
    from usage_guard import decide
    ug = decide(new.parent if new.parent.exists() else None, "builder_package", a.left)
    before = tree_stat_hash(src, skip_export=bool(old)) if src else None
    notes = []
    # 1. world bible from the source (validated BEFORE anything is created)
    bible_file = None
    if "universe" in opts:
        import lore_export as LE
        if foreign:
            import foreign_import as FI
            bible, stats, _ = FI.build(foreign)
            errs, _w = FI.validate_bible(bible)
            if errs:
                raise SystemExit("ERROR: the foreign bible does not validate:\n  " + "\n  ".join(errs[:5]))
            tmp = Path(a.scratch or (Path.home() / "scratch" / "new-campaign-tmp" / a.new_id)); tmp.mkdir(parents=True, exist_ok=True)
            bible_file = tmp / "world_bible.json"; atomic_write_json(bible_file, bible)
        else:
            old_b = LE.latest_bible(old)
            b = LE.build(old)
            if old_b is None or read_json(old_b).get("source") != b["source"]:
                bible_file = LE.write_bible(old, b, md=not ug["low"])
                notes.append(f"exported a world bible to {bible_file} (new file under the old campaign's export/)")
            else:
                bible_file = old_b
            errs, _w = LE.validate(old, bible_file)
            if errs:
                raise SystemExit("ERROR: the world bible does not validate:\n  " + "\n  ".join(errs[:6]))
    pdata = None
    if "party" in opts:
        pdata, deads = carry_party(old, a.party_mode, a.level, a.dead)
        if deads:
            notes.append(f"left out (died): {deads}")
    try:
        # 2. create the new folder
        P = ensure_layout(new)
        carry = P["builder"] / "carry"; carry.mkdir(parents=True, exist_ok=True)
        decision = a.decision
        chk = check(old, opts, a.chat_messages, a.old_share) if decision is None else {"decision": decision, "reasons": ["given"], "line": "", "factors": {}}
        if decision is None:
            decision = chk["decision"]
        if decision not in ("self", "new_builder"):
            raise SystemExit("ERROR: --decision is self or new_builder")
        sealed_notes = []
        if a.idea_text:
            import idea as IDEA
            r = IDEA.parse(a.idea_text)
            atomic_write_text(carry / "idea.md", "# The player's idea (player-safe part)\n\n" + (r["premise_player_safe"] or "(none)") + "\n")
            atomic_write_text(P["builder"] / "idea_sealed.md", "# The player's sealed idea lines (author only)\n\n" + "\n".join(f"- {s}" for s in r["sealed_sentences"]) + "\n")
            sealed_notes = r["sealed_sentences"]
        years = None
        if "universe" in opts:
            import lore_import as LI
            role = a.party_role or ("present" if "party" in opts else "legend")
            lore, pending = LI.do_import(old, new, a.years, role, str(bible_file))
            years = lore["gap"]["years"]
            notes.append(f"lore imported: {len(lore['npcs'])} NPCs, {len(lore['places'])} places, shift {years:+d} years; {len(pending)} decisions pending")
        if sealed_notes:
            sf = P["builder"] / "lore_sealed.json"
            sd = read_json(sf) or {"schema": 1, "sealed": {}, "rule": "builder side only"}
            sd["sealed"].setdefault("author_notes", []).extend(sealed_notes)
            atomic_write_json(sf, sd)
        # 3. party + prefill
        pre = {}
        oi = interview_of(old) if old else {}
        for k in PREF_IDS:
            if k in oi:
                pre[k] = {"value": oi[k], "from": f"player preference, {old.name}'s interview"}
        if "universe" in opts:
            for k in STORY_IDS:
                if k in oi:
                    pre[k] = {"value": oi[k], "from": f"same universe, {old.name}'s interview"}
        if pdata:
            atomic_write_json(carry / "party.json", pdata)
            lv = sorted({c["level"] for c in pdata["party"]})
            pre["party"] = {"value": f"{len(pdata['party'])} characters, all the player's, carried from {old.name}: " +
                            "; ".join(f"{c['name']} ({c['pronouns']}, {c['class']})" for c in pdata["party"]) + ". Sheets exact from the files.", "from": "same party"}
            pre["sheets"] = {"value": "use the carried sheets in builder/carry/party.json exactly (no rebuild)", "from": "same party"}
            pre["start_level"] = {"value": f"level {min(lv)} start; end level from campaign length; milestone leveling", "from": f"same party ({a.party_mode})"}
            pre["companions"] = {"value": "no", "from": "same party"}
            if a.party_mode == "restart":
                pre["start_level"]["from"] = f"same party, restarted at level {a.level}"
            bj = []
            if bible_file:
                bb = read_json(bible_file)
                bj = [f"- {n['name']} ({n['pronouns']}), {n['role']}: {n['relationship_to_party']}" for n in bb["revealed"]["npcs"] if n["fate"] != "dead"][:40]
            else:
                import lore_export as LE2
                try:
                    bb = LE2.build(old)
                    bj = [f"- {n['name']} ({n['pronouns']}), {n['role']}: {n['relationship_to_party']}" for n in bb["revealed"]["npcs"] if n["fate"] != "dead"][:40]
                except SystemExit:
                    bj = []
            atomic_write_text(carry / "party_backstory.md", "# Party backstory (player-safe; NPC relationships as the party left them)\n\n" +
                              "\n".join(bj or ["- (none recorded)"]) + "\n")
        atomic_write_json(carry / "prefill.json", {"schema": 1, "carried": opts, "answers": pre,
                                                    "note": "show every carried answer to the player; they may change any of them"})
        # 4. rules profile
        import rules_profile as RP
        prof = RP.build(new, source_root=old if (old and is_builder_campaign(old)) else None, source_folder=foreign, interview_from=old)
        RP.write(new, prof)
        # 5. settings + lineage
        st = {"parent_campaign": src.name if src else None, "carried": opts, "time_shift_years": years, "builder_decision": decision,
              "party_mode": a.party_mode if "party" in opts else None}
        if old and (read_json(old / "settings.json") or {}).get("card_testing"):
            st["card_testing"] = read_json(old / "settings.json")["card_testing"]
        atomic_write_json(new / "settings.json", st)
        atomic_write_json(P["builder"] / "previous_campaign.json",
                          {"previous_campaign": src.name if src else None, "previous_root": str(src) if src else None, "created_at": now_iso(new),
                           "options": opts, "years": years, "party_mode": a.party_mode if "party" in opts else None, "level": a.level,
                           "source_kind": "foreign" if foreign else "builder" if old else "none", "reason": a.reason or "",
                           "decision": decision, "decision_line": chk["line"], "idea": bool(a.idea_text)})
        atomic_write_json(P["builder"] / "new_campaign_check.json", chk)
        append_jsonl(P["builder"] / "carry_log.jsonl", {"at": now_iso(new), "op": "create", "options": opts, "decision": decision, "notes": notes})
        # 6. supplies pin (so the new builder, or this one, starts with the kit version it will use)
        from supplies import pin
        pin(new, cb_home())
        # 7. leak check on everything DM/player readable, and the old folder is unchanged
        import lore_import as LI2
        bad = LI2.leakcheck(new)
        if bad:
            raise SystemExit("ERROR: sealed lore reached a readable file:\n  " + "\n  ".join(bad))
        if src:
            if before != tree_stat_hash(src, skip_export=bool(old)):
                raise SystemExit(f"ERROR: the source folder changed during the run ({src}); stop and tell the owner")
    except BaseException:
        if new.exists():  # never delete: a failed create is renamed aside so the id can be reused
            from datetime import datetime
            os.replace(new, new.parent / f"{new.name}.failed-{datetime.now():%Y%m%d-%H%M%S}")
        raise
    return new, chk, notes, ug, before


# ------------------------------------------------------------------ package
def manifest_files(root):
    P = paths(root)
    prev = read_json(P["builder"] / "previous_campaign.json", {}) or {}
    files = ["settings.json", "builder/previous_campaign.json", "builder/carry/prefill.json", "shared/rules_profile.json", "shared/rules_profile.md",
             "builder/new_builder/startup.md"]
    opts = prev.get("options") or []
    if "universe" in opts:
        files += ["shared/lore.json", "builder/lore_sealed.json", "builder/lore_import_report.md"]
    if "party" in opts:
        files += ["builder/carry/party.json", "builder/carry/party_backstory.md"]
    if prev.get("idea"):
        files += ["builder/carry/idea.md"]
    pin = list((P["supplies_pinned"]).glob("*/manifest.json"))
    files += [str(f.relative_to(root)) for f in pin]
    return files


def startup_text(root, kind, name_line, title):
    home = cb_home()
    instr = (home / "builder" / "INSTRUCTIONS.md").read_text(encoding="utf-8")
    prev = read_json(paths(root)["builder"] / "previous_campaign.json", {}) or {}
    if kind == "handoff":
        head = f"""# You are taking over a campaign mid-way as a fresh Campaign Builder for D&D 5e
Campaign root: {root}. Everything is in files. Run `python3 {home}/scripts/lifecycle.py --root {root} resume --as-bot <your id>` and do exactly that next step.
The previous builder has stopped acting on this campaign. Do not look for its chat. {name_line}
"""
    else:
        head = f"""# You are a fresh Campaign Builder for D&D 5e, for ONE campaign
Campaign: {prev.get('previous_campaign') and 'a sequel/new campaign' or 'a new campaign'} ({root.name}); working title: {title or 'not set yet'}. Campaign root: {root}.
Everything you need is inside that folder: `builder/carry/` (prefill.json = the player's carried answers, party.json/party_backstory.md if the party carries,
idea.md if the player sent an idea), `shared/lore.json` (revealed world lore, time-shifted; DMs read it with `campaign.py get lore`), `shared/rules_profile.md`
(the player's standing rules; it goes into every DM's kit), `builder/lore_sealed.json` (AUTHOR ONLY: never into a DM kit, DM folder, shared/ or player text).
Do NOT open any other campaign folder, including the one this came from. Nothing in your chat history applies: you start clean.
First: `python3 {home}/scripts/new_campaign.py --root {root} package-check` (must pass). Then run the interview with `interview.py --root {root} prefill`:
show the carried answers, let the player change them, ask only what is missing, record with `--carried-ok`. {name_line}
Open with one friendly line saying what you carried over, then continue. The player did nothing to set you up; keep it that way.
"""
    return head + "\n---\n\n" + instr


def package_build(root, kind="new", title=None):
    root = Path(root)
    P = paths(root)
    d = P["builder"] / "new_builder"; d.mkdir(parents=True, exist_ok=True)
    nm = None
    lc = read_json(P["lifecycle"]) or {}
    t = title or ((lc.get("renames") or [{}])[-1].get("title") if lc.get("renames") else None)
    name_line = (f"Your profile name is `{build_name(t)}` (name only; keep your description and title)." if t
                 else "Your title is not set yet: when the interview and plan settle it, run `lifecycle.py name --title T` and rename yourself to the name it prints.")
    atomic_write_text(d / "startup.md", startup_text(root, kind, name_line, t))
    files = manifest_files(root) if kind == "new" else handoff_files(root)
    man = {"schema": 1, "kind": kind, "root": str(root), "built_at": now_iso(root), "supplies_version": cb_home() and read_json(cb_home() / "supplies" / "manifest.json")["supplies_version"],
           "bot_name": build_name(t) if t else None, "files": {f: sha256_file(root / f) for f in files if (root / f).exists()}, "missing_at_build": [f for f in files if not (root / f).exists()]}
    atomic_write_json(d / "PACKAGE.json", man)
    hf = P["builder"] / "builder_handoff.json"
    if not hf.exists():
        atomic_write_json(hf, {"state": "PACKAGED", "kind": kind, "attempts": 0, "events": [{"at": now_iso(root), "event": "packaged"}], "bot": None, "name": man["bot_name"]})
    return man


def handoff_files(root):
    P = paths(root)
    files = ["builder/lifecycle.json", "builder/interview.json", "builder/plan.md", "builder/canon/npc_registry.json", "shared/state.json", "settings.json",
             "builder/new_builder/startup.md"]
    files += [str(f.relative_to(root)) for f in sorted(P["cards"].glob("card_[0-9][0-9].md"))]
    files += [str(f.relative_to(root)) for f in sorted(P["sealed"].glob("card_[0-9][0-9].md"))]
    files += [str(f.relative_to(root)) for f in sorted(P["handoffs"].glob("handoff_*.json"))]
    files += [str(f.relative_to(root)) for f in P["supplies_pinned"].glob("*/manifest.json")]
    for opt in ("shared/lore.json", "builder/lore_sealed.json", "shared/rules_profile.json", "shared/rules_profile.md"):
        if (root / opt).exists():
            files.append(opt)
    return files


def package_check(root):
    root = Path(root)
    P = paths(root)
    res = []
    def ok(name, cond, detail=""):
        res.append({"check": name, "ok": bool(cond), "detail": detail if not cond else ""})
    pf = P["builder"] / "new_builder" / "PACKAGE.json"
    man = read_json(pf)
    ok("package manifest exists", man is not None, "run package-build")
    if man is None:
        return res
    miss = [f for f in man["files"] if not (root / f).exists()]
    ok("every manifest file exists", not miss, str(miss[:4]))
    bad = [f for f, h in man["files"].items() if (root / f).exists() and sha256_file(root / f) != h]
    ok("every manifest file matches its sha256", not bad, str(bad[:4]))
    ok("nothing required was missing when packaged", not man.get("missing_at_build"), str(man.get("missing_at_build")))
    from supplies import verify
    try:
        hm = read_json(cb_home() / "supplies" / "manifest.json")
        pins = [p.name for p in P["supplies_pinned"].iterdir()] if P["supplies_pinned"].is_dir() else []
        ok("supplies pinned", bool(pins), "no builder/supplies_pinned/<version>")
        ok("pinned version equals the installed version", hm["supplies_version"] in pins, f"pinned {pins}, installed {hm['supplies_version']}")
        ok("installed supplies verify", not verify(cb_home()), str(verify(cb_home())[:2]))
    except (OSError, TypeError) as e:
        ok("supplies readable", False, str(e))
    st = (P["builder"] / "new_builder" / "startup.md")
    txt = st.read_text(encoding="utf-8") if st.exists() else ""
    ok("startup.md exists, no placeholder, names the root", bool(txt) and "{{" not in txt and str(root) in txt, "")
    prev = read_json(P["builder"] / "previous_campaign.json", {}) or {}
    kind = man.get("kind", "new")
    if kind == "new":
        old_path = prev.get("previous_root")
        ok("startup.md never points at the old folder", not old_path or old_path not in txt, old_path)
        opts = prev.get("options") or []
        ok("lineage options valid", bool(opts) and all(o in OPTIONS for o in opts), str(opts))
        if "universe" in opts:
            ok("lore present (shared/lore.json)", (P["shared"] / "lore.json").exists())
            ok("sealed lore present on the author side", (P["builder"] / "lore_sealed.json").exists())
        if "party" in opts:
            ok("carried party present", (P["builder"] / "carry" / "party.json").exists())
        rp = read_json(P["shared"] / "rules_profile.json")
        ok("rules profile present with rules", bool(rp and rp.get("rules")), "")
        mdp = P["shared"] / "rules_profile.md"
        import rules_profile as RP
        ok("rules profile text within the kit cap", mdp.exists() and mdp.stat().st_size <= RP.room(root), f"{mdp.stat().st_size if mdp.exists() else 0} bytes, room {RP.room(root)}")
        # sealed only author-side
        import lore_import as LI
        leaks = LI.leakcheck(root)
        ok("no sealed lore in any DM- or player-readable file", not leaks, str(leaks[:2]))
        lj = P["shared"] / "lore.json"
        if lj.exists():
            ok("shared/lore.json has no sealed layer or secret field", not _has_key(read_json(lj), {"secret", "sealed", "npc_secrets", "sealed_sections", "unmet_npcs"}), "")
        # carried consistency
        names, probs = [], []
        pj = P["builder"] / "carry" / "party.json"
        if pj.exists():
            party = read_json(pj)["party"]
            for c in party:
                if c.get("pronouns") not in ("he/him", "she/her", "they/them"):
                    probs.append(f"{c['name']}: pronouns {c.get('pronouns')!r}")
                names.append(c["name"].lower())
        if lj.exists():
            lore = read_json(lj)
            for n in lore["npcs"]:
                if n.get("gender") in ("male", "female") and n.get("pronouns") != {"male": "he/him", "female": "she/her"}[n["gender"]]:
                    probs.append(f"{n['name']}: pronouns vs gender")
                names.append(n["name"].lower())
            if pj.exists():
                members = {m["name"].lower() for m in (lore.get("legend") or {}).get("members", [])}
        dup = [n for n in set(names) if names.count(n) > 1]
        ok("carried pronouns and genders are consistent", not probs, str(probs[:3]))
        ok("carried names are distinct (party and NPCs)", not dup, str(dup[:3]))
        pre = read_json(P["builder"] / "carry" / "prefill.json", {}) or {}
        qids = {q["id"] for q in read_json(cb_home() / "content" / "interview_questions.json")["questions"]}
        unknown = [k for k in (pre.get("answers") or {}) if k not in qids]
        ok("every pre-filled answer is a real interview question", not unknown, str(unknown))
        ok("lineage recorded in settings.json", (read_json(root / "settings.json", {}) or {}).get("carried") == opts, "")
    else:
        lc = read_json(P["lifecycle"])
        ok("lifecycle journal present", bool(lc and lc.get("journal") is not None), "")
        j = (lc or {}).get("journal") or []
        last = j[-1]["step"] if j else None
        ok("no DM is mid-card (a DM would message the old builder)", last not in ("DM_ACTIVE", "AWAIT_HANDOFF", "SPAWNING"), f"last step {last}")
        ok("canon registry and plan present", (P["canon"] / "npc_registry.json").exists() and (P["builder"] / "plan.md").exists())
        from campaign import check_state
        s = read_json(P["state"])
        ok("state is consistent", s is not None and not check_state(s, (read_json(P["npc_shared"], {"npcs": []}) or {"npcs": []})["npcs"]), "")
        import lore_import as LI
        ok("no sealed lore in any DM- or player-readable file", not LI.leakcheck(root), "")
    return res


def _has_key(x, keys):
    if isinstance(x, dict):
        return any(k in keys or _has_key(v, keys) for k, v in x.items())
    if isinstance(x, list):
        return any(_has_key(v, keys) for v in x)
    return False


# ------------------------------------------------------------------ bot creation protocol
def hf_path(root):
    return paths(root)["builder"] / "builder_handoff.json"


def request_bot(root):
    root = Path(root)
    res = package_check(root)
    failed = [r for r in res if not r["ok"]]
    if failed:
        raise SystemExit("ERROR: the package is not complete, so no bot is requested:\n  " + "\n  ".join(f"{r['check']}: {r['detail']}" for r in failed))
    hf = read_json(hf_path(root))
    man = read_json(paths(root)["builder"] / "new_builder" / "PACKAGE.json")
    if hf["state"] in ("HANDED_OFF",):
        return f"already handed off to {hf['bot']}; nothing to do", hf
    if hf["state"] == "FALLBACK_SELF" or hf["attempts"] >= 2:
        return "bot creation already failed twice: keep running the campaign yourself", hf
    hf["attempts"] += 1; hf["state"] = "REQUESTED"
    name = man.get("bot_name") or "Campaign Builder for D&D 5e"
    hf["events"].append({"at": now_iso(root), "event": f"requested attempt {hf['attempts']}"})
    atomic_write_json(hf_path(root), hf)
    msg = (f"BOT REQUEST (attempt {hf['attempts']} of 2): create ONE bot named '{name}' whose instructions are the file "
           f"{paths(root)['builder'] / 'new_builder' / 'startup.md'} (attach no skills; it uses the shared home ~/campaign-builder). "
           f"Then run: new_campaign.py --root {root} bot-result --ok --bot-id <id>   (or --failed --reason ...)")
    return msg, hf


def bot_result(root, ok, bot_id=None, reason=""):
    root = Path(root)
    hf = read_json(hf_path(root))
    if hf is None:
        raise SystemExit("ERROR: no builder_handoff.json; run package-build first")
    man = read_json(paths(root)["builder"] / "new_builder" / "PACKAGE.json") or {}
    name = man.get("bot_name") or "the new builder"
    if hf["state"] == "HANDED_OFF":
        return "already handed off", hf, ""
    if ok:
        if not (bot_id or "").strip():
            raise SystemExit("ERROR: --bot-id is required when the bot exists")
        hf.update({"state": "HANDED_OFF", "bot": bot_id}); hf["events"].append({"at": now_iso(root), "event": f"bot created: {bot_id}"})
        atomic_write_json(hf_path(root), hf)
        return "handed off", hf, f"{name} is ready: open it in your sidebar."
    hf["events"].append({"at": now_iso(root), "event": f"attempt {hf['attempts']} failed: {reason}"})
    if hf["attempts"] < 2:
        hf["state"] = "PACKAGED"
        atomic_write_json(hf_path(root), hf)
        return "retry once", hf, ""
    hf["state"] = "FALLBACK_SELF"
    atomic_write_json(hf_path(root), hf)
    return "keep going yourself", hf, "I couldn't set up a separate builder for this, so I'll run it myself."


def holder(root):
    hf = read_json(hf_path(root))
    if hf and hf["state"] == "HANDED_OFF":
        return hf["bot"]
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("menu")
    c = sub.add_parser("check"); c.add_argument("--old-root"); c.add_argument("--options", default="fresh"); c.add_argument("--chat-messages", type=int)
    c.add_argument("--old-share", type=float); c.add_argument("--mode", default="new-campaign", choices=["new-campaign", "mid-campaign"])
    c.add_argument("--handoff-failed", action="store_true")
    cr = sub.add_parser("create"); cr.add_argument("--old-root"); cr.add_argument("--source-folder"); cr.add_argument("--new-id", required=True)
    cr.add_argument("--new-root"); cr.add_argument("--options", required=True); cr.add_argument("--party-mode", choices=["keep", "restart"], default="keep")
    cr.add_argument("--level", type=int, default=1); cr.add_argument("--dead", default="error"); cr.add_argument("--years"); cr.add_argument("--party-role", choices=["legend", "present", "none"])
    cr.add_argument("--idea-text"); cr.add_argument("--decision"); cr.add_argument("--left", type=float); cr.add_argument("--reason", default="")
    cr.add_argument("--chat-messages", type=int); cr.add_argument("--old-share", type=float); cr.add_argument("--scratch")
    pb = sub.add_parser("package-build"); pb.add_argument("--kind", default="new", choices=["new", "handoff"]); pb.add_argument("--title")
    sub.add_parser("package-check")
    sub.add_parser("request-bot")
    br = sub.add_parser("bot-result"); br.add_argument("--ok", action="store_true"); br.add_argument("--failed", action="store_true"); br.add_argument("--bot-id"); br.add_argument("--reason", default="")
    hb = sub.add_parser("handoff-builder"); hb.add_argument("--reason", required=True); hb.add_argument("--chat-messages", type=int)
    sub.add_parser("status")
    a = ap.parse_args(argv)
    if a.cmd == "menu":
        print(MENU); return 0
    if a.cmd == "check":
        r = check(a.old_root, [o.strip() for o in a.options.split(",")], a.chat_messages, a.old_share, a.mode, a.handoff_failed)
        print(json.dumps(r, indent=2)); return 0
    if a.cmd == "create":
        new, chk, notes, ug, _ = create(a)
        print(f"NEW CAMPAIGN {a.new_id} at {new}")
        print(f"decision: {chk['decision']}. TELL THE PLAYER: {chk['line'] or '(decision given)'}")
        for n in notes: print(f"  {n}")
        if ug["line"]: print(f"  usage: {ug['line']}")
        print(f"next: " + ("package-build + request-bot (a fresh builder runs it)" if chk["decision"] == "new_builder" else "run the interview here: interview.py prefill, then record --carried-ok"))
        return 0
    root = campaign_root(a.root)
    if a.cmd == "package-build":
        m = package_build(root, a.kind, a.title)
        print(f"package built: {len(m['files'])} files, name {m['bot_name'] or 'default until the title is settled'}"); return 0
    if a.cmd == "package-check":
        res = package_check(root)
        for r in res:
            print(("PASS " if r["ok"] else "FAIL ") + r["check"] + (f" ({r['detail']})" if r["detail"] else ""))
        n_bad = sum(1 for r in res if not r["ok"])
        print("package complete" if not n_bad else f"{n_bad} check(s) failed")
        return 1 if n_bad else 0
    if a.cmd == "request-bot":
        msg, hf = request_bot(root); print(msg); return 0
    if a.cmd == "bot-result":
        if a.ok == a.failed:
            raise SystemExit("ERROR: pass exactly one of --ok or --failed")
        what, hf, line = bot_result(root, a.ok, a.bot_id, a.reason)
        print(what)
        if line: print("TELL THE PLAYER: " + line)
        if hf["state"] == "HANDED_OFF": print("OLD BUILDER: stop acting on this campaign now.")
        if what == "retry once": print(f"RETRY ONCE: run request-bot again (attempt {hf['attempts'] + 1} of 2)")
        return 0
    if a.cmd == "handoff-builder":
        chk = check(root, ["party"], a.chat_messages, None, "mid-campaign")
        man = package_build(root, "handoff")
        print(f"decision: {chk['decision']}. TELL THE PLAYER: {chk['line']}")
        if chk["decision"] == "new_builder":
            res = package_check(root)
            bad = [r for r in res if not r["ok"]]
            if bad:
                print("package not complete, so I keep running it myself: " + "; ".join(f"{r['check']} ({r['detail']})" for r in bad)); return 2
            msg, _ = request_bot(root); print(msg)
        return 0
    if a.cmd == "status":
        print(json.dumps(read_json(hf_path(root), {"state": "none"}), indent=2)); return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

