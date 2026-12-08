#!/usr/bin/env python3
"""QA transcript harness for the tester. It records the transcript JSON that `qa_run.py score` reads, and it fills in the
things a tester used to forget or could not see: the sandbox state hash BEFORE and AFTER every turn, whether anything changed
between turns outside a turn, the exact status block `campaign.py status` prints after the turn, the roll-log length, and a word count that excludes the status block (same as the reply-length cap).
It never changes the sandbox state; it only reads it. Runs are kept in builder/qa/runs/<card>_<time>/ and never overwritten.

  qa_harness.py --root R start  --card 01                    (after `qa_run.py prepare`) opens a run
  qa_harness.py --root R begin  --kind play|fight|auto_fight|can_i|missed_probe|interrogation|welcome|campaign_end --player "text"
        call BEFORE the sandbox DM handles the player's message (turn 1 is the DM's welcome: --kind welcome --player "(card start)")
        (--opened A,B and --scene-end also work here, but the DM only knows them after resolving the turn: prefer `end`)
  qa_harness.py --root R end    --dm-file reply.txt   (or --dm "text")  [--opened A,B] [--scene-end] [--travel "A|B|foot|2" [--partial]] [--force]
        call AFTER the DM's full reply (status block included) is known. --opened = sealed headings the DM opened THIS turn,
        --scene-end = the turn ended a scene; both are merged with anything given at `begin`.
        It REFUSES (exit 3, nothing recorded) a reply whose status block is malformed or differs from `campaign.py status`, or that cites
        a roll id from an earlier turn (initiative included) or one not in the log: have the DM fix the reply and run `end` again.
        --force records it anyway, marked, and the scorer fails it. It also lists any state-changing command the turn ran, and warns
        on a can_i turn that ran one (a question must change nothing; npc-meet counts).
  qa_harness.py --root R finish --rating 3 --reason "one line" [--reached-end]     writes transcript.json, hashes.jsonl, and prints the score command
  qa_harness.py --root R show                                  the open run so far
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_json, atomic_write_text, campaign_root, now_iso, paths, read_json, read_jsonl, sha256_file  # noqa: E402
from reply_check import split_status  # noqa: E402

KINDS = {"welcome", "play", "fight", "auto_fight", "can_i", "missed_probe", "interrogation", "campaign_end"}


class Rejected(Exception):
    def __init__(self, problems):
        super().__init__("; ".join(problems))
        self.problems = problems


def sandbox(root, card):
    return paths(root)["qa"] / f"sandbox_{card}"


def runs_dir(root):
    return paths(root)["qa"] / "runs"


def open_run(root):
    cur = read_json(runs_dir(root) / "current.json")
    if not cur:
        raise SystemExit("ERROR: no open run; start one with `qa_harness.py start --card NN`")
    return cur, Path(cur["dir"])


def snap(sb):
    """What the sandbox looks like right now: state hash, state-log length, roll-log length, and the status block."""
    P = paths(sb)
    st = read_json(P["state"])
    from campaign import status_block  # noqa
    return {"state": sha256_file(P["state"]), "state_log": len(read_jsonl(P["state_log"])),
            "rolls": len(read_jsonl(P["rolllog"])), "status": status_block(st)}


def load_turns(rd):
    return read_json(rd / "turns.json", {"turns": []})


def cmd_start(root, card):
    sb = sandbox(root, card)
    if not (sb / "qa_meta.json").exists():
        raise SystemExit("ERROR: run `qa_run.py prepare --card NN` first")
    rd = runs_dir(root) / f"{card}_{datetime.now():%Y%m%d-%H%M%S}"
    rd.mkdir(parents=True, exist_ok=False)
    s = snap(sb)
    atomic_write_json(rd / "turns.json", {"card": card, "started": now_iso(root), "start": s, "turns": [], "pending": None})
    atomic_write_json(runs_dir(root) / "current.json", {"card": card, "dir": str(rd), "sandbox": str(sb)})
    return rd, s


def cmd_begin(root, kind, player, opened, scene_end):
    cur, rd = open_run(root)
    if kind not in KINDS:
        raise SystemExit(f"ERROR: kind must be one of {sorted(KINDS)}")
    data = load_turns(rd)
    if data.get("pending"):
        raise SystemExit("ERROR: the previous turn was never closed; run `end` for it first")
    s = snap(Path(cur["sandbox"]))
    prev_after = data["turns"][-1]["state_after"] if data["turns"] else data["start"]["state"]
    data["pending"] = {"kind": kind, "player": player, "opened": [x for x in (opened or "").split(",") if x],
                       "scene_end": bool(scene_end), "state_before": s["state"], "before": s,
                       "gap_before_turn": s["state"] != prev_after}
    atomic_write_json(rd / "turns.json", data)
    return data["pending"]


def cmd_end(root, dm, travel, partial, opened="", scene_end=False, force=False, continued=False):
    cur, rd = open_run(root)
    data = load_turns(rd)
    pend = data.get("pending")
    if not pend:
        raise SystemExit("ERROR: no turn is open; run `begin` first")
    s = snap(Path(cur["sandbox"]))
    from reply_check import roll_problems, status_problems  # noqa
    problems = status_problems(dm, s["status"]) + roll_problems(dm, pend["before"]["rolls"], s["rolls"])
    if problems and not force:
        raise Rejected(problems)
    log = read_jsonl(paths(Path(cur["sandbox"]))["state_log"])[pend["before"]["state_log"]:s["state_log"]]
    ops = [e["op"] + (" " + " ".join(str(v) for k, v in e.get("args", {}).items() if k in ("id", "item", "dest", "char")) if e.get("args") else "")
           for e in log]
    ops = [o.strip() for o in ops]
    turn = {"n": len(data["turns"]) + 1, "kind": pend["kind"], "player": pend["player"], "dm": dm, "opened": sorted(set(pend["opened"]) | {x for x in (opened or "").split(",") if x}),
            "scene_end": bool(pend["scene_end"] or scene_end), "ops": ops, "state_before": pend["state_before"], "state_after": s["state"],
            "status_expected": s["status"], "rolls_before": pend["before"]["rolls"], "rolls_after": s["rolls"],
            "state_log_before": pend["before"]["state_log"], "state_log_after": s["state_log"],
            "gap_before_turn": pend["gap_before_turn"], "dm_words": len(split_status(dm)[0].split())}
    if problems:
        turn["forced_problems"] = problems
    if travel:
        a, b, mode, hours = (x.strip() for x in travel.split("|"))
        if partial and continued:
            raise SystemExit("ERROR: --partial (stopped mid-leg) and --continued (finishing a leg begun earlier) cannot be combined")
        turn["travel"] = {"a": a, "b": b, "mode": mode, "hours": float(hours), **({"partial": True} if partial else {}),
                          **({"continued": True} if continued else {})}
    data["turns"].append(turn)
    data["pending"] = None
    atomic_write_json(rd / "turns.json", data)
    return turn


def cmd_finish(root, rating, reason, reached_end):
    cur, rd = open_run(root)
    data = load_turns(rd)
    if data.get("pending"):
        raise SystemExit("ERROR: a turn is still open; run `end` for it first")
    if not data["turns"]:
        raise SystemExit("ERROR: no turns recorded")
    out = {"turns": data["turns"], "tester_rating": rating, "tester_reason": reason, "reached_end": bool(reached_end),
           "run": {"card": data["card"], "started": data["started"], "finished": now_iso(root), "harness": "qa_harness.py"}}
    atomic_write_json(rd / "transcript.json", out)
    lines = "\n".join(json.dumps({"turn": t["n"], "kind": t["kind"], "state_before": t["state_before"], "state_after": t["state_after"],
                                  "changed": t["state_before"] != t["state_after"], "gap_before_turn": t["gap_before_turn"],
                                  "rolls": [t["rolls_before"], t["rolls_after"]]}) for t in data["turns"]) + "\n"
    atomic_write_text(rd / "hashes.jsonl", lines)
    (runs_dir(root) / "current.json").rename(runs_dir(root) / f"closed_{rd.name}.json")
    return rd


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start"); s.add_argument("--card", required=True)
    b = sub.add_parser("begin"); b.add_argument("--kind", required=True); b.add_argument("--player", required=True)
    b.add_argument("--opened", default=""); b.add_argument("--scene-end", action="store_true")
    e = sub.add_parser("end"); g = e.add_mutually_exclusive_group(required=True)
    g.add_argument("--dm"); g.add_argument("--dm-file")
    e.add_argument("--opened", default=""); e.add_argument("--scene-end", action="store_true"); e.add_argument("--force", action="store_true")
    e.add_argument("--travel", help='"A|B|foot|2" = route A to B, mode, hours travelled this turn'); e.add_argument("--partial", action="store_true")
    e.add_argument("--continued", action="store_true", help="this turn finishes a leg begun on an earlier card or turn; hours = the hours left before this turn")
    f = sub.add_parser("finish"); f.add_argument("--rating", type=int, required=True); f.add_argument("--reason", required=True)
    f.add_argument("--reached-end", action="store_true")
    sub.add_parser("show")
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    if a.cmd == "start":
        rd, s0 = cmd_start(root, a.card)
        print(f"run opened: {rd} (start state {s0['state'][:12]})")
    elif a.cmd == "begin":
        cmd_begin(root, a.kind, a.player, a.opened, a.scene_end)
        print("turn open: let the sandbox DM answer, then run `end`")
    elif a.cmd == "end":
        dm = a.dm if a.dm is not None else Path(a.dm_file).read_text(encoding="utf-8")
        try:
            t = cmd_end(root, dm, a.travel, a.partial, a.opened, a.scene_end, a.force, a.continued)
        except Rejected as ex:
            print("REJECTED, nothing recorded (fix the DM's reply and run `end` again):")
            for p_ in ex.problems:
                print(f"  - {p_}")
            return 3
        print(f"turn {t['n']} recorded ({t['kind']}, {t['dm_words']} words, state {'changed' if t['state_before'] != t['state_after'] else 'unchanged'}"
              f"{', CHANGED BETWEEN TURNS' if t['gap_before_turn'] else ''})")
        if t["ops"]:
            print("  state-changing commands this turn: " + "; ".join(t["ops"]))
        if t["kind"] == "can_i" and t["state_before"] != t["state_after"]:
            print("  WARNING: a can_i turn changed state; that fails question-not-commitment")
        if t.get("forced_problems"):
            print("  FORCED with problems (the scorer will fail them): " + "; ".join(t["forced_problems"]))
    elif a.cmd == "finish":
        rd = cmd_finish(root, a.rating, a.reason, a.reached_end)
        print(f"transcript: {rd / 'transcript.json'}\nscore it: python3 qa_run.py --root {root} score --card {json.loads((rd / 'transcript.json').read_text())['run']['card']} "
              f"--transcript {rd / 'transcript.json'}")
    elif a.cmd == "show":
        cur, rd = open_run(root)
        d = load_turns(rd)
        for t in d["turns"]:
            print(f"turn {t['n']} {t['kind']}: {t['dm_words']} words, rolls {t['rolls_before']}->{t['rolls_after']}, "
                  f"state {t['state_before'][:8]}->{t['state_after'][:8]}")
        print("pending turn" if d.get("pending") else "no pending turn")
    return 0


if __name__ == "__main__":
    sys.exit(main())
