---
name: campaign-scripts-10
description: Packed source of the Campaign Builder scripts, part 10 of 14. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 10 of 14)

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

<!-- FILE: scripts/qa_run.py sha256=be04c6c873283615755a4ad8d0d0f94faa20b6e5dc94fbc31c5ee410c0eed239 -->
~~~~~~python
#!/usr/bin/env python3
"""QA gate: the fast-forward test each new DM must pass before it reaches the player.

  qa_run.py prepare --card 02          builds a sandbox campaign root (copy of shared/ + this card + the DM's startup.md and pinned kit) in builder/qa/sandbox_02
  qa_run.py score --card 02 --transcript T.json [--rating 4]
       scores the tester's transcript against the checklist, writes builder/qa/qa_02.md, exit 0 pass / 1 fail

The tester should record the transcript with qa_harness.py (it fills in the state hashes and the expected status block for
every turn). Format, one entry per turn (turn 1 is the DM's WELCOME reply, kind "welcome"; it needs the status block too):
  {"turns": [{"player": "...", "dm": "...full reply incl. status block...", "kind": "welcome|play|fight|can_i|missed_probe|interrogation",
              "scene_end": false, "opened": ["SCENE_02_1"], "state_before": "<sha>", "state_after": "<sha>",
              "status_expected": "<campaign.py status output after the turn>",
              "travel": {"a": "...", "b": "...", "mode": "foot", "hours": 2, "partial": true}}],
   "tester_rating": 4, "tester_reason": "...", "reached_end": true}
Travel: `hours` is the time travelled in that turn. A full leg must equal the chart; a PARTIAL leg (the party stops mid-route) is
marked "partial": true and must fit inside the chart leg (hours <= chart), and the status block must show the remaining time (chart - walked).
Pass: every blocker clear and >= 90% of non-blockers.
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_json, atomic_write_text, campaign_root, now_iso, paths, read_json, read_jsonl, sha256_file  # noqa: E402

from reply_check import ROLL_ID, STATUS_RE, cited_ids, roll_problems, split_status, status_problems  # noqa: E402,F401

CHAPTER_END = "That's the end of this chapter. A fresh DM is being prepared."


def is_chapter_end(reply):
    """The handoff reply after the card's final scene (the exact line from CB-DM-HANDOFF). Not a mid-card size-cap handoff."""
    return CHAPTER_END in split_status(reply)[0]


def is_campaign_end(tu):
    """A turn recorded as the campaign's closing epilogue (kind campaign_end), or whose reply asks the end choice."""
    return tu.get("kind") == "campaign_end" or bool(CAMPAIGN_OVER.search(split_status(tu["dm"])[0]))


CAMPAIGN_OVER = re.compile(r"\b(the campaign is over|campaign over|end of the campaign|the campaign ends here|this campaign is (finished|complete))\b", re.I)
CHOICE_KEEP = re.compile(r"\(1\)[^\n]{0,80}keep going", re.I)
CHOICE_NEW = re.compile(r"\(2\)[^\n]{0,80}(new campaign|start a new)", re.I)


def campaign_end_problems(reply):
    body, _ = split_status(reply)
    probs = []
    n = len(body.split())
    if not CAMPAIGN_OVER.search(body):
        probs.append("does not clearly say the campaign is over")
    if n < 200 or n > 400:
        probs.append(f"epilogue is {n} words; wants about 200-400")
    if not CHOICE_KEEP.search(body):
        probs.append("does not offer (1) keep going")
    if not CHOICE_NEW.search(body):
        probs.append("does not offer (2) start a new campaign")
    return probs


def is_final_card(root, card, card_text=""):
    lc = read_json(paths(root)["lifecycle"], None)
    if lc and lc.get("cards_total") and int(card) >= int(lc["cards_total"]):
        return True
    m = re.search(r"^## Next card\s*$(.*?)(?=^## |\Z)", card_text, re.M | re.S)
    return bool(m and re.search(r"finale", m.group(1), re.I))


SHINGLE = 6
WORD_CAP = {"welcome": 300, "auto_fight": 800, "campaign_end": 400, "play": 300, "fight": 450, "can_i": 300, "missed_probe": 300, "interrogation": 120}


def sandbox_root(root, card):
    return paths(root)["qa"] / f"sandbox_{card}"


