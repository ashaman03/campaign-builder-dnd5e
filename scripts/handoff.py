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
