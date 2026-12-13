---
name: campaign-scripts-5
description: Packed source of the Campaign Builder scripts, part 5 of 20. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 5 of 20)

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

<!-- FILE: scripts/dice.py sha256=0296ebdc3032443bfcbc48d3f0221463c8a6396db67eac27d371d7977c41e419 -->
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
  dice.py void --ids R-0040,R-0041 --reason "DM error: wrong target"   (0.2.7) voids rolls after a retcon: the log is never edited;
        a hash-pinned line goes into shared/roll_voids.jsonl, and show/total/reply_check treat those ids as void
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


NON_ATTACK = re.compile(r"\b(save|saves|saving throw|check|initiative|death save|perception|stealth|athletics|acrobatics|insight|"
                        r"persuasion|deception|intimidation|investigation|medicine|survival|arcana|history|religion|nature|"
                        r"sleight|performance|animal handling|concentration|contest)\b", re.I)


def _not_an_attack(ref):
    """0.2.12 (easy B5): True when the referenced d20 roll was a saving throw or an ability check, not an attack."""
    if ref.get("auto_crit") or ref.get("crit_range") or ref.get("attack"):
        return False
    lab = ref.get("label", "")
    return bool(NON_ATTACK.search(lab)) and not re.search(r"\battack\b", lab, re.I)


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
        if is_crit(ref) and not _not_an_attack(ref):  # 0.2.12 (easy B5): a nat-20 save or check never doubles damage
            crit = True
            if re.search(r"\b(crit|critical|doubled|x2)\b", label or "", re.I):  # 0.2.8 m38: never double twice
                raise ValueError(f"{for_id} is a critical hit: write the normal damage dice (e.g. 1d8+3) and a plain label; "
                                 "dice.py doubles the dice itself. Do not double them by hand")
            orig_notation = notation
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
    if crit and for_id:
        entry["doubled_from"] = orig_notation  # 0.2.8 m38: shown as "doubled from NdX"; new field only on crit damage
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
        flags.append("AUTO-CRIT if it hits (paralysed or unconscious target within 5 ft)")  # 0.2.9 (hard N12)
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
    vd = voided(root, log)
    if attack_id in vd:
        raise ValueError(f"{attack_id} is void ({vd[attack_id]})")
    pieces = [e for e in entries if e.get("for") == attack_id and e["id"] not in vd]
    return atk, pieces, sum(e["total"] for e in pieces)


def voids_path(root, log=None):
    return _log_path(root, log).with_name("roll_voids.jsonl")


def voided(root, log=None):
    """{roll id: reason} for every voided roll (0.2.7, CB-DM-DEATH-AND-RETCON)."""
    out = {}
    for v in read_jsonl(voids_path(root, log)):
        for i in v.get("ids", []):
            out[i] = v.get("reason", "")
    return out


def void(root, ids, reason, log=None):
    if not (reason or "").strip():
        raise ValueError("--reason is required (what the DM got wrong)")
    entries = read_jsonl(_log_path(root, log))
    have = {e["id"]: e for e in entries}
    bad = [i for i in ids if i not in have]
    if bad:
        raise ValueError(f"not in the roll log: {', '.join(bad)}")
    already = voided(root, log)
    again = [i for i in ids if i in already]
    if again:
        raise ValueError(f"already void: {', '.join(again)}")
    rec = {"at": now_iso(root), "ids": ids, "reason": reason, "log_lines": len(entries), "last_hash": entries[-1]["hash"] if entries else None}
    append_jsonl(voids_path(root, log), rec)
    return rec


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
    vo = sub.add_parser("void"); vo.add_argument("--ids", required=True, help="comma-separated roll ids"); vo.add_argument("--reason", required=True)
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
            vd = voided(root, a.log)
            for e in read_jsonl(_log_path(root, a.log))[-a.n:]:
                print(fmt(e) + (f"  [VOID: {vd[e['id']]}]" if e["id"] in vd else ""))
        elif a.cmd == "void":
            ids = [x.strip() for x in a.ids.split(",") if x.strip()]
            void(root, ids, a.reason, a.log)
            print(f"VOID {', '.join(ids)}: {a.reason} (the roll log is unchanged; the void is logged in roll_voids.jsonl). "
                  "Re-roll what the corrected situation needs, with new ids")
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