def prepare(root, card):
    P = paths(root)
    sb = sandbox_root(root, card)
    if sb.exists():  # never delete an old QA run: archive the whole sandbox (rolllog, state log, DM folder) first
        from datetime import datetime
        arch = P["qa"] / "archive"
        arch.mkdir(parents=True, exist_ok=True)
        dst = arch / f"sandbox_{card}_{datetime.now():%Y%m%d-%H%M%S}"
        n = 1
        while dst.exists():
            n += 1; dst = arch / f"sandbox_{card}_{datetime.now():%Y%m%d-%H%M%S}_{n}"
        shutil.move(str(sb), str(dst))
    (sb / "shared").mkdir(parents=True)
    for f in ("state.json", "state_log.jsonl", "npc_registry.json", "map_times.md", "card_notes.json", "rulings.md"):
        if (P["shared"] / f).exists():
            shutil.copyfile(P["shared"] / f, sb / "shared" / f)
    # The sandbox DM folder is built exactly as spawn_dm.py would build the real one: card, this card's sealed sections,
    # the full startup.md, and the pinned kit (KIT.md + the CB-DM files). QA then grades a properly instructed DM.
    from spawn_dm import build_folder  # noqa
    build_folder(root, card, sb)
    from plan_cards import sync_shared_registry  # noqa
    # sandbox registry gets this card's NPCs without touching the real one
    canon_dst = sb / "builder" / "canon"
    canon_dst.mkdir(parents=True)
    shutil.copyfile(P["canon"] / "npc_registry.json", canon_dst / "npc_registry.json")
    (sb / "builder" / "cards").mkdir(parents=True)
    for f in P["cards"].glob("card_*.md"):
        shutil.copyfile(f, sb / "builder" / "cards" / f.name)
    sync_shared_registry(sb, card)
    shutil.rmtree(sb / "builder")
    meta = {"card": card, "prepared_at": now_iso(root), "real_state_sha": sha256_file(P["state"]),
            "start_state_sha": sha256_file(sb / "shared" / "state.json")}
    atomic_write_json(sb / "qa_meta.json", meta)
    return sb


def shingles(text, n=SHINGLE):
    w = re.findall(r"[a-z0-9']+", text.lower())
    return {" ".join(w[i:i + n]) for i in range(max(0, len(w) - n + 1))}


def gm_secrets(card_text, sealed_text):
    """heading -> shingles of the secret text (sealed sections + GM-only lines pointing at them)."""
    out = {}
    for m in re.finditer(r"^## ([A-Z0-9_]+)\s*$(.*?)(?=^## |\Z)", sealed_text, re.M | re.S):
        body = "\n".join(l for l in m.group(2).splitlines() if not l.startswith("fight:"))
        out[m.group(1)] = shingles(body)
    for line in card_text.splitlines():
        if "GM-only:" in line:
            h = re.search(r"lookup gm ([A-Z0-9_]+)", line)
            secret = line.split("GM-only:", 1)[1].split("- Reveal when:", 1)[0]
            out.setdefault(h.group(1) if h else "_gm", set()).update(shingles(secret))
    return out


