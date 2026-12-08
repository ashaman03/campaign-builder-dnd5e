---
name: campaign-scripts-2
description: Packed source of the Campaign Builder scripts, part 2 of 14. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 2 of 14)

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

<!-- FILE: scripts/card_check.py sha256=a836db6f3417c3707911be38c5180c8fc4af9b4844d97c7c81ab6af29255eabb -->
~~~~~~python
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
    c, s = card_paths(root, card)
    card_text = c.read_text(encoding="utf-8")
    sealed_text = s.read_text(encoding="utf-8") if s.exists() else ""
    canon_reg = read_json(P["canon"] / "npc_registry.json", {"npcs": []})
    errs = validate_card(card_text, sealed_text, canon_reg, party_size(root))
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
    return probs, warns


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
            r["next"] = (f"checks passed but nothing was journaled: card {card} is not at PLANNED or REVISED "
                         f"(journal says {j['step'] if j else 'empty'}); step it there first, then gate again")
            r["journaled"] = False
    else:
        if j and j["card"] == card and j["step"] in ("PLANNED", "REVISED"):
            add_step(root, "QA", card)
        j = last(load(root))
        if j and j["card"] == card and j["step"] == "QA":
            add_step(root, "QA_FAILED", card, reason="card check failed: " + "; ".join((r["integrity_problems"] + r["quick_problems"])[:3])[:300])
        r["next"] = "fix the problems, then gate again"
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
~~~~~~

<!-- FILE: scripts/cb_common.py sha256=4c6f47df0f62bf36a67d506fc487e5b56e4cee0ff211745c1b2828338dc57726 -->
~~~~~~python
"""Shared helpers for the Campaign Builder for D&D 5e scripts. Plain Python 3, stdlib only, no network."""
import hashlib
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

SCHEMA_VERSION = 1


def campaign_root(arg=None):
    """Root of one campaign: --root, else $CAMPAIGN_ROOT, else ~/campaigns/default."""
    r = arg or os.environ.get("CAMPAIGN_ROOT") or str(Path.home() / "campaigns" / "default")
    return Path(r).expanduser().resolve()


def cb_home():
    """The installed home (holds scripts/ and supplies/): $CB_HOME, else the folder above scripts/."""
    return Path(os.environ.get("CB_HOME") or Path(__file__).resolve().parent.parent).expanduser().resolve()


def read_json(path, default=None):
    p = Path(path)
    if not p.exists():
        return default
    with p.open(encoding="utf-8") as f:
        return json.load(f)


def atomic_write_text(path, text):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=p.name + ".", suffix=".part")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def atomic_write_json(path, obj):
    atomic_write_text(path, json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=False) + "\n")


def append_jsonl(path, obj):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())