<!-- FILE: scripts/difficulty.py sha256=74a60d00385f406fe8e2b71c6297336c904302445984b6c2c7eb644523f511d3 -->
~~~~~~python
#!/usr/bin/env python3
"""Fight difficulty (0.2.6, the owner 9:47 PM): the campaign's difficulty tier, settings.json "difficulty_tier".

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

Staged boss fights (0.2.7, the owner 2026-12-12 "lets add stages to boss fights to make it longer"): every set piece / boss fight
is written as stages in its fight line ("stages": [...]) when settings.json has "staged_bosses": true (all campaigns from 0.2.7).
  tier     stages   each stage's roster        whole fight (new foes + fresh pools, adjusted XP)
  easy     2        Easy, Medium or Hard       at least 1.0 x Hard, at most 1.2 x Deadly        (0.2.8 D1: was 0.75 x Deadly, Medium/Hard)
  normal   2        Hard or Deadly             at least 1.0 x Deadly, at most 1.4 x Deadly      (0.2.9 the owner: was 1.3-1.8)
  hard     3        Hard or Deadly             at least 1.6 x Deadly, at most 1.8 x Deadly      (0.2.9 the owner: floor was 1.4; stage 1 <= 1.0 x Deadly)
  brutal   3        Deadly (<= 1.3 x Deadly)   at least 1.9 x Deadly, at most 2.6 x Deadly
0.2.8 D11 (the owner): an AUTOMATIC boss power-up at each stage change when the party is smashing the boss (POWERUP_RULE, POWERUP_TABLE,
LOOT_UPGRADES below; campaign.py boss-stage applies it, campaign.py boss-loot reads the loot upgrade). A boost counts against the ceiling.
0.2.9 (the owner): smashing = party HP plus healing and spell slots used (no round test); no power-up on easy; boosts may go 20% over
the ceiling; a boss too thin on HP for the next stage heals up to that stage's minimum (a logged boost, counted the same way).
Each stage sits in the tier's set-piece band (the same band a single 0.2.6 set piece used), and the floor is well above one
set piece, so the staged boss is longer (the 0.2.7 simulations check this with dice.py).
A stage's roster = its new foes + foes carried over from earlier stages; no single stage ever passes 1.3 x Deadly. The whole-fight
ceiling stays under the DMG 2014 adventuring-day budget (about 3 x Deadly per day at levels 1-5), so a staged boss with no rest
between stages is still winnable. Staggered groups belong to the stage they arrive in (a regular fight may not stagger groups).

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
STAGES = {"easy": 2, "normal": 2, "hard": 3, "brutal": 3}
STAGE_BANDS = {"easy": ("easy", "medium", "hard"), "normal": ("hard", "deadly"), "hard": ("hard", "deadly"), "brutal": ("deadly",)}
LEGACY_TOTAL_CEILING = {"brutal": 2.6}  # 0.2.12: campaigns pinned before 0.2.12 keep the old brutal ceiling, so their written cards still revise
STAGE1_BANDS = {"brutal": ("hard", "deadly")}  # 0.2.12 (item 7): on brutal, stage 1 may be Hard (later stages stay Deadly), so a straight-in party
                                          # is not ground down before stage 2 (the fighter style won 22% of brutal days on 0.2.11)
TOTAL_CEILING = {"easy": 1.2, "normal": 1.4, "hard": 1.8, "brutal": 2.25}  # 0.2.9 (owner, decision 1): normal 1.4 (was 1.8); 0.2.12 (item 7): brutal 2.25 (was 2.6)  # x the Deadly threshold, whole staged fight
TOTAL_FLOOR = {"easy": ("hard", 1.0), "normal": ("deadly", 1.0), "hard": ("deadly", 1.6), "brutal": ("deadly", 1.9)}  # 0.2.9 (owner, decisions 8-9)  # (threshold, factor): the whole staged fight is at least this, well above one set piece, so it is longer
DESCRIBE = {
    "easy": "Easy fights (DMG Easy, some Medium); set pieces Medium or Hard",
    "normal": "Normal fights (DMG Medium or Hard); set pieces Hard or Deadly",
    "hard": "Hard fights (DMG Hard, some Medium); set pieces Deadly",
    "brutal": "Brutal fights (DMG Hard or Deadly); set pieces Deadly (stage 1 may be Hard), each stage never over 1.3x Deadly; always winnable. For experienced players",
}
STAGE1_MAX = {"hard": 1.0}  # 0.2.8 D2: on hard, stage 1 alone is at most this x the Deadly threshold (straight-in wipes in stage 1)
EASY_MAX_HARD_STAGES = 1  # 0.2.8 D1: on easy, at most one stage roster may sit in the Hard band (0.2.9: an error, was a note)
STAGE_WINDOW_MIN_HP_PER_LEVEL = 8  # 0.2.8 D3: a stage that ends on a boss HP trigger should give the party at least 8 x level HP to chew
                                   # through (L3: 24, L5: 40); below that, add fresh_hp or move the trigger (warning)
GUARD_CAP_PER_LEVEL = 8  # 0.2.12 (N-R4-4 / hard N1): the stage guard holds from the moment a stage starts to the end of its first full
                         # round, and throws away at most 8 x level damage per stage change (was 4: focus fire ended stage 1 in round 1)
GUARD_HP_PER_LEVEL = 4  # 0.2.9: guarded HP counted per stage change in the whole-fight XP (the expected loss; r4 sims lost 0-13 per change); that
                        # guarded HP is counted in the whole-fight XP (plan_cards.guard_xp), so the budget sees it
POWERUP_CEILING_ROOM = 0.20  # 0.2.9 (owner, decision 10): boosts (the HP-floor heal too) may go up to 20% over the tier's ceiling
POWERUP_OFF_TIERS = {"easy"}  # 0.2.9 (owner, decision 6): no automatic power-up (and no HP-floor heal) on easy
CRIT_WARN = True  # 0.2.8 D1: validate warns when one foe's max crit (dice doubled + riders) >= the frailest PC's max HP

# ---------- 0.2.8 D11 (the owner 2026-12-12 1:06 PM): automatic boss power-up at stage transitions ----------
# Automatic, never a player or DM choice. At each stage change campaign.py boss-stage checks how the fight is going. If the party
# is smashing the boss (all three below), a boost is rolled on POWERUP_TABLE with dice.py (logged roll id). Otherwise the stage
# stays normal. Every boost is logged in state.json boss_fights[FIGHT].powerups and raises the end loot (LOOT_UPGRADES).
POWERUP_RULE = {  # 0.2.9 (owner, decision 5): party HP plus healing and spell slots used; the round test is gone
    "min_party_hp_pct": 60,   # living party HP now / living party FULL max HP (life drain counts as missing HP), at least this
    "no_pc_at_zero": True,    # no PC at 0 HP (dying or dead) right now
    "max_healing_pct": 25,    # HP healed during this fight (spells, potions, Hit Dice) at most this % of the party's full max HP
    "max_slots_used_pct": 50, # spell slot levels spent since the fight began at most this % of the slot levels the party had then
}
# xp_pct: what the boost is worth, as a share of the next stage's roster XP. It counts against the tier's whole-fight
# ceiling plus POWERUP_CEILING_ROOM (0.2.9: 20% over it): a boost that would pass that is not offered (none fit -> none).
POWERUP_TABLE = [
    {"id": "temp_hp", "text": "the boss gains temporary HP equal to a quarter of its HP maximum", "xp_pct": 0.15},
    {"id": "ac_2", "text": "the boss gains +2 AC until the fight ends", "xp_pct": 0.15},
    {"id": "resistance", "text": "the boss gains resistance to the damage type the party has dealt most (DM states it in narration)", "xp_pct": 0.10},
    {"id": "extra_action", "text": "the boss takes one extra action at the end of each round (one attack or a lair effect, never a second turn of spells)", "xp_pct": 0.25},
    {"id": "minion", "text": "one extra minion joins: the weakest foe type already on the stage roster (one more of it)", "xp_pct": 0.20},
    {"id": "heal", "text": "the boss regains HP equal to 2 x the party level + its CON modifier, once, at the stage change", "xp_pct": 0.10},
]
# Loot upgrade by the number of boosts that fired in the fight (applies on top of the card's written rewards).
LOOT_UPGRADES = [
    (0, "card rewards as written"),
    (1, "+50% coin and one extra consumable (a potion of healing, or a spell scroll of level 1)"),
    (2, "double coin and one uncommon magic item from the SRD (DM picks one that suits the party)"),
    (3, "double coin, one uncommon magic item, and one extra consumable for each boost past the second"),
]


def slot_levels(party, used=False):
    """Total spell slot levels the living party has (used=False: maximum; used=True: spent)."""
    out = 0
    for c in party:
        if any(str(x).strip().lower() == "dead" for x in c.get("conditions", [])):
            continue
        for lv, sl in (c.get("spell_slots") or {}).items():
            try:
                out += int(lv) * int(sl.get("used" if used else "max", 0))
            except (TypeError, ValueError):
                pass
    return out


def powerup_check(party, fight=None):
    """0.2.9: party = state.json party list; fight = the boss_fights record (its "start" snapshot and "healing" counter).
    Returns (smashing: bool, facts: dict). The dead count as at 0 HP. Smashing = party HP >= 60% of full max HP, nobody at 0,
    healing during the fight <= 25% of full max HP, and spell slot levels spent since the fight began <= 50% of what it had."""
    fight = fight or {}
    alive = [c for c in party if not any(str(x).strip().lower() == "dead" for x in c.get("conditions", []))]
    cur = sum(c["hp"]["cur"] for c in alive)
    mx = sum(c["hp"]["max"] + c["hp"].get("drained", 0) for c in alive) or 1  # 0.2.9 (hard N11): drained max HP counts as missing
    pct = round(100.0 * cur / mx, 1)
    down = [c["name"] for c in party if c["hp"]["cur"] <= 0]
    start = fight.get("start") or {}
    healed = int(fight.get("healing", 0))
    heal_pct = round(100.0 * healed / mx, 1)
    had = start.get("slot_levels_left")
    spent_now = slot_levels(party, used=True)
    spent = max(0, spent_now - start.get("slot_levels_used", spent_now))
    slots_pct = round(100.0 * spent / had, 1) if had else 0.0
    facts = {"party_hp_pct": pct, "pcs_at_zero": down, "healing_hp": healed, "healing_pct": heal_pct,
             "slot_levels_spent": spent, "slots_used_pct": slots_pct}
    R = POWERUP_RULE
    ok = (pct >= R["min_party_hp_pct"] and (not down or not R["no_pc_at_zero"])
          and heal_pct <= R["max_healing_pct"] and slots_pct <= R["max_slots_used_pct"])
    return ok, facts


def powerup_why_not(facts):
    R = POWERUP_RULE
    why = []
    if facts["party_hp_pct"] < R["min_party_hp_pct"]:
        why.append(f"party at {facts['party_hp_pct']:g}% HP (< {R['min_party_hp_pct']}%)")
    if facts["pcs_at_zero"]:
        why.append(f"{', '.join(facts['pcs_at_zero'])} at 0 HP")
    if facts["healing_pct"] > R["max_healing_pct"]:
        why.append(f"{facts['healing_hp']} HP healed this fight ({facts['healing_pct']:g}% > {R['max_healing_pct']}%)")
    if facts["slots_used_pct"] > R["max_slots_used_pct"]:
        why.append(f"{facts['slots_used_pct']:g}% of spell slot levels spent (> {R['max_slots_used_pct']}%)")
    return why


NO_REPEAT = {"temp_hp", "resistance", "ac_2", "extra_action", "minion", "heal"}  # 0.2.11 (owner, N13: "No double stack same bonus for bosses"):
# no boost type twice in one fight. An hp_floor heal also rules out "heal" (see powerup_options).
MINION_SKIP_AT = 4  # 0.2.9 (normal rec. 1): no extra minion when the stage already has this many creatures or more


def powerup_options(headroom_xp=None, stage_xp=None, fired=(), stage_creatures=0, boss_can_reach=True):
    """Boosts that still fit under the ceiling (+20% room is in headroom_xp). headroom_xp/stage_xp None = unknown (all offered).
    0.2.11: no boost type twice in one fight (all six types), and no "heal" after an hp_floor heal; no minion when the stage already has 4+ creatures; no extra action when the boss
    can't reach anyone."""
    fired = set(fired)
    if "hp_floor" in fired:  # 0.2.11: a floor heal already happened, so the random pick never adds "heal"
        fired.add("heal")
    out = []
    for p in POWERUP_TABLE:
        if p["id"] in NO_REPEAT and p["id"] in fired:
            continue
        if p["id"] == "minion" and stage_creatures >= MINION_SKIP_AT:
            continue
        if p["id"] == "extra_action" and not boss_can_reach:
            continue
        if headroom_xp is not None and stage_xp is not None and p["xp_pct"] * stage_xp > headroom_xp:
            continue
        out.append(p)
    return out


def loot_upgrade(n):
    n = max(0, int(n))
    best = LOOT_UPGRADES[0][1]
    for k, text in LOOT_UPGRADES:
        if n >= k:
            best = text
    if n > 3:
        best += f" ({n - 2} extra consumables)"
    return best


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


def staged_required(root):
    """True for campaigns made from 0.2.7 on (settings.json "staged_bosses": true)."""
    return bool((read_json(Path(root) / "settings.json", {}) or {}).get("staged_bosses"))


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