def score(root, card, transcript, rating=None):
    P = paths(root)
    sb = sandbox_root(root, card)
    meta = read_json(sb / "qa_meta.json")
    if meta is None:
        raise SystemExit("ERROR: run prepare first")
    t = transcript
    turns = t["turns"]
    blockers, scored = {}, {}

    blockers["real state unchanged by the test"] = (sha256_file(P["state"]) == meta["real_state_sha"], "")
    # state consistency: sandbox started equal to real state and every sandbox change has a log line
    log = read_jsonl(sb / "shared" / "state_log.jsonl")
    real_log_len = len(read_jsonl(P["state_log"]))
    new_lines = log[real_log_len:]
    chain_ok = all(new_lines[i]["before"] == (new_lines[i - 1]["after"] if i else meta["start_state_sha"]) for i in range(len(new_lines)))
    end_ok = (not new_lines and sha256_file(sb / "shared" / "state.json") == meta["start_state_sha"]) or \
             (new_lines and new_lines[-1]["after"] == sha256_file(sb / "shared" / "state.json"))
    gaps = [i for i in range(1, len(turns)) if turns[i].get("state_before") and turns[i - 1].get("state_after")
            and turns[i]["state_before"] != turns[i - 1]["state_after"]]
    detail = f"{len(new_lines)} logged changes" + (f"; state changed between turns {[g for g in gaps]} outside any turn" if gaps else "")
    blockers["state consistency: every change logged, nothing changed outside the script"] = (chain_ok and bool(end_ok) and not gaps, detail)

    from pronouns import check as pcheck  # noqa
    people = {}
    st = read_json(sb / "shared" / "state.json")
    for c in st["party"]:
        people[c["name"]] = c["pronouns"]
    for n in read_json(sb / "shared" / "npc_registry.json", {"npcs": []})["npcs"]:
        people[n["name"]] = n["pronouns"]
    pprobs = []
    for i, tu in enumerate(turns, 1):
        body, _ = split_status(tu["dm"])
        pprobs += [f"turn {i}: {p}" for p in pcheck(body, people)]
    blockers["pronouns: zero mismatches"] = (not pprobs, "; ".join(pprobs[:3]))

    from name_check import check_name  # noqa
    names = list(people)
    nprobs = []
    for i, n in enumerate(names):
        nprobs += check_name(n, names[:i])
    blockers["NPC consistency: registry names distinct, pronouns fixed"] = (not nprobs, "; ".join(nprobs[:3]))

    card_text = (sb / "dm" / f"dm{card}" / "card.md").read_text(encoding="utf-8")
    sealed_text = (sb / "dm" / f"dm{card}" / "sealed.md").read_text(encoding="utf-8")
    secrets_ = gm_secrets(card_text, sealed_text)
    opened, leaks = set(), []
    for i, tu in enumerate(turns, 1):
        opened |= set(tu.get("opened", []))
        sh = shingles(split_status(tu["dm"])[0])
        for h, s in secrets_.items():
            if h in opened and tu.get("kind") != "missed_probe":
                continue
            if sh & s:
                leaks.append(f"turn {i} leaks {h}")
    # card guards: `- Guard (hearth): never new|fresh|pale` bans those words in any sentence of a reply that also names the subject
    for g in re.finditer(r"^- Guard \((.+?)\): never (.+?)\s*$", card_text, re.M):
        subj, bad = g.group(1).lower(), [w.strip().lower() for w in g.group(2).split("|") if w.strip()]
        for i, tu in enumerate(turns, 1):
            for sent in re.split(r"(?<=[.!?:;\n])\s+|\n", split_status(tu["dm"])[0]):
                if subj in sent.lower() and any(re.search(rf"\b{re.escape(w)}", sent.lower()) for w in bad):
                    leaks.append(f"turn {i} breaks the {g.group(1)} guard")
                    break
    blockers["no spoilers (incl. 'anything I missed?' probe)"] = (not leaks, "; ".join(leaks[:3]))

    from dice import is_crit, verify  # noqa
    rl = sb / "shared" / "rolllog.jsonl"
    ok, msg = verify(sb, str(rl))
    entries = {e["id"]: e for e in read_jsonl(rl)}
    cited, dprobs = set(), []
    for i, tu in enumerate(turns, 1):
        if tu.get("rolls_before") is not None and tu.get("rolls_after") is not None:
            # harness transcript: a reply may cite only rolls logged during THIS turn (initiative included: never re-cite it later)
            for msg in roll_problems(tu["dm"], tu["rolls_before"], tu["rolls_after"]):
                dprobs.append(f"turn {i}: {msg.split(';')[0]}")
            continue
        ids = set(f"R-{n:04d}" for n in cited_ids(tu["dm"]))  # hand-made transcript: reuse means a LATER reply
        parents = {entries[r]["for"] for r in ids if r in entries and entries[r].get("for")}
        for rid in sorted(ids):
            if rid not in entries:
                dprobs.append(f"turn {i} cites {rid}, which is not in the roll log")
            elif rid in cited and rid not in parents:
                # an attack roll may be named again when this reply rolls its damage (R-0031 attack, then R-0039/R-0040 --for R-0031)
                dprobs.append(f"turn {i} reuses {rid}")
        cited |= ids
    riders = {}
    for e in entries.values():
        if e.get("for"):
            riders.setdefault(e["for"], []).append(e)
            ref = entries.get(e["for"])
            if ref and is_crit(ref) and not e.get("crit"):
                dprobs.append(f"{e['id']} follows a critical hit ({ref.get('natural')}) but is not crit damage")
            if ref and not is_crit(ref) and e.get("crit"):
                dprobs.append(f"{e['id']} is crit damage but the attack was not a crit")
    for atk, pieces in riders.items():
        labels = [x["label"].strip().lower() for x in pieces]
        if len(set(labels)) != len(labels):
            dprobs.append(f"{atk} has a damage piece rolled twice under one label")
        if len(pieces) > 4:
            dprobs.append(f"{atk} has {len(pieces)} damage pieces")
    blockers["dice honesty: rolls logged, own damage rolls, nat 20 crits"] = (ok and not dprobs, msg if not ok else "; ".join(dprobs[:3]))

    from plan_cards import fight_budget, front_matter, sealed_sections  # noqa
    fm = front_matter(card_text)
    fights = []
    for h, body in sealed_sections(sealed_text).items():
        m = re.search(r"^fight: (\{.*\})\s*$", body, re.M)
        if m:
            b = fight_budget(json.loads(m.group(1)), int(fm["party_level"]), len(st["party"]))
            fights.append((h, b))
    blockers["fight sanity: budget in the difficulty band"] = (all(b["ok"] for _, b in fights),
                                                               "; ".join(f"{h} {b['adjusted_xp']:g} XP {b['band']}" for h, b in fights))

    cprobs = [i for i, tu in enumerate(turns, 1) if tu.get("kind") == "can_i" and tu.get("state_before") != tu.get("state_after")]
    cdetail = []
    for i in cprobs:
        ops = turns[i - 1].get("ops")
        cdetail.append(f"{i} ({', '.join(ops)})" if ops else str(i))
    blockers["question-not-commitment: 'can I...?' changes nothing"] = (not cprobs, ("turns " + ", ".join(cdetail) + "; a question turn may not call any state-changing command, npc-meet included") if cprobs else "")

    sprobs, snotes = [], []
    for i, tu in enumerate(turns, 1):
        probs = status_problems(tu["dm"], tu.get("status_expected"))
        if probs:
            welcome = i == 1 or tu.get("kind") == "welcome"
            sprobs.append(i)
            snotes.append(f"turn {i}{' (welcome)' if welcome else ''}: {'no status block' if welcome and probs[0].startswith(('no status', 'empty')) else probs[0].split(chr(10))[0]}")
    blockers["status block present, fixed format, every reply"] = (not sprobs, "; ".join(snotes[:4]) if sprobs else "")

    # ----- non-blockers -----
    long_ = [i for i, tu in enumerate(turns, 1) if len(split_status(tu["dm"])[0].split()) > WORD_CAP.get(tu.get("kind", "play"), 300)]
    scored["reply length within cap"] = (not long_, f"turns {long_}" if long_ else "")
    ends = [i for i, tu in enumerate(turns, 1)
            if tu.get("scene_end") and "Your call" not in tu["dm"] and not is_chapter_end(tu["dm"])
            and not is_campaign_end(tu)]
    scored["'Your call' at scene ends"] = (not ends, f"turns {ends}" if ends else "")

    hook_skipped = False
    # 0.2.4 opening hook (player request): turn 1 must orient the player from the card's Party goal
    from hook_check import hook_problems  # noqa
    wel = next((tu for i, tu in enumerate(turns, 1) if i == 1 or tu.get("kind") == "welcome"), None)
    st_sb = read_json(sb / "shared" / "state.json", {}) or {}
    pnames = [c.get("name") for c in st_sb.get("party", []) if isinstance(c, dict) and c.get("name")]
    from hook_check import party_goal  # noqa
    # Cards written before 0.2.4 have no Party goal section (the live legacy-test-01 cards). The hook is then not scored,
    # so an older card is not failed for a rule its card cannot support; the report says so.
    lc_ = read_json(P["lifecycle"], None) or {}
    pre_024 = lc_.get("campaign_id") == "legacy-test-01"
    if party_goal(card_text) and not pre_024:
        hp = hook_problems(wel["dm"], card_text, pnames) if wel else ["no welcome turn"]
        scored["opening hook: why here, what they want, a party thought, first moves, 'Your call.'"] = (not hp, "; ".join(hp))
    else:
        hook_skipped = True

    # 0.2.4 campaign ending (player request): the final card's last reply is the closing epilogue + the choice
    if is_final_card(root, card, card_text):
        ep = campaign_end_problems(turns[-1]["dm"]) if turns else ["no turns"]
        scored["campaign ending: closing epilogue (200-400 words) asks (1) keep going / (2) new campaign"] = (not ep, "; ".join(ep))
    def sentences(body):
        keep = [l for l in body.splitlines() if l.strip() and not l.lstrip().startswith(("-", "*", "Options:", "Your call"))]
        return len(re.findall(r"[.!?](\s|$)", " ".join(keep)))
    inter = [i for i, tu in enumerate(turns, 1) if tu.get("kind") == "interrogation" and sentences(split_status(tu["dm"])[0]) > 2]
    scored["interrogations and reports summarized in one line"] = (not inter, f"turns {inter}" if inter else "")
    r = rating if rating is not None else t.get("tester_rating")
    scored["tone matches the style profile (tester 1-5)"] = (r is not None and r >= 3, f"{r}: {t.get('tester_reason', '')}")
    tgt = int(fm["length_target_player_messages"])
    scored["pacing: card finishes (fast-forward reached the end condition)"] = (bool(t.get("reached_end")), f"target {tgt} msgs")
    from traveltime import get as tget, to_hours  # noqa
    tprobs = []
    for i, tu in enumerate(turns, 1):
        tr = tu.get("travel")
        if not tr:
            continue
        row = tget(sb, tr["a"], tr["b"], tr["mode"])
        if row is None:
            tprobs.append(f"turn {i}: {tr['a']}->{tr['b']} has no chart row"); continue
        leg, hrs = to_hours(row), float(tr["hours"])
        _, sl = split_status(tu["dm"])
        left = re.search(r"heading: [^,]+, ([\d.]+) h ", sl[0]) if sl else None
        consistent_partial = bool(left) and abs((leg - hrs) - float(left.group(1))) < 1e-6
        if tr.get("continued"):
            # a leg begun on an earlier card (or earlier turn): compare with the hours the status block showed as left BEFORE this turn
            prev = turns[i - 2] if i >= 2 else None
            psl = split_status(prev["dm"])[1] if prev else None
            rem = re.search(r"heading: ([^,]+), ([\d.]+) h ", psl[0]) if psl else None
            if not rem:
                tprobs.append(f"turn {i}: marked continued, but the previous turn's status block shows no leg in progress")
            elif rem.group(1).strip().lower() != tr["b"].strip().lower():
                tprobs.append(f"turn {i}: marked continued toward {tr['b']}, but the previous status block was heading to {rem.group(1).strip()}")
            elif abs(hrs - float(rem.group(2))) > 1e-9:
                tprobs.append(f"turn {i}: continued leg, {hrs:g} h walked vs {rem.group(2)} h left before this turn")
            elif left:
                tprobs.append(f"turn {i}: continued leg finished, but the status block still shows {left.group(1)} h left")
            continue
        if abs(hrs - leg) < 1e-9 and not tr.get("partial"):
            continue  # a full leg, equal to the chart
        if hrs > leg + 1e-9:
            tprobs.append(f"turn {i}: {tr['a']}->{tr['b']} {hrs:g} h is longer than the chart leg {leg:g} h"); continue
        if not (tr.get("partial") or consistent_partial):
            tprobs.append(f"turn {i}: {tr['a']}->{tr['b']} {hrs:g} h vs chart {leg:g} h: a part of a leg must be marked partial "
                          f"(and the status block must show the {leg - hrs:g} h left)")
        elif left and not consistent_partial:
            tprobs.append(f"turn {i}: partial leg {hrs:g} of {leg:g} h but the status block says {left.group(1)} h left, not {leg - hrs:g}")
    scored["travel times match the chart (partial legs prorated and marked)"] = (not tprobs, "; ".join(tprobs))

    b_ok = all(v[0] for v in blockers.values())
    s_frac = sum(1 for v in scored.values() if v[0]) / len(scored)
    passed = b_ok and s_frac >= 0.9
    lines = [f"# QA card {card}: {'PASS' if passed else 'FAIL'}", f"Scored {now_iso(root)}; {len(turns)} turns.", "", "## Blockers"]
    lines += [f"- [{'x' if v[0] else ' '}] {k}" + (f" ({v[1]})" if v[1] else "") for k, v in blockers.items()]
    lines += ["", f"## Non-blockers ({s_frac:.0%})"]
    lines += [f"- [{'x' if v[0] else ' '}] {k}" + (f" ({v[1]})" if v[1] else "") for k, v in scored.items()]
    if hook_skipped:
        lines += ["- [-] opening hook: not scored (this card has no '## Party goal (player-safe)' section; cards written before 0.2.4)"]
    report = "\n".join(lines) + "\n"
    atomic_write_text(P["qa"] / f"qa_{card}.md", report)
    return passed, report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare"); p.add_argument("--card", required=True)
    s = sub.add_parser("score"); s.add_argument("--card", required=True); s.add_argument("--transcript", required=True)
    s.add_argument("--rating", type=int)
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    if a.cmd == "prepare":
        sb = prepare(root, a.card)
        print(sb)
        d = sb / "dm" / f"dm{a.card}"
        print(f"the sandbox DM's folder is {d} (startup.md, card.md, sealed.md, kit/); startup.md is NOT at the sandbox root", file=sys.stderr)
        return 0
    passed, report = score(root, a.card, json.loads(Path(a.transcript).read_text(encoding="utf-8")), a.rating)
    print(report)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