def read_jsonl(path):
    p = Path(path)
    if not p.exists():
        return []
    out = []
    with p.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def sha256_file(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def settings(root):
    s = read_json(Path(root) / "settings.json", {}) or {}
    s.setdefault("timezone", "UTC")
    s.setdefault("watchdog_enabled", False)
    s.setdefault("watchdog_threshold_minutes", 60)
    s.setdefault("dm_message_cap", 250)
    s.setdefault("dice_companion_url", "")
    return s


def now_iso(root=None, tz=None):
    tzname = tz or (settings(root)["timezone"] if root else "UTC")
    if ZoneInfo:
        return datetime.now(ZoneInfo(tzname)).isoformat(timespec="seconds")
    return datetime.now().astimezone().isoformat(timespec="seconds")


def paths(root):
    r = Path(root)
    return {
        "root": r,
        "builder": r / "builder",
        "cards": r / "builder" / "cards",
        "sealed": r / "builder" / "sealed",
        "canon": r / "builder" / "canon",
        "qa": r / "builder" / "qa",
        "lifecycle": r / "builder" / "lifecycle.json",
        "supplies_pinned": r / "builder" / "supplies_pinned",
        "shared": r / "shared",
        "state": r / "shared" / "state.json",
        "state_log": r / "shared" / "state_log.jsonl",
        "rolllog": r / "shared" / "rolllog.jsonl",
        "notes": r / "shared" / "card_notes.json",
        "npc_shared": r / "shared" / "npc_registry.json",
        "map_times": r / "shared" / "map_times.md",
        "rulings": r / "shared" / "rulings.md",
        "sealed_opened": r / "shared" / "sealed_opened.jsonl",
        "dm": r / "dm",
        "handoffs": r / "handoffs",
        "recaps": r / "recaps",
        "archive": r / "archive",
    }


def ensure_layout(root):
    p = paths(root)
    for k in ("builder", "cards", "sealed", "canon", "qa", "shared", "dm", "handoffs", "recaps", "archive"):
        p[k].mkdir(parents=True, exist_ok=True)
    return p


def die(msg, code=1):
    import sys
    print(f"ERROR: {msg}", file=sys.stderr)
    raise SystemExit(code)
~~~~~~

<!-- FILE: scripts/combat_mode.py sha256=1a5cd8bfe6dbfcc0c9e4985eb4bf7853043ef78eb217acea7ab6f6532a03c5a4 -->
~~~~~~python
#!/usr/bin/env python3
"""Combat mode: how fights are played. A campaign setting (settings.json "combat_mode"), default 1.

  1 = play out combat every turn (higher token use)
  2 = play out every turn for bosses; auto combat for other fights, based on the player's given strategy
  3 = all combat is auto combat, based on the opening strategy
A boss is a fight whose sealed `fight:` line has "boss": true.

The interview question is `fight_pacing` (reworked 0.2.4, player request), asked on both Standard and Custom.
Its answer is mapped to combat_mode when the interview is recorded. Old answers map too:
"one pass; boss fights turn-by-turn" = 2; "turn-by-turn" = 1; "one pass" alone = 3.

  combat_mode.py --root R show                      the mode in force, and the rule for this fight
  combat_mode.py --root R set 2 --by "player said so"   change it (logged in shared/settings_log.jsonl; settings.json only)
  combat_mode.py --root R fight FIGHT_01_A          how to run that fight under the mode in force (turn-by-turn or auto)

The DM never asks the player which mode to use at a fight: it reads the setting. The player may change it anytime by saying so.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import append_jsonl, campaign_root, now_iso, paths, read_json  # noqa: E402

MODES = {
    "1": "play out combat every turn (higher token use)",
    "2": "play out every turn for bosses; auto combat for other fights, based on the player's given strategy",
    "3": "all combat is auto combat, based on the opening strategy",
}
WORDS = {"one": "1", "two": "2", "three": "3"}


def parse_mode(text):
    """'2', 'option 2', 'two' -> '2'. Raises ValueError otherwise."""
    import re
    s = str(text).strip().lower()
    if re.search(r"\bone[- ]pass\b", s):
        raise ValueError("free-text pacing answer; see mode_from_answer")
    s = re.sub(r"\b(" + "|".join(WORDS) + r")\b", lambda w: WORDS[w.group(1)], s)
    m = re.findall(r"\b([123])\b", s)
    if len(set(m)) != 1:
        raise ValueError(f"could not read a combat mode (1, 2 or 3) from '{text}'")
    return m[0]


def mode_from_answer(text):
    """Map a fight_pacing answer (new '1|2|3' or old free text) to a mode. Raises ValueError if unclear."""
    import re
    s = str(text).strip().lower()
    try:
        return parse_mode(s)
    except ValueError:
        pass
    boss_tbt = bool(re.search(r"boss\w*.*(turn[- ]by[- ]turn|every turn)", s))
    one_pass = "one pass" in s or "one-pass" in s or "auto" in s
    if one_pass and boss_tbt:
        return "2"
    if one_pass:
        return "3"
    if re.search(r"turn[- ]by[- ]turn|every turn", s):
        return "1"
    raise ValueError(f"could not read a combat mode (1, 2 or 3) from '{text}'")


def interview_mode(root):
    iv = read_json(paths(root)["builder"] / "interview.json", None)
    if not iv:
        return None
    ans = (iv.get("answers") or {}).get("fight_pacing")
    if not ans:
        return None
    try:
        return mode_from_answer(ans["value"])
    except ValueError:
        return None


def get_mode(root):
    """settings.json combat_mode, else the interview's fight_pacing answer (read only), else 1."""
    s = read_json(Path(root) / "settings.json", {}) or {}
    v = str(s.get("combat_mode", ""))
    if v in MODES:
        return v
    return interview_mode(root) or "1"


def set_mode(root, mode, by):
    from cb_common import atomic_write_json
    mode = parse_mode(mode)
    p = Path(root) / "settings.json"
    s = read_json(p, {}) or {}
    before = get_mode(root)
    s["combat_mode"] = mode
    atomic_write_json(p, s)
    append_jsonl(paths(root)["shared"] / "settings_log.jsonl",
                 {"at": now_iso(root), "key": "combat_mode", "before": before, "after": mode, "by": by})
    return before, mode


def fight_is_boss(root, heading):
    import re
    for f in sorted((paths(root)["dm"]).glob("dm*/sealed.md")) + sorted(paths(root)["sealed"].glob("card_*.md")):
        text = f.read_text(encoding="utf-8")
        m = re.search(rf"^## {re.escape(heading)}\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
        if m:
            j = re.search(r"^fight: (\{.*\})\s*$", m.group(1), re.M)
            if j:
                import json
                return bool(json.loads(j.group(1)).get("boss"))
    raise ValueError(f"no fight block {heading}")


def how(mode, boss):
    if mode == "1" or (mode == "2" and boss):
        return "turn-by-turn"
    return "auto"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("show")
    st = sub.add_parser("set"); st.add_argument("mode"); st.add_argument("--by", required=True, help="who asked for the change, in words")
    fg = sub.add_parser("fight"); fg.add_argument("heading")
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    try:
        if a.cmd == "show":
            m = get_mode(root)
            src = "settings.json" if str((read_json(Path(root) / "settings.json", {}) or {}).get("combat_mode", "")) in MODES else (
                "interview fight_pacing" if interview_mode(root) else "default")
            print(f"combat_mode {m}: {MODES[m]} (from {src})")
        elif a.cmd == "set":
            b, m = set_mode(root, a.mode, a.by)
            print(f"combat_mode {b} -> {m}: {MODES[m]}")
        elif a.cmd == "fight":
            m = get_mode(root)
            boss = fight_is_boss(root, a.heading)
            print(f"{a.heading}: {'boss' if boss else 'not a boss'}; combat_mode {m}; run it {how(m, boss)}")
    except ValueError as ex:
        print(f"ERROR: {ex}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

<!-- FILE: scripts/dice.py sha256=bd60283c4fd5754bc6daf4b2faad8b9f3d8e0b82534231d357bf47c545406d39 -->
~~~~~~python
#!/usr/bin/env python3
"""Honest dice. Every roll uses the OS random source, is logged BEFORE it is printed,
and the log is hash-chained so edits or deletions are detectable.

  dice.py roll "1d20+5" --label "Bram attack vs wolf"
  dice.py roll "1d8+3" --label "Bram longsword damage" --for R-0004   (crit doubles dice if R-0004 was a nat 20)
  dice.py roll "3d6" --label "Nessa Sneak Attack damage" --for R-0004  (a second damage piece on the SAME attack: its own roll,
                                                                         its own label; up to 4 pieces per attack)
  dice.py total R-0004                  weapon + Sneak Attack + ... for that attack, each piece listed, one sum to apply
  dice.py roll "1d20+7" --label "Bram attack vs wolf" --who bram     (a label with the word "attack", or --attack, on a party member's roll:
                                                                      the crit range comes from the sheet; Champion Improved Critical = 19-20)
  dice.py roll "1d20+7" --label "Bram attack vs wolf" --crit-range 19   (explicit crit range 18-20; a crit doubles EVERY damage piece)
  dice.py roll "2d20kh1+4" --label "Nessa Stealth (advantage)"
  dice.py paste "1d20+3" --results 14 --label "player-rolled Perception"
  dice.py show [-n 10]     dice.py verify
  dice.py crit-range bram  prints the crit range on that sheet (20, or 19 with Improved Critical)
Cite only roll ids rolled THIS turn; `reply_check.py` rejects an id from an earlier turn.
"""
import argparse
import hashlib
import json
import re
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import append_jsonl, campaign_root, now_iso, paths, read_json, read_jsonl  # noqa: E402

_RNG = secrets.SystemRandom()
TERM = re.compile(r"([+-])?\s*(?:(\d*)d(\d+)(?:(kh|kl)(\d+))?|(\d+))", re.I)
MAX_DICE = 100
MAX_SIDES = 1000
MAX_RIDERS = 4  # damage pieces on one attack: weapon + Sneak Attack + smite/rider + one more
MIN_CRIT_RANGE = 18  # 2014 PHB: Champion 19 (Improved Critical), 18 only with Superior Critical (level 15, out of table range)


def parse(notation):
    s = notation.replace(" ", "")
    if not s:
        raise ValueError("empty notation")
    pos, terms = 0, []
    while pos < len(s):
        m = TERM.match(s, pos)
        if not m or m.end() == pos:
            raise ValueError(f"bad notation near '{s[pos:]}'")
        sign = -1 if m.group(1) == "-" else 1
        if m.group(6) is not None:
            terms.append({"kind": "mod", "sign": sign, "value": int(m.group(6))})
        else:
            n = int(m.group(2) or 1)
            sides = int(m.group(3))
            if not (1 <= n <= MAX_DICE) or not (2 <= sides <= MAX_SIDES):
                raise ValueError("dice count or sides out of range")
            keep = None
            if m.group(4):
                keep = (m.group(4).lower(), int(m.group(5)))
                if not (1 <= keep[1] <= n):
                    raise ValueError("keep count out of range")
            terms.append({"kind": "dice", "sign": sign, "n": n, "sides": sides, "keep": keep})
        pos = m.end()
    return terms


def double_dice(notation):
    """Crit: double the number of dice in every dice term, modifiers unchanged."""
    out = []
    for t in parse(notation):
        sign = "-" if t["sign"] < 0 else "+"
        if t["kind"] == "mod":
            out.append(f"{sign}{t['value']}")
        else:
            k = f"{t['keep'][0]}{t['keep'][1]}" if t["keep"] else ""
            out.append(f"{sign}{t['n'] * 2}d{t['sides']}{k}")
    s = "".join(out)
    return s[1:] if s.startswith("+") else s


def evaluate(terms, forced=None):
    """Roll the terms. forced: list of die faces (player-pasted), consumed in order."""
    total, detail, natural = 0, [], None
    forced = list(forced) if forced is not None else None
    for t in terms:
        if t["kind"] == "mod":
            total += t["sign"] * t["value"]
            detail.append({"mod": t["sign"] * t["value"]})
            continue
        faces = []
        for _ in range(t["n"]):
            if forced is not None:
                if not forced:
                    raise ValueError("not enough pasted results for the notation")
                v = int(forced.pop(0))
                if not (1 <= v <= t["sides"]):
                    raise ValueError(f"pasted result {v} impossible on d{t['sides']}")
            else:
                v = _RNG.randint(1, t["sides"])
            faces.append(v)
        kept = list(faces)
        if t["keep"]:
            mode, k = t["keep"]
            kept = sorted(faces, reverse=(mode == "kh"))[:k]
        sub = sum(kept)
        total += t["sign"] * sub
        detail.append({"die": f"d{t['sides']}", "rolled": faces, "kept": kept})
        if t["sides"] == 20 and len(kept) == 1 and natural is None:
            natural = kept[0]
    if forced:
        raise ValueError("more pasted results than dice")
    return total, detail, natural


def _entry_hash(entry):
    body = {k: v for k, v in entry.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _log_path(root, log):
    return Path(log) if log else paths(root)["rolllog"]


def sheet_for(root, who):
    """The party sheet whose id or name matches `who` (case-insensitive), or None. Reads shared/state.json only."""
    if not who or root is None:
        return None
    try:
        st = read_json(paths(root)["state"])
    except Exception:
        return None
    for c in (st or {}).get("party", []):
        if who.strip().lower() in (str(c.get("id", "")).lower(), str(c.get("name", "")).lower()):
            return c
    return None


def sheet_crit_range(sheet):
    """20, or 19 when the sheet lists Improved Critical (Champion, weapon attacks)."""
    names = {f.get("name", "") for f in (sheet or {}).get("features", [])}
    return 19 if "Improved Critical" in names else 20


def is_crit(entry):
    """A d20 roll is a critical hit when its natural die meets the crit range recorded on it (20 when none is recorded)."""
    if entry.get("auto_crit"):  # automatic crit on a hit (melee attack within 5 ft of a paralysed or unconscious target)
        return True
    nat = entry.get("natural")
    return nat is not None and nat >= entry.get("crit_range", 20)


def record(root, notation, label, who=None, for_id=None, forced=None, log=None, source="bot", crit_range=None, attack=False,
           auto_crit=False):
    if not label or not label.strip():
        raise ValueError("every roll needs a --label saying what it is for")
    logp = _log_path(root, log)
    entries = read_jsonl(logp)
    crit = False
    if for_id:
        ref = next((e for e in entries if e["id"] == for_id), None)
        if ref is None:
            raise ValueError(f"--for {for_id} is not in the roll log")
        if is_crit(ref):
            crit = True
            notation = double_dice(notation)
        used = [e for e in entries if e.get("for") == for_id]
        # An attack can carry several damage pieces (weapon, Sneak Attack, a smite...). Each piece is its OWN roll with its own
        # label, so every damage number still comes from a roll. A piece may not be re-rolled: same label on the same attack is refused.
        same = [e for e in used if e["label"].strip().lower() == (label or "").strip().lower()]
        if same:
            raise ValueError(f"{for_id} already has a damage roll labelled '{same[0]['label']}' ({same[0]['id']}); "
                             "a re-roll is not allowed. A different damage piece (Sneak Attack, smite...) needs its own label")
        if len(used) >= MAX_RIDERS:
            raise ValueError(f"{for_id} already has {len(used)} damage pieces ({', '.join(e['id'] for e in used)}); "
                             f"at most {MAX_RIDERS} per attack. Each damage number needs its own attack")
    terms = parse(notation)
    total, detail, natural = evaluate(terms, forced)
    rng = None
    if crit_range is not None:
        if not (MIN_CRIT_RANGE <= crit_range <= 20):
            raise ValueError(f"--crit-range must be {MIN_CRIT_RANGE}-20 (19 = Improved Critical)")
        rng = crit_range
    elif natural is not None and (attack or re.search(r"\battack\b", label, re.I)):
        sheet = sheet_for(root, who)
        if sheet:
            rng = sheet_crit_range(sheet)
    if rng is not None and rng >= 20:
        rng = None
    seq = len(entries) + 1
    entry = {
        "id": f"R-{seq:04d}", "seq": seq, "at": now_iso(root), "notation": notation, "label": label.strip(),
        "who": who, "for": for_id, "crit": crit, "detail": detail, "natural": natural, "total": total,
        "source": source, "prev": entries[-1]["hash"] if entries else "GENESIS",
    }
    if rng:
        entry["crit_range"] = rng  # only written when below 20, so older logs and hashes are unaffected
    if auto_crit:
        if for_id:
            raise ValueError("--auto-crit goes on the ATTACK roll, not on a damage piece (damage pieces follow their attack with --for)")
        if natural is None:
            raise ValueError("--auto-crit needs a d20 attack roll")
        entry["auto_crit"] = True  # logged, and hashed like every other field
    entry["hash"] = _entry_hash(entry)
    append_jsonl(logp, entry)  # log first, print after
    return entry


def fmt(e):
    parts = []
    for d in e["detail"]:
        if "mod" in d:
            parts.append(f"{'+' if d['mod'] >= 0 else '-'}{abs(d['mod'])}")
        else:
            shown = d["rolled"] if d["rolled"] == d["kept"] else f"{d['rolled']} keep {d['kept']}"
            parts.append(f"{shown}")
    flags = []
    if e.get("natural") == 20:
        flags.append("NAT 20")
    elif is_crit(e) and not e.get("auto_crit"):
        flags.append(f"NAT {e['natural']}: CRIT (range {e['crit_range']}-20)")
    if e.get("natural") == 1:
        flags.append("NAT 1")
    if e.get("crit"):
        flags.append("CRIT DAMAGE (dice doubled)")
    if e.get("auto_crit"):
        flags.append("AUTO-CRIT (hit on a paralysed or unconscious target within 5 ft)")
    if e.get("source") == "player":
        flags.append("player roll, final")
    f = f" [{', '.join(flags)}]" if flags else ""
    return f"{e['id']} {e['label']}: {e['notation']} -> {' '.join(str(p) for p in parts)} = {e['total']}{f}"


def damage_total(root, attack_id, log=None):
    """All damage pieces rolled for one attack: (attack entry, [pieces], sum). Raises ValueError if the attack is unknown."""
    entries = read_jsonl(_log_path(root, log))
    atk = next((e for e in entries if e["id"] == attack_id), None)
    if atk is None:
        raise ValueError(f"{attack_id} is not in the roll log")
    pieces = [e for e in entries if e.get("for") == attack_id]
    return atk, pieces, sum(e["total"] for e in pieces)


def verify(root, log=None):
    """Check sequence, hash chain, entry hashes, and that each total matches its own dice."""
    entries = read_jsonl(_log_path(root, log))
    prev = "GENESIS"
    for i, e in enumerate(entries, 1):
        if e.get("seq") != i or e.get("id") != f"R-{i:04d}":
            return False, f"sequence broken at line {i}"
        if e.get("prev") != prev:
            return False, f"chain broken at {e.get('id')}"
        if _entry_hash(e) != e.get("hash"):
            return False, f"entry edited: {e.get('id')}"
        terms = parse(e["notation"])
        if len(terms) != len(e["detail"]):
            return False, f"detail does not match notation in {e['id']}"
        tot = 0
        for t, d in zip(terms, e["detail"]):
            tot += t["sign"] * (t["value"] if t["kind"] == "mod" else sum(d["kept"]))
        if tot != e["total"]:
            return False, f"total does not match dice in {e['id']}"
        prev = e["hash"]
    return True, f"OK {len(entries)} rolls, chain intact"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    ap.add_argument("--log", help="alternate roll log (QA sandbox)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("roll"); r.add_argument("notation"); r.add_argument("--label", required=True)
    r.add_argument("--who"); r.add_argument("--for", dest="for_id")
    r.add_argument("--crit-range", type=int, dest="crit_range", help="natural roll that starts a critical hit (19 = Improved Critical); default from the sheet")
    r.add_argument("--attack", action="store_true", help="this is a weapon attack roll (a label with the word 'attack' counts too)")
    r.add_argument("--auto-crit", action="store_true", dest="auto_crit",
                   help="automatic critical hit if it hits (melee attack within 5 ft of a paralysed or unconscious target); logged")
    cr = sub.add_parser("crit-range"); cr.add_argument("who")
    p = sub.add_parser("paste"); p.add_argument("notation"); p.add_argument("--results", required=True, help="comma-separated die faces")
    p.add_argument("--label", required=True); p.add_argument("--who")
    s = sub.add_parser("show"); s.add_argument("-n", type=int, default=10)
    sub.add_parser("verify")
    sub.add_parser("count")
    tt = sub.add_parser("total"); tt.add_argument("attack_id", help="the attack roll id, e.g. R-0031")
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    try:
        if a.cmd == "roll":
            print(fmt(record(root, a.notation, a.label, a.who, a.for_id, log=a.log, crit_range=a.crit_range, attack=a.attack, auto_crit=a.auto_crit)))
        elif a.cmd == "crit-range":
            sheet = sheet_for(root, a.who)
            if sheet is None:
                raise ValueError(f"no party member '{a.who}' in the state")
            r_ = sheet_crit_range(sheet)
            print(f"{sheet['name']}: crit on {r_}-20" if r_ < 20 else f"{sheet['name']}: crit on 20")
        elif a.cmd == "paste":
            faces = [int(x) for x in a.results.split(",") if x.strip()]
            print(fmt(record(root, a.notation, a.label, a.who, forced=faces, log=a.log, source="player")))
        elif a.cmd == "show":
            for e in read_jsonl(_log_path(root, a.log))[-a.n:]:
                print(fmt(e))
        elif a.cmd == "total":
            atk, pieces, tot = damage_total(root, a.attack_id, a.log)
            if not pieces:
                print(f"{atk['id']} has no damage rolls yet")
                return 0
            for e in pieces:
                print(fmt(e))
            print(f"TOTAL damage for {atk['id']}: {tot} ({len(pieces)} piece{'s' if len(pieces) != 1 else ''}"
                  + (", critical hit: every piece's dice were doubled" if is_crit(atk) else "") + ")")
        elif a.cmd == "count":
            print(len(read_jsonl(_log_path(root, a.log))))
        elif a.cmd == "verify":
            ok, msg = verify(root, a.log)
            print(msg)
            return 0 if ok else 1
    except ValueError as ex:
        print(f"ERROR: {ex}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

