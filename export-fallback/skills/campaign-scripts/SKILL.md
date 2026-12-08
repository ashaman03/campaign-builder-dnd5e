---
name: campaign-scripts
description: Packed source of the Campaign Builder scripts, part 1 of 14. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 1 of 14)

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

<!-- FILE: scripts/unpack_skill.py sha256=dc6bf514076de5f78286379b7e5589cefc38742d0907c64007ed644918daff40 -->
~~~~~~python
#!/usr/bin/env python3
"""Q2 fallback unpacker: rebuild the campaign scripts from the campaign-scripts skill text.
Each file in the skill is a block:  <!-- FILE: path sha256=HEX -->  followed by a six-tilde fenced body.

  python3 unpack_skill.py SKILL.md [SKILL_PART2.md ...] --dest ~/campaign-builder
Refuses to write if any sha256 does not match. Never overwrites a file whose content differs unless --force.
"""
import argparse
import hashlib
import re
import sys
from pathlib import Path

FENCE = "~" * 6  # built, not written literally, so this file can be packed inside the fence
BLOCK = re.compile(r"<!-- FILE: (\S+) sha256=([0-9a-f]{64}) -->\n" + FENCE + r"[a-z]*\n(.*?)\n" + FENCE + r"\n", re.S)


def unpack(texts, dest, force=False):
    dest = Path(dest).expanduser()
    files = []
    for t in texts:
        files += BLOCK.findall(t)
    if not files:
        raise SystemExit("ERROR: no FILE blocks found")
    for rel, sha, body in files:
        data = body + "\n"
        if hashlib.sha256(data.encode("utf-8")).hexdigest() != sha:
            raise SystemExit(f"ERROR: checksum mismatch for {rel}; the skill text was altered")
        if ".." in Path(rel).parts or Path(rel).is_absolute():
            raise SystemExit(f"ERROR: unsafe path {rel}")
    written = []
    for rel, sha, body in files:
        p = dest / rel
        data = body + "\n"
        if p.exists() and p.read_text(encoding="utf-8") != data and not force:
            raise SystemExit(f"ERROR: {p} exists with different content (use --force after checking)")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(data, encoding="utf-8")
        if rel.endswith(".py"):
            p.chmod(0o755)
        written.append(str(p))
    return written


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("skill_files", nargs="+"); ap.add_argument("--dest", required=True); ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    w = unpack([Path(f).read_text(encoding="utf-8") for f in a.skill_files], a.dest, a.force)
    print(f"unpacked {len(w)} files into {a.dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

<!-- FILE: scripts/bootstrap.py sha256=ff462317ccb1d429938fa58b7ca3c2aa7794802c46f66d5c2b6870efb5ff7a44 -->
~~~~~~python
#!/usr/bin/env python3
"""Builder first-run helper.

  bootstrap.py check     python, scripts present, supplies verify
Exit 0 = ok, 1 = a problem (printed). Never creates anything outside the home.
There is no watchdog routine (removed 2026-12-05); this script does not print or install one.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import cb_home  # noqa: E402
from supplies import verify  # noqa: E402

REQUIRED = ["cb_common.py", "dice.py", "campaign.py", "handoff.py", "lifecycle.py", "watchdog.py", "interview.py", "peek.py",
            "plan_cards.py", "qa_run.py", "spawn_dm.py", "lookup.py", "traveltime.py", "name_check.py", "pronouns.py", "supplies.py",
            "combat_mode.py", "hook_check.py", "qa_harness.py", "reply_check.py", "lore_export.py", "lore_import.py", "foreign_import.py",
            "rules_profile.py", "idea.py", "new_campaign.py", "card_check.py", "usage_guard.py"]


def check(home):
    problems = []
    if sys.version_info < (3, 9):
        problems.append(f"Python {sys.version_info.major}.{sys.version_info.minor} is too old (need 3.9+)")
    for s in REQUIRED:
        if not (home / "scripts" / s).is_file():
            problems.append(f"missing script {s}")
    problems += verify(home) if (home / "supplies" / "manifest.json").is_file() else ["missing supplies/manifest.json"]
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--home")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    a = ap.parse_args(argv)
    home = Path(a.home).resolve() if a.home else cb_home()
    if a.cmd == "check":
        problems = check(home)
        print(json.dumps({"ok": not problems, "home": str(home), "problems": problems}, indent=2))
        return 1 if problems else 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

<!-- FILE: scripts/campaign.py sha256=1dc167b796e083a5c06fecb0cc11a4a5467bdf918c4ce363a1630263c451e278 -->
~~~~~~python
#!/usr/bin/env python3
"""Campaign state store. The ONLY way state changes. Atomic writes, a change log line per change,
and check-state after every change. Counts and facts come from here, never from memory.

Party/shared:  init, status, session --brief, check-state, snapshot
Characters:    hp, use-item, item-add, item-remove, slot, feature [--restore], condition, gold, rest, levelup
Party:         gold shared 2gp5sp --spend (gp/sp/cp, exact; plain number = gp), supply, mount-add, mount-remove,
               loose-gear-drop (item-add of a loose item takes it off the loose list by itself;
               item-remove drops an equipment row at qty 0)
World:         clock, travel-start, travel-progress, move, npc-add, npc-meet, npc-update, thread-add, thread-close
Card notes:    note <kind> TEXT   (kinds: decision, ruling, dm_error, deviation, do_not_invent, tone, sealed_seen)
"""
import argparse
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import (append_jsonl, atomic_write_json, campaign_root, ensure_layout, now_iso,  # noqa: E402
                       paths, read_json, read_jsonl, sha256_file, sha256_text)

NOTE_KINDS = {
    "decision": "player_decisions", "ruling": "rulings", "dm_error": "dm_errors_corrected",
    "deviation": "deviations_from_card", "do_not_invent": "do_not_invent", "tone": "tone_notes",
    "sealed_seen": "sealed_in_play",
}
COIN_RE = __import__("re").compile(r"(\d+)\s*(gp|sp|cp)", __import__("re").I)
COIN_CP = {"gp": 100, "sp": 10, "cp": 1}


def parse_coin(text):
    """'2gp5sp' -> 250 (copper). A plain integer means gp. Never rounds: 2 gp 5 sp is exactly 250 cp."""
    s = str(text).strip().lstrip("+-")
    if s.isdigit():
        return int(s) * 100
    hits = COIN_RE.findall(s)
    if not hits or COIN_RE.sub("", s).replace(",", "").strip():
        raise SystemExit(f"ERROR: cannot read amount '{text}'. Use e.g. 3gp, 5sp, 2gp5sp, or a whole number of gp")
    return sum(int(n) * COIN_CP[u.lower()] for n, u in hits)


def coin_total_cp(d):
    return d.get("gold", 0) * 100 + d.get("sp", 0) * 10 + d.get("cp", 0)


def set_coin_total(d, cp):
    d["gold"], rest = divmod(cp, 100)
    sp, c = divmod(rest, 10)
    for k, v in (("sp", sp), ("cp", c)):
        if v:
            d[k] = v
        else:
            d.pop(k, None)


def coin_label(d):
    out = f"{d.get('gold', 0)} gp"
    if d.get("sp"):
        out += f" {d['sp']} sp"
    if d.get("cp"):
        out += f" {d['cp']} cp"
    return out


PRONOUN_GENDER = {"he/him": "male", "she/her": "female", "they/them": "nonbinary"}


def time_label(hour):
    h = hour % 24
    if 5 <= h < 7:
        return "dawn"
    if 7 <= h < 11:
        return "morning"
    if 11 <= h < 14:
        return "midday"
    if 14 <= h < 17:
        return "afternoon"
    if 17 <= h < 20:
        return "dusk"
    return "night"


class Store:
    def __init__(self, root):
        self.root = Path(root)
        self.p = paths(root)

    # ---------- io ----------
    def load(self):
        s = read_json(self.p["state"])
        if s is None:
            raise SystemExit("ERROR: no state.json; run init first")
        return s

    def notes(self):
        return read_json(self.p["notes"], None) or empty_notes()

    def save(self, state, op, args, before_sha):
        problems = check_state(state, self.npcs())
        if problems:
            raise SystemExit("ERROR: change refused, state would be invalid:\n  " + "\n  ".join(problems))
        prev_clock = self.load()["location"]["clock_hours"] if self.p["state"].exists() else None
        if prev_clock is not None and state["location"]["clock_hours"] < prev_clock:
            raise SystemExit("ERROR: change refused, the clock never moves backward")
        atomic_write_json(self.p["state"], state)
        append_jsonl(self.p["state_log"], {"at": now_iso(self.root), "op": op, "args": args,
                                           "before": before_sha, "after": sha256_file(self.p["state"])})

    def npcs(self):
        return read_json(self.p["npc_shared"], {"npcs": []})["npcs"]

    def char(self, state, cid):
        for c in state["party"]:
            if c["id"] == cid.lower():
                return c
        raise SystemExit(f"ERROR: no character '{cid}'. Party: {', '.join(c['id'] for c in state['party'])}")


def empty_notes():
    return {"player_decisions": [], "rulings": [], "dm_errors_corrected": [], "deviations_from_card": [],
            "do_not_invent": [], "tone_notes": "", "sealed_in_play": []}


def check_state(state, npcs=None):
    """Invariants. Returns a list of problems (empty = OK)."""
    out = []
    for c in state.get("party", []):
        n = c.get("name", c.get("id"))
        hp = c.get("hp", {})
        if not (0 <= hp.get("cur", -1) <= hp.get("max", -1)):
            out.append(f"{n}: HP {hp.get('cur')}/{hp.get('max')} out of range")
        if hp.get("temp", 0) < 0:
            out.append(f"{n}: negative temp HP")
        if is_dead(c) and hp.get("cur", 0) > 0:
            out.append(f"{n}: dead but HP {hp.get('cur')}/{hp.get('max')} (the dead stay at 0 HP)")
        if c.get("pronouns") not in PRONOUN_GENDER:
            out.append(f"{n}: pronouns missing or unknown ({c.get('pronouns')})")
        for lvl, s in (c.get("spell_slots") or {}).items():
            if not (0 <= s.get("used", -1) <= s.get("max", -1)):
                out.append(f"{n}: level {lvl} slots used {s.get('used')}/{s.get('max')}")
        for f in c.get("limited_use", []):
            if not (0 <= f.get("uses", -1) <= f.get("max", -1)):
                out.append(f"{n}: {f.get('name')} uses {f.get('uses')}/{f.get('max')}")
        for it in c.get("single_use_items", []):
            ch = it.get("charges", -1)
            if ch < 0 or ch > it.get("max", 0):
                out.append(f"{n}: {it.get('name')} charges {ch}/{it.get('max')}")
            if (ch == 0) != bool(it.get("expended", False)):
                out.append(f"{n}: {it.get('name')} has {ch} charges but expended={it.get('expended', False)}")
        allowed = c.get("spell_list")
        if allowed is not None:
            bad = [s for s in c.get("prepared_spells", []) if s not in allowed]
            if bad:
                out.append(f"{n}: prepared spells not on this sheet's list: {', '.join(bad)}")
        if c.get("gold", 0) < 0 or c.get("sp", 0) < 0 or c.get("cp", 0) < 0:
            out.append(f"{n}: negative gold")
        if c.get("sp", 0) > 9 or c.get("cp", 0) > 9:
            out.append(f"{n}: sp/cp must be normalised (0-9)")
        for eq in c.get("equipment", []):
            if eq.get("qty", 0) < 0:
                out.append(f"{n}: negative quantity of {eq.get('name')}")
            if eq.get("qty", 0) == 0:
                out.append(f"{n}: {eq.get('name')} is at qty 0 (drop the row with item-remove)")
    ps = state.get("party_shared", {})
    if ps.get("gold", 0) < 0 or ps.get("sp", 0) < 0 or ps.get("cp", 0) < 0:
        out.append("shared gold negative")
    if ps.get("sp", 0) > 9 or ps.get("cp", 0) > 9:
        out.append("shared sp/cp must be normalised (0-9)")
    for k, v in (ps.get("supplies") or {}).items():
        if v < 0:
            out.append(f"shared supply {k} negative")
    loc = state.get("location", {})
    if loc.get("day", 0) < 1:
        out.append("day must be >= 1")
    tp = loc.get("travel_position")
    if tp and not (0 <= tp.get("hours_elapsed", -1) <= tp.get("hours_total", -1)):
        out.append("travel position hours out of range")
    for npc in npcs or []:
        g = PRONOUN_GENDER.get(npc.get("pronouns"))
        if g is None:
            out.append(f"NPC {npc.get('id')} {npc.get('name')}: no pronouns on file")
        elif npc.get("gender") and npc["gender"] != g and npc["gender"] != "nonbinary":
            out.append(f"NPC {npc.get('id')} {npc.get('name')}: gender {npc['gender']} vs pronouns {npc['pronouns']}")
    return out



def is_dead(c):
    return any(str(x).strip().lower() == "dead" for x in c.get("conditions", []))

def status_block(state):
    loc = state["location"]
    head = f"Day {loc['day']} · {time_label(loc['hour'])} · {loc['place']}"
    tp = loc.get("travel_position")
    if tp:
        left = tp["hours_total"] - tp["hours_elapsed"]
        dest = tp["route"].split("->")[-1].strip()
        head += f" (heading: {dest}, {left:g} h {_mode_word(tp['mode'])})"
    hp = " · ".join(f"{c['name']} {c['hp']['cur']}/{c['hp']['max']}" + (" (dead)" if is_dead(c) else "") for c in state["party"])
    gold = coin_label(state["party_shared"])
    names = ", ".join(c["name"] + (" (dead)" if is_dead(c) else "") for c in state["party"])
    extras = [f"{m['name']} the {m['type']}" for m in state["party_shared"].get("mounts", [])]
    party = f"Party: {names}" + (f" (+ {', '.join(extras)})" if extras else "")
    return f"{head}\n{hp} · {gold}\n{party}"


def _mode_word(mode):
    return {"foot": "on foot", "horse": "by horse", "cart": "by cart"}.get(mode, mode)


def advance_clock(state, hours):
    if hours < 0:
        raise SystemExit("ERROR: the clock never moves backward")
    loc = state["location"]
    loc["clock_hours"] += hours
    total = loc["hour"] + hours
    loc["day"] += int(total // 24)
    loc["hour"] = total % 24
    loc["time"] = time_label(loc["hour"])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init"); i.add_argument("--party", required=True); i.add_argument("--campaign-id", required=True)
    i.add_argument("--region", default=""); i.add_argument("--place", default=""); i.add_argument("--day", type=int, default=1)
    i.add_argument("--hour", type=float, default=8)
    sub.add_parser("status")
    se = sub.add_parser("session"); se.add_argument("--brief", action="store_true")
    sub.add_parser("check-state")
    sn = sub.add_parser("snapshot"); sn.add_argument("label")
    g = sub.add_parser("get"); g.add_argument("what", help="char id, 'shared', 'location', 'npcs', or 'lore' (a campaign set in an earlier campaign's world)")
    g.add_argument("section", nargs="?", help="lore only: setting, places, npcs, factions, history, items, old_hooks, legend, canon_facts, names, gap, ride_time_chart")
    h = sub.add_parser("hp"); h.add_argument("char"); h.add_argument("delta", type=int); h.add_argument("--temp", action="store_true")
    u = sub.add_parser("use-item"); u.add_argument("char"); u.add_argument("item")
    ia = sub.add_parser("item-add"); ia.add_argument("char"); ia.add_argument("item"); ia.add_argument("--charges", type=int)
    ia.add_argument("--qty", type=int, default=1); ia.add_argument("--consumed-when", default="used")
    ir = sub.add_parser("item-remove"); ir.add_argument("char"); ir.add_argument("item"); ir.add_argument("--qty", type=int, default=1)
    sl = sub.add_parser("slot"); sl.add_argument("char"); sl.add_argument("level"); sl.add_argument("--restore", action="store_true")
    fe = sub.add_parser("feature"); fe.add_argument("char"); fe.add_argument("name"); fe.add_argument("--restore", action="store_true")
    co = sub.add_parser("condition"); co.add_argument("char"); co.add_argument("action", choices=["add", "remove"]); co.add_argument("cond")
    go = sub.add_parser("gold"); go.add_argument("who", help="'shared' or a character id")
    go.add_argument("amount", help="3, 3gp, 5sp, 2gp5sp (a plain number is gp; negative numbers also work)")
    go.add_argument("--spend", action="store_true", help="subtract the amount (use this with gp/sp/cp amounts)")
    mad = sub.add_parser("mount-add"); mad.add_argument("name"); mad.add_argument("type"); mad.add_argument("--carrying", default="")
    mrm = sub.add_parser("mount-remove"); mrm.add_argument("name"); mrm.add_argument("--reason", required=True)
    lgd = sub.add_parser("loose-gear-drop"); lgd.add_argument("item"); lgd.add_argument("--reason", required=True)
    sp = sub.add_parser("supply"); sp.add_argument("name"); sp.add_argument("delta", type=int)
    re_ = sub.add_parser("rest"); re_.add_argument("kind", choices=["short", "long"])
    lv = sub.add_parser("levelup"); lv.add_argument("char"); lv.add_argument("--class-label", required=True)
    lv.add_argument("--hp-max-add", type=int, required=True); lv.add_argument("--slots", default="{}")
    lv.add_argument("--add-spells", default="")
    cl = sub.add_parser("clock"); cl.add_argument("hours", type=float)
    ts = sub.add_parser("travel-start"); ts.add_argument("dest"); ts.add_argument("--hours", type=float, required=True)
    ts.add_argument("--mode", choices=["foot", "horse", "cart"], required=True)
    tpp = sub.add_parser("travel-progress"); tpp.add_argument("hours", type=float)
    mv = sub.add_parser("move"); mv.add_argument("place"); mv.add_argument("--region")
    na = sub.add_parser("npc-add"); na.add_argument("id"); na.add_argument("name"); na.add_argument("--pronouns", required=True)
    na.add_argument("--role", required=True); na.add_argument("--stat-ref", default="commoner"); na.add_argument("--location", default="")
    nm = sub.add_parser("npc-meet"); nm.add_argument("id")
    nu = sub.add_parser("npc-update"); nu.add_argument("id"); nu.add_argument("--stance"); nu.add_argument("--location")
    nu.add_argument("--alive", choices=["true", "false"])
    ta = sub.add_parser("thread-add"); ta.add_argument("id"); ta.add_argument("text"); ta.add_argument("--type", default="side")
    ta.add_argument("--due-day", type=int)
    tc = sub.add_parser("thread-close"); tc.add_argument("id")
    no = sub.add_parser("note"); no.add_argument("kind", choices=sorted(NOTE_KINDS)); no.add_argument("text")
    no.add_argument("--remedy", default=""); no.add_argument("--ref", default="")
    sub.add_parser("notes-reset")
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    st = Store(root)
    P = st.p

    if a.cmd == "init":
        ensure_layout(root)
        if P["state"].exists():
            raise SystemExit("ERROR: state.json exists; refusing to overwrite (archive it first)")
        party = read_json(a.party)
        state = {
            "schema_version": 1, "campaign_id": a.campaign_id,
            "party": party["party"], "party_shared": party.get("party_shared", {"gold": 0}),
            "location": {"region": a.region, "place": a.place, "day": a.day, "hour": a.hour,
                         "time": time_label(a.hour), "clock_hours": 0, "travel_position": None},
            "open_threads": [], "npcs_met": [],
        }
        problems = check_state(state)
        if problems:
            raise SystemExit("ERROR: party invalid:\n  " + "\n  ".join(problems))
        atomic_write_json(P["state"], state)
        atomic_write_json(P["notes"], empty_notes())
        append_jsonl(P["state_log"], {"at": now_iso(root), "op": "init", "args": vars(a) | {"root": str(root)},
                                      "before": None, "after": sha256_file(P["state"])})
        print(status_block(state))
        return 0

    if a.cmd == "status":
        print(status_block(st.load())); return 0
    if a.cmd == "session":
        s = st.load()
        print(status_block(s))
        for t in s["open_threads"]:
            due = f" (due Day {t['due_day']})" if t.get("due_day") else ""
            print(f"- [{t['type']}] {t['id']}: {t['text']}{due}")
        if not a.brief:
            print(json.dumps(st.notes(), indent=2))
        return 0
    if a.cmd == "check-state":
        problems = check_state(st.load(), st.npcs())
        log = read_jsonl(P["state_log"])
        if log and log[-1]["after"] != sha256_file(P["state"]):
            problems.append("state.json changed outside campaign.py (hash differs from last log line)")
        if problems:
            print("PROBLEMS:\n  " + "\n  ".join(problems)); return 1
        print("check-state OK"); return 0
    if a.cmd == "snapshot":
        s = st.load()
        dst = P["archive"] / f"state_{a.label}.json"
        atomic_write_json(dst, s); print(f"snapshot {dst}"); return 0
    if a.cmd == "get":
        s = st.load()
        if a.what == "shared":
            print(json.dumps(s["party_shared"], indent=2))
        elif a.what == "location":
            print(json.dumps(s["location"], indent=2))
        elif a.what == "npcs":
            print(json.dumps(st.npcs(), indent=2))
        elif a.what == "lore":
            lore = read_json(P["shared"] / "lore.json")
            if lore is None:
                raise SystemExit("ERROR: this campaign has no earlier-world lore (shared/lore.json). Only the player-visible lore is ever here.")
            if not a.section:
                print(json.dumps({"sections": sorted(k for k in lore if k not in ("schema", "layer")), "gap": lore.get("gap")}, indent=2, ensure_ascii=False))
            elif a.section not in lore:
                raise SystemExit(f"ERROR: no lore section {a.section!r}; run `get lore` for the list")
            else:
                print(json.dumps(lore[a.section], indent=2, ensure_ascii=False))
        else:
            print(json.dumps(st.char(s, a.what), indent=2))
        return 0

    if a.cmd == "notes-reset":
        atomic_write_json(P["notes"], empty_notes()); print("card notes reset"); return 0
    if a.cmd == "note":
        n = st.notes(); key = NOTE_KINDS[a.kind]
        if key == "tone_notes":
            n[key] = (n[key] + " " + a.text).strip()
        elif key == "sealed_in_play":
            if a.text not in n[key]:
                n[key].append(a.text)
        elif key == "dm_errors_corrected":
            n[key].append({"text": a.text, "remedy": a.remedy or "corrected, one-line note to player"})
        elif key in ("player_decisions",):
            n[key].append({"text": a.text, "ref": a.ref})
        elif key == "rulings":
            rid = f"R-{len(n[key]) + 1:02d}"
            n[key].append({"id": rid, "text": a.text, "ref": a.ref})
            with P["rulings"].open("a", encoding="utf-8") as f:
                f.write(f"- {rid}: {a.text} ({a.ref or 'no ref'})\n")
        else:
            n[key].append(a.text)
        atomic_write_json(P["notes"], n); print(f"noted {a.kind}"); return 0

    # ---- mutations ----
    s = st.load(); before = sha256_file(P["state"]); new = copy.deepcopy(s); msg = ""
    massive = None
    npcs_changed = None
    if a.cmd == "hp":
        c = st.char(new, a.char)
        if a.temp:
            c["hp"]["temp"] = max(0, a.delta)
        else:
            d = a.delta
            if d < 0 and c["hp"].get("temp", 0):
                absorb = min(c["hp"]["temp"], -d); c["hp"]["temp"] -= absorb; d += absorb
            was = c["hp"]["cur"]
            c["hp"]["cur"] = max(0, min(c["hp"]["max"], c["hp"]["cur"] + d))
            if d < 0 and c["hp"]["cur"] == 0 and not is_dead(c):
                # 5e 2014 massive damage: damage left over after reaching 0 HP >= hit point maximum = instant death
                leftover = -d - was if was > 0 else -d
                if leftover >= c["hp"]["max"]:
                    c.setdefault("conditions", []).append("dead")
                    massive = leftover
        msg = f"{c['name']} HP {c['hp']['cur']}/{c['hp']['max']}" + (" (0 HP: death saves)" if c["hp"]["cur"] == 0 and not is_dead(c) else "")
        if is_dead(c):
            msg += f" (DEAD{': massive damage, ' + str(massive) + ' left over >= max HP ' + str(c['hp']['max']) if massive is not None else ''})"
    elif a.cmd == "use-item":
        c = st.char(new, a.char)
        it = next((x for x in c["single_use_items"] if x["name"].lower() == a.item.lower()), None)
        if it is None:
            raise SystemExit(f"ERROR: {c['name']} has no single-use item '{a.item}'")
        if it.get("expended") or it["charges"] <= 0:
            raise SystemExit(f"ERROR: {it['name']} is already expended")
        it["charges"] -= 1
        it["expended"] = it["charges"] == 0
        msg = f"{c['name']} used {it['name']}: {it['charges']}/{it['max']} left" + (" (expended)" if it["expended"] else "")
    elif a.cmd == "item-add":
        c = st.char(new, a.char)
        # gear that came off a dead or sold mount is "loose": handing it to a character takes it off the loose list
        loose = new["party_shared"].get("loose_gear") or []
        taken = 0
        if a.qty > 0:
            for _ in range(a.qty):
                hit = next((i for i, g in enumerate(loose) if g.strip().lower() == a.item.strip().lower()), None)
                if hit is None:
                    break
                loose.pop(hit); taken += 1
        if "loose_gear" in new["party_shared"]:
            new["party_shared"]["loose_gear"] = loose
        if a.charges is not None:
            c["single_use_items"].append({"name": a.item, "charges": a.charges, "max": a.charges,
                                          "consumed_when": a.consumed_when, "expended": a.charges == 0})
            msg = f"{c['name']} gained {a.item}"
        else:
            eq = next((x for x in c["equipment"] if x["name"].lower() == a.item.lower()), None)
            if a.qty == 0:
                if eq is None:
                    raise SystemExit(f"ERROR: {c['name']} has no '{a.item}'")
                c["equipment"].remove(eq)
                msg = f"{c['name']} dropped {eq['name']} (qty 0)"
            elif eq:
                if eq["qty"] + a.qty < 0:
                    raise SystemExit(f"ERROR: {c['name']} has only {eq['qty']} {eq['name']}")
                eq["qty"] += a.qty
                if eq["qty"] == 0:
                    c["equipment"].remove(eq)
                    msg = f"{c['name']} dropped {eq['name']} (qty 0)"
                else:
                    msg = f"{c['name']} gained {a.item}"
            else:
                if a.qty < 0:
                    raise SystemExit(f"ERROR: {c['name']} has no '{a.item}'")
                c["equipment"].append({"name": a.item, "qty": a.qty})
                msg = f"{c['name']} gained {a.item}"
        if taken:
            msg += f" (taken off the loose gear: {taken})"
    elif a.cmd == "item-remove":
        c = st.char(new, a.char)
        if a.qty < 1:
            raise SystemExit("ERROR: --qty must be at least 1")
        eq = next((x for x in c["equipment"] if x["name"].lower() == a.item.lower()), None)
        if eq is None:
            raise SystemExit(f"ERROR: {c['name']} has no '{a.item}'")
        if eq["qty"] < a.qty:
            raise SystemExit(f"ERROR: {c['name']} has only {eq['qty']} {eq['name']}")
        eq["qty"] -= a.qty
        left = eq["qty"]
        if eq["qty"] == 0:
            c["equipment"].remove(eq)
        msg = f"{c['name']} lost {a.qty} {eq['name'] if left else a.item}" + (" (none left)" if left == 0 else f" ({left} left)")
    elif a.cmd == "slot":
        c = st.char(new, a.char)
        sl = (c.get("spell_slots") or {}).get(str(a.level))
        if sl is None:
            raise SystemExit(f"ERROR: {c['name']} has no level {a.level} slots")
        if a.restore:
            sl["used"] = max(0, sl["used"] - 1)
        else:
            if sl["used"] >= sl["max"]:
                raise SystemExit(f"ERROR: {c['name']} has no level {a.level} slots left")
            sl["used"] += 1
        msg = f"{c['name']} level {a.level} slots {sl['max'] - sl['used']}/{sl['max']} left"
    elif a.cmd == "feature":
        c = st.char(new, a.char)
        f = next((x for x in c["limited_use"] if x["name"].lower() == a.name.lower()), None)
        if f is None:
            raise SystemExit(f"ERROR: {c['name']} has no feature '{a.name}'")
        if a.restore:
            f["uses"] = min(f["max"], f["uses"] + 1)
        else:
            if f["uses"] <= 0:
                raise SystemExit(f"ERROR: {f['name']} has no uses left")
            f["uses"] -= 1
        msg = f"{c['name']} {f['name']} {f['uses']}/{f['max']}" + (" (restored)" if a.restore else "")
    elif a.cmd == "condition":
        c = st.char(new, a.char)
        if a.action == "add" and a.cond not in c["conditions"]:
            c["conditions"].append(a.cond)
        elif a.action == "remove" and a.cond in c["conditions"]:
            c["conditions"].remove(a.cond)
        msg = f"{c['name']} conditions: {', '.join(c['conditions']) or 'none'}"
    elif a.cmd == "gold":
        tgt = new["party_shared"] if a.who == "shared" else st.char(new, a.who)
        neg = a.amount.strip().startswith("-") or bool(a.spend)
        delta = parse_coin(a.amount) * (-1 if neg else 1)
        total = coin_total_cp(tgt) + delta
        if total < 0:
            raise SystemExit(f"ERROR: not enough gold (has {coin_label(tgt)})")
        set_coin_total(tgt, total); msg = f"gold {a.who}: {coin_label(tgt)}"
    elif a.cmd == "mount-add":
        new["party_shared"].setdefault("mounts", []).append(
            {"name": a.name, "type": a.type, "carrying": [x.strip() for x in a.carrying.split(",") if x.strip()]})
        msg = f"{a.name} the {a.type} joined the party"
    elif a.cmd == "mount-remove":
        ms = new["party_shared"].get("mounts", [])
        m = next((x for x in ms if x["name"].lower() == a.name.lower()), None)
        if m is None:
            raise SystemExit(f"ERROR: no mount named '{a.name}'. Mounts: {', '.join(x['name'] for x in ms) or 'none'}")
        ms.remove(m)
        if m.get("carrying"):
            new["party_shared"].setdefault("loose_gear", []).extend(m["carrying"])
        new["party_shared"].setdefault("mount_history", []).append({"name": m["name"], "type": m["type"], "gone": a.reason})
        msg = (f"{m['name']} the {m['type']} is gone ({a.reason}); gear now loose: "
               f"{', '.join(m.get('carrying') or []) or 'none'}. Hand it to characters with item-add")
    elif a.cmd == "loose-gear-drop":
        loose = new["party_shared"].get("loose_gear") or []
        hit = next((i for i, g in enumerate(loose) if g.strip().lower() == a.item.strip().lower()), None)
        if hit is None:
            raise SystemExit(f"ERROR: no loose gear named '{a.item}'. Loose gear: {', '.join(loose) or 'none'}")
        gone = loose.pop(hit)
        new["party_shared"]["loose_gear"] = loose
        new["party_shared"].setdefault("gear_history", []).append({"item": gone, "gone": a.reason})
        msg = f"{gone} left the party's loose gear ({a.reason})"
    elif a.cmd == "supply":
        sup = new["party_shared"].setdefault("supplies", {})
        if sup.get(a.name, 0) + a.delta < 0:
            raise SystemExit(f"ERROR: not enough {a.name}")
        sup[a.name] = sup.get(a.name, 0) + a.delta; msg = f"{a.name}: {sup[a.name]}"
    elif a.cmd == "rest":
        dead_skipped = []
        for c in new["party"]:
            if is_dead(c):
                dead_skipped.append(c["name"])  # the dead do not heal or recover on a rest
                continue
            for f in c["limited_use"]:
                if f["recharge"] == "short" or a.kind == "long":
                    f["uses"] = f["max"]
            if a.kind == "long":
                c["hp"]["cur"] = c["hp"]["max"]; c["hp"]["temp"] = 0
                for sl in (c.get("spell_slots") or {}).values():
                    sl["used"] = 0
                c["conditions"] = [x for x in c["conditions"] if not x.startswith("exhaustion:")] + \
                    [f"exhaustion:{int(x.split(':')[1]) - 1}" for x in c["conditions"]
                     if x.startswith("exhaustion:") and int(x.split(":")[1]) > 1]
        advance_clock(new, 8 if a.kind == "long" else 1)
        msg = f"{a.kind} rest done" + (f" (dead, unchanged: {', '.join(dead_skipped)})" if dead_skipped else "")
    elif a.cmd == "levelup":
        c = st.char(new, a.char)
        c["class"] = a.class_label; c["hp"]["max"] += a.hp_max_add; c["hp"]["cur"] += a.hp_max_add
        for lvl, mx in json.loads(a.slots).items():
            slot = c.setdefault("spell_slots", {}).setdefault(str(lvl), {"used": 0, "max": 0}); slot["max"] = mx
        for sp_ in [x.strip() for x in a.add_spells.split(",") if x.strip()]:
            if c.get("spell_list") is not None and sp_ not in c["spell_list"]:
                c["spell_list"].append(sp_)
        msg = f"{c['name']} is now {c['class']} (HP max {c['hp']['max']})"
    elif a.cmd == "clock":
        advance_clock(new, a.hours); msg = f"Day {new['location']['day']} {new['location']['time']}"
    elif a.cmd == "travel-start":
        loc = new["location"]
        loc["travel_position"] = {"route": f"{loc['place']} -> {a.dest}", "leg": 1, "hours_elapsed": 0,
                                  "hours_total": a.hours, "mode": a.mode}
        msg = f"set out for {a.dest}: {a.hours:g} h {_mode_word(a.mode)}"
    elif a.cmd == "travel-progress":
        loc = new["location"]; tp = loc.get("travel_position")
        if not tp:
            raise SystemExit("ERROR: not travelling")
        step = min(a.hours, tp["hours_total"] - tp["hours_elapsed"])
        tp["hours_elapsed"] += step; advance_clock(new, step)
        if tp["hours_elapsed"] >= tp["hours_total"]:
            loc["place"] = tp["route"].split("->")[-1].strip(); loc["travel_position"] = None
            msg = f"arrived at {loc['place']}"
        else:
            msg = f"{tp['hours_total'] - tp['hours_elapsed']:g} h to go"
    elif a.cmd == "move":
        new["location"]["place"] = a.place
        if a.region:
            new["location"]["region"] = a.region
        msg = f"now at {a.place}"
    elif a.cmd in ("npc-add", "npc-meet", "npc-update"):
        reg = read_json(P["npc_shared"], {"npcs": []})
        if a.cmd == "npc-add":
            from name_check import check_name  # noqa
            problems = check_name(a.name, [n["name"] for n in reg["npcs"]] + [c["name"] for c in new["party"]])
            if problems:
                raise SystemExit("ERROR: name refused: " + "; ".join(problems))
            if any(n["id"] == a.id for n in reg["npcs"]):
                raise SystemExit(f"ERROR: {a.id} already registered")
            reg["npcs"].append({"id": a.id, "name": a.name, "gender": PRONOUN_GENDER.get(a.pronouns), "pronouns": a.pronouns,
                                "role": a.role, "stat_ref": a.stat_ref, "location": a.location, "alive": True, "stance": ""})
            npcs_changed = reg; msg = f"registered {a.id} {a.name} ({a.pronouns})"
        else:
            npc = next((n for n in reg["npcs"] if n["id"] == a.id), None)
            if npc is None:
                raise SystemExit(f"ERROR: {a.id} is not in the registry; register before narrating")
            if a.cmd == "npc-update":
                if a.stance is not None:
                    npc["stance"] = a.stance
                if a.location is not None:
                    npc["location"] = a.location
                if a.alive is not None:
                    npc["alive"] = a.alive == "true"
                npcs_changed = reg
            met = next((m for m in new["npcs_met"] if m["id"] == a.id), None)
            if met is None:
                met = {"id": a.id}; new["npcs_met"].append(met)
            for k in ("name", "gender", "pronouns", "role", "location", "stance", "alive", "stat_ref"):
                met[k] = npc.get(k)
            met["last_seen_day"] = new["location"]["day"]
            msg = f"{npc['name']} ({npc['pronouns']}), {npc['role']}, {'alive' if npc['alive'] else 'dead'}"
    elif a.cmd == "thread-add":
        new["open_threads"].append({"id": a.id, "type": a.type, "text": a.text, "due_day": a.due_day}); msg = f"thread {a.id} added"
    elif a.cmd == "thread-close":
        before_n = len(new["open_threads"])
        new["open_threads"] = [t for t in new["open_threads"] if t["id"] != a.id]
        if len(new["open_threads"]) == before_n:
            raise SystemExit(f"ERROR: no open thread {a.id}")
        msg = f"thread {a.id} closed"
    if npcs_changed is not None:
        problems = check_state(new, npcs_changed["npcs"])
        if problems:
            raise SystemExit("ERROR: " + "; ".join(problems))
        atomic_write_json(P["npc_shared"], npcs_changed)
    st.save(new, a.cmd, {k: v for k, v in vars(a).items() if k not in ("root", "cmd")}, before)
    print(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