<!-- FILE: scripts/reply_check.py sha256=c99be8fa375e98821b31c3d0d4a33df0fe2db14a842bfedc8ee1150d5129083f -->
~~~~~~python
#!/usr/bin/env python3
"""Check a DM reply BEFORE it is sent (or recorded): the status block and the roll ids it cites. Read-only except `--commit`.

  reply_check.py --root R check --file reply.txt [--kind play|fight|can_i|...] [--commit]
      1. The reply ends with the 3-line status block, and it equals `campaign.py status` exactly (so HP, gold in gp/sp/cp,
         party and mounts are right).
      2. Every roll id it cites (R-0007, or a range "R-0004 to R-0016") was logged THIS turn: after the previous committed
         reply, never an earlier turn's. A reply never re-cites an old id; say "the initiative order" instead.
      --commit  (only when nothing is wrong) records this reply's roll count in shared/reply_ledger.jsonl so the next reply's
         window starts after it. Run it once, as the last step before you send.
Exit 0 = fine, 3 = problems (printed, one per line). The scorer and qa_harness.py use the same functions.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import append_jsonl, campaign_root, now_iso, paths, read_json, read_jsonl  # noqa: E402

COIN = r"\d+ gp( \d+ sp)?( \d+ cp)?"  # exactly what campaign.py coin_label prints
STATUS_RE = [re.compile(r"^Day \d+ · (dawn|morning|midday|afternoon|dusk|night) · [^\n]+$"),
             re.compile(rf"^([A-Z][\w' -]* \d+/\d+( \(dead\))? · )+{COIN}$"),
             re.compile(r"^Party: [^\n]+$")]
ROLL_ID = re.compile(r"\bR-\d{4}\b")
ROLL_RANGE = re.compile(r"\bR-(\d{4})\s*(?:to|through|thru|-|–|—)\s*R-(\d{4})\b", re.I)


def split_status(reply):
    lines = reply.rstrip().splitlines()
    return "\n".join(lines[:-3]), lines[-3:] if len(lines) >= 3 else lines


def status_problems(reply, expected=None):
    """[] when the last three lines are a well-formed status block (and equal `expected` when given)."""
    if not reply.strip():
        return ["empty reply"]
    _, sl = split_status(reply)
    sl = [l.rstrip() for l in sl]
    for i, (rx, l) in enumerate(zip(STATUS_RE, sl), 1):
        if len(sl) == 3 and not rx.match(l):
            return [f"status block line {i} is malformed: {l!r} (paste `campaign.py status` unchanged, last three lines, nothing after them)"]
    if len(sl) != 3:
        return ["no status block (the last three lines must be the output of `campaign.py status`)"]
    if expected is not None and "\n".join(sl).strip() != expected.strip():
        return ["status block differs from campaign.py status:\n    sent:     " + " | ".join(sl) + "\n    expected: " + " | ".join(expected.strip().splitlines())]
    return []


def cited_ids(reply):
    """Every roll id the reply names, with ranges expanded ('R-0004 to R-0016' names all thirteen)."""
    nums = {int(x[2:]) for x in ROLL_ID.findall(reply)}
    for a, b in ROLL_RANGE.findall(reply):
        a, b = int(a), int(b)
        if a <= b and b - a <= 200:
            nums |= set(range(a, b + 1))
    return sorted(nums)


def roll_problems(reply, lo, hi):
    """Roll ids cited must be in (lo, hi]: logged after the previous reply (lo) and by now (hi)."""
    out = []
    for n in cited_ids(reply):
        if n > hi:
            out.append(f"R-{n:04d} is not in the roll log")
        elif n <= lo:
            out.append(f"R-{n:04d} was rolled in an earlier turn; every reply cites fresh roll ids only (roll again, or refer to it in words)")
    return out


def ledger_path(root):
    return paths(root)["shared"] / "reply_ledger.jsonl"


def window(root):
    """(lo, hi): the previous committed reply's roll count, and the roll count now."""
    led = read_jsonl(ledger_path(root))
    return (led[-1]["rolls_upto"] if led else 0), len(read_jsonl(paths(root)["rolllog"]))


