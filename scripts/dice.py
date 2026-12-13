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