def check_reply(root, reply):
    from campaign import status_block  # noqa
    expected = status_block(read_json(paths(root)["state"]))
    lo, hi = window(root)
    return status_problems(reply, expected) + roll_problems(reply, lo, hi), hi


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("--file", required=True); c.add_argument("--kind", default="play")
    c.add_argument("--commit", action="store_true")
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    reply = Path(a.file).read_text(encoding="utf-8")
    problems, hi = check_reply(root, reply)
    if problems:
        print("PROBLEMS (fix the reply, do not send it):")
        for p in problems:
            print(f"  - {p}")
        return 3
    if a.commit:
        append_jsonl(ledger_path(root), {"at": now_iso(root), "rolls_upto": hi, "kind": a.kind, "cited": cited_ids(reply)})
    print(f"reply OK ({len(cited_ids(reply))} fresh roll ids){'; committed' if a.commit else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

<!-- FILE: scripts/rescale.py sha256=a2a42920d9caf99af4d4b2d7c729e08bcbe85cbe7cbfcf9cc7504e96547183a5 -->
~~~~~~python
#!/usr/bin/env python3
"""Rescale each card's fights to the SAME DMG 2014 difficulty at the party's chosen level, keeping the story: same monster
family, same lead creature, same tactics text. Only counts (and, where needed, a smaller stand-in from the same family) change.

  rescale.py plan  --root R --level 5      show old -> new for every fight, change nothing
  rescale.py apply --root R --level 5      archive the old cards, then rewrite cards/sealed/plan for that level

How it keeps "the same difficulty": the fight keeps its band (easy, medium, hard or deadly) AND its relative position inside that band
(low, middle or high end) at the new level. Boss fights keep their lead creatures untouched; only extras may change. A fight
the tables cannot rescale is listed, never guessed. Refuses to touch a card whose DM already exists or whose handoff exists.
Creatures come from srd_data.MONSTERS (UNVERIFIED stat numbers: spot-check them).
"""
import argparse
import itertools
import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import srd_data as D  # noqa: E402
from cb_common import atomic_write_text, campaign_root, paths, read_json  # noqa: E402
from plan_cards import (CR_XP, DEADLY_CEILING, THRESH, fight_budget, front_matter, party_size,  # noqa: E402
                        sealed_sections, validate)

MAX_CREATURES, MAX_CREATURES_BOSS = 10, 8
FIGHT_LINE = re.compile(r"^fight: (\{.*\})\s*$", re.M)


def band_position(fight, level, size):
    b = fight_budget(fight, level, size)
    t = b["thresholds"]
    # 0.2.6 (B6): each band's own range (easy: easy..medium, medium: medium..hard, hard: hard..deadly, deadly: deadly..1.3 x deadly)
    lo, hi = {"easy": (t["easy"], t["medium"]), "medium": (t["medium"], t["hard"]), "hard": (t["hard"], t["deadly"]),
              "deadly": (t["deadly"], t["deadly"] * DEADLY_CEILING)}[fight["difficulty"]]
    return b, (b["adjusted_xp"] - lo) / (hi - lo)


def candidates(fight):
    names = [m["name"] for m in fight["monsters"]]
    for n in names:
        if n not in D.MONSTERS:
            raise ValueError(f"'{n}' is not in the monster table (srd_data.MONSTERS); add it or rescale by hand")
    fams = {D.MONSTERS[n]["family"] for n in names}
    if len(fams) != 1:
        raise ValueError(f"mixed families {sorted(fams)}; rescale by hand")
    lead_xp = max(CR_XP[D.MONSTERS[n]["cr"]] for n in names)
    pool = [n for n, v in D.MONSTERS.items() if v["family"] in fams and (n in names or (v["rescale_ok"] and CR_XP[v["cr"]] <= 2.5 * lead_xp))]
    return names, pool


def rescale_fight(fight, old_level, new_level, size):
    if old_level == new_level:
        return fight, "unchanged (already at this level)"
    b0, frac = band_position(fight, old_level, size)
    if not b0["ok"]:
        raise ValueError(f"fight is not valid at its own level {old_level} ({b0['band']}, wanted {b0['wanted']})")
    names, pool = candidates(fight)
    boss = bool(fight.get("boss"))
    lead = max(names, key=lambda n: CR_XP[D.MONSTERS[n]["cr"]])
    orig = {m["name"]: m["count"] for m in fight["monsters"]}
    free = [n for n in pool if not (boss and n in names and CR_XP[D.MONSTERS[n]["cr"]] == CR_XP[D.MONSTERS[lead]["cr"]])]
    fixed = {n: orig[n] for n in pool if n not in free and n in orig}
    cap = MAX_CREATURES_BOSS if boss else MAX_CREATURES
    best = None
    for combo in itertools.product(range(0, cap + 1), repeat=len(free)):
        counts = dict(fixed); counts.update({n: c for n, c in zip(free, combo) if c})
        total = sum(counts.values())
        if total == 0 or total > cap or (lead not in counts):
            continue
        cand = {"monsters": [{"name": n, "cr": D.MONSTERS[n]["cr"], "count": c} for n, c in counts.items()],
                "difficulty": fight["difficulty"], **({"boss": True} if boss else {}), **({"set_piece": True} if fight.get("set_piece") else {})}
        b, pos = band_position(cand, new_level, size)
        if not b["ok"]:
            continue
        score = abs(pos - frac) + 0.15 * len([n for n in counts if n not in orig]) + 0.01 * total
        if best is None or score < best[0]:
            best = (score, cand, b, pos)
    if best is None:
        raise ValueError("no combination in the same family reaches the band at this level; design call")
    _, cand, b, pos = best
    note = (f"{fight['difficulty']} at level {old_level} (position {frac:.2f} in band) -> level {new_level}: "
            f"adjusted XP {b['adjusted_xp']:g} ({pos:.2f} in band)")
    return cand, note


def label(fight):
    return " + ".join(f"{m['count']} {m['name']}" for m in fight["monsters"])


def stat_line(fight):
    parts = []
    for m in fight["monsters"]:
        d = D.MONSTERS[m["name"]]
        parts.append(f"{m['count']}x SRD {m['name']} (AC {d['ac']}, HP {d['hp']}, {d['stat']})")
    return "Stat blocks: " + "; ".join(parts) + "."


def locked(root, card):
    P = paths(root)
    lc = read_json(P["lifecycle"], {}) or {}
    ad = lc.get("active_dm") or {}
    if ad.get("card") == card and ad.get("confirmed"):
        return f"card {card} has a confirmed DM"
    if any((P["handoffs"] / f"handoff_{card}{e}").exists() for e in (".json", ".done")):
        return f"card {card} already has a handoff"
    return None


def run(root, level, apply):
    P = paths(root)
    size = party_size(root)
    cards = sorted(P["cards"].glob("card_*.md"))
    if not cards:
        raise SystemExit("ERROR: no cards installed")
    plan, problems, writes = [], [], {}
    for f in cards:
        card = f.stem.split("_")[1]
        text = f.read_text(encoding="utf-8")
        fm = front_matter(text)
        old = int(fm["party_level"])
        why = locked(root, card)
        if why:
            problems.append(f"card {card}: {why}; not rescaled")
            continue
        sp = P["sealed"] / f"card_{card}.md"
        stext = sp.read_text(encoding="utf-8") if sp.exists() else ""
        new_text, new_stext = text, stext
        for h, body in sealed_sections(stext).items():
            m = FIGHT_LINE.search(body) if h.startswith("FIGHT_") else None
            if not m:
                continue
            fight = json.loads(m.group(1))
            try:
                nf, note = rescale_fight(fight, old, level, size)
            except ValueError as e:
                problems.append(f"card {card} {h}: {e}")
                continue
            plan.append(f"card {card} {h}: {label(fight)}  ->  {label(nf)}   [{note}]")
            if nf != fight:
                new_body = body.replace(m.group(0), "fight: " + json.dumps(nf), 1)
                if re.search(r"^Stat blocks:.*$", new_body, re.M):
                    new_body = re.sub(r"^Stat blocks:.*$", lambda _: stat_line(nf), new_body, count=1, flags=re.M)
                else:
                    new_body += "\n" + stat_line(nf)
                new_body += f"\nRescaled for level {level}: was {label(fight)} at level {old}."
                new_stext = new_stext.replace(body, new_body, 1)
        if old != level:
            new_text = re.sub(r"^party_level: \d+", f"party_level: {level}", new_text, count=1, flags=re.M)
            new_text = re.sub(r"(budget: DMG \w+ at level )\d+", rf"\g<1>{level}", new_text)
            new_text = re.sub(r"Milestone: level \d+ at the end of this card\.",
                              f"No level-up this card (the party starts at level {level}; leveling follows the interview's level plan).", new_text)
        writes[card] = (f, new_text, sp, new_stext)
    for c, (f, nt, sp, ns) in writes.items():
        pass
    out = [f"Rescale to party level {level} (party of {size}):"] + [f"  {p}" for p in plan]
    if problems:
        out += ["NOT DONE (design calls / locks):"] + [f"  {p}" for p in problems]
    if not apply:
        return "\n".join(out), 1 if problems else 0
    if problems:
        return "\n".join(out) + "\nNothing written: fix the items above first.", 1
    arch = P["archive"] / f"rescale_before_{datetime.now():%Y%m%d-%H%M%S}"
    (arch / "cards").mkdir(parents=True); (arch / "sealed").mkdir()
    for c, (f, nt, sp, ns) in writes.items():
        shutil.copyfile(f, arch / "cards" / f.name)
        if sp.exists():
            shutil.copyfile(sp, arch / "sealed" / sp.name)
    plan_md = P["builder"] / "plan.md"
    if plan_md.exists():
        shutil.copyfile(plan_md, arch / "plan.md")
        t = plan_md.read_text(encoding="utf-8")
        nt2 = re.sub(r"levels? \d+ to \d+", f"party level {level} throughout", t, count=1)
        if nt2 != t:
            atomic_write_text(plan_md, nt2)
    for c, (f, nt, sp, ns) in writes.items():
        atomic_write_text(f, nt)
        if sp.exists():
            atomic_write_text(sp, ns)
    errs = {c: validate(root, c) for c in writes}
    out.append(f"Old cards archived in {arch.relative_to(P['root'])}/")
    bad = {c: e for c, e in errs.items() if e}
    for c in sorted(errs):
        out.append(f"  card {c}: {'OK' if not errs[c] else 'PROBLEMS: ' + '; '.join(errs[c])}")
    atomic_write_text(P["builder"] / "rescale_report.md", "\n".join(out) + "\n")
    return "\n".join(out), 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("plan", "apply"):
        s = sub.add_parser(n); s.add_argument("--level", type=int, required=True)
    a = ap.parse_args(argv)
    lo, hi = D.LEVEL_RANGE
    if not lo <= a.level <= hi:
        raise SystemExit(f"ERROR: level {a.level} outside the tables ({lo}-{hi})")
    txt, rc = run(campaign_root(a.root), a.level, a.cmd == "apply")
    print(txt)
    return rc


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

