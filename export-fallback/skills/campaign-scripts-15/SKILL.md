---
name: campaign-scripts-15
description: Packed source of the Campaign Builder scripts, part 15 of 20. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 15 of 20)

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

<!-- FILE: scripts/qa_run.py sha256=20d439bb6670ad61ff919577acf062f5b875e2d2944197045128e4b64d3ebd31 -->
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
    for f in P["cards"].glob("card_[0-9][0-9].md"):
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

    from plan_cards import fight_budget, front_matter, sealed_sections, budget_size  # noqa
    fm = front_matter(card_text)
    fights = []
    for h, body in sealed_sections(sealed_text).items():
        m = re.search(r"^fight: (\{.*\})\s*$", body, re.M)
        if m:
            b = fight_budget(json.loads(m.group(1)), int(fm["party_level"]), budget_size(root))  # 0.2.10 M2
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
    # 0.2.4 opening hook (owner, in chat 1:16 PM): turn 1 must orient the player from the card's Party goal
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

    # 0.2.4 campaign ending (owner, 1:23 PM): the final card's last reply is the closing epilogue + the choice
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

<!-- FILE: scripts/reply_check.py sha256=06449b4e1be0d093f78516ec07129c895e1c2464ce52a2f3420a27ab4d4e4040 -->
~~~~~~python
#!/usr/bin/env python3
"""Check a DM reply BEFORE it is sent (or recorded): the status block and the roll ids it cites. Read-only except `--commit`.

  reply_check.py --root R check --file reply.txt [--kind play|talk|fight-round|fight-auto|epilogue|...] [--commit]
      0.2.8: warns when narration names a time of day the clock does not show, or a night passed with no rest/clock (M5);
      --kind epilogue refuses a dead PC written as a survivor (M7) and warns outside 200-400 words (m33).
      0.2.7: also refuses sealed heading ids (FIGHT_02_C, SCENE_01_1) or the word "sealed" in the player text, and roll ids that
      were voided (dice.py void). Word caps per kind are WARNINGS: play 300, talk 120, fight-round 450, fight-auto 900.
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
             re.compile(rf"^([A-Z][\w' -]* \d+/\d+( \(drained \d+\))?( \(\+\d+ temp\))?( \(dead\)| \(dying\)| \(stable\))?( HD \d+/\d+)? · )+{COIN}$"),  # 0.2.8 M1/m21/m22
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


SEALED_ID = re.compile(r"\b(?:FIGHT|SCENE|CLUE|SECRET|NPC_SECRET|TWIST|REVEAL|STAGE)_[0-9]{2}(?:_[A-Z0-9]+)*\b")
WORD_CAPS = {"play": 300, "talk": 120, "can_i": 120, "fight-round": 450, "fight": 450, "fight-auto": 900, "epilogue": 400}
WORD_MIN = {"epilogue": 200}  # 0.2.8 m33: an epilogue (a TPK ending too) is 200-400 words
TIME_WORDS = [  # 0.2.8 M5: narration that names a time of day the clock does not show. 0.2.9: (label, words, clock labels that fit)
    ("dawn", r"\b(at dawn|dawn breaks|first light|sunrise|the sun rises|the sky (?:turns|goes|greys|grays|pales)(?: \w+)?(?: gr[ae]y)?)\b", {"dawn", "morning"}),
    ("before dawn", r"\b(before dawn|just before dawn|the small hours)\b", {"night", "dawn"}),
    ("night", r"\b(midnight|long after dark|in the dead of night|under the stars|moonlit)\b", {"night"}),
    ("dusk", r"\b(at dusk|dusk falls|sunset|the sun sets|twilight falls)\b", {"dusk"}),
    ("midday", r"\b(noon|midday sun|high noon)\b", {"midday"}),
    # 0.2.12 (easy M5 misses): an hour window (start, end) on the 24 h clock instead of clock labels
    ("near midday", r"\b(close to (?:midday|noon)|nearly (?:midday|noon)|almost (?:midday|noon)|near(?:ly)? noon|towards? (?:midday|noon))\b", [(10.0, 12.5)]),
    ("a low sun", r"\b(the sun (?:hangs |sits |is |was |rides |sinks |hung |sat )?low|sun low|low sun|low and red|lengthening shadows|long shadows)\b", [(5.0, 7.5), (16.5, 20.0)]),
]


def _fits(fits, hour, now):
    """0.2.12: a clock-label set, or a list of (start, end) hour windows."""
    if isinstance(fits, (set, frozenset)):
        return now in fits
    h = hour % 24
    return any(a <= h < b for a, b in fits)


# 0.2.12 (easy M5): "Sunset is about two hours off" / "dawn is still hours away" talk about later, not now
LATER = re.compile(r"^\W*(?:is|are|was|lies|sits)?\s*(?:still\s+)?(?:about\s+|around\s+|maybe\s+|some\s+|nearly\s+|at least\s+)?"
                   r"(?:(?:an?|one|two|three|four|five|six|\d+|a few|a couple of|several|half an?)\s+(?:hours?|days?)|hours|far|a long way)\s+"
                   r"(?:off|away|from now|out|to go|yet)\b", re.I)
# 0.2.12 (easy B3): explaining a rule ("those come back after a long rest") is not narration of a night passing
GENERIC = re.compile(r"\b(after (?:a|your|their) (?:long|short) rest|comes? back|recovers?|regains?|once you|if you|when you|until you|"
                     r"needs? (?:a|to)|requires?|you'?ll need|that'?s what)\b", re.I)
# 0.2.9 (easy M5): a time word about the future or a habit ("the fair opens at dusk", "bees settle at dusk") is not narration of now
FUTURE = re.compile(r"\b(will|'ll|shall|going to|plan(?:s|ned)? to|until|till|by|tonight|tomorrow|opens?|starts?|begins?|settles?|"
                    r"would|could|should|might|if|once|let'?s|wants? to|ready to|intends? to|first|rest first|"  # 0.2.12 (N5): plans and orders

                    r"every|each|usually|always|expects?|wait(?:s|ing)? for|meet(?:s)? (?:you|them|us)?)\b", re.I)
NEGATION = re.compile(r"\b(not|no|never|isn'?t|aren'?t|wasn'?t|can'?t|cannot|won'?t|without|yet)\b|n't\b", re.I)
OVERNIGHT = re.compile(r"\b(next morning|the morning after|wake (?:at|to|with) (?:dawn|first light)|after (?:a|the) night'?s? (?:sleep|rest)|"
                       r"sleep through the night|well[- ]rested|a full night'?s? (?:sleep|rest)|they make camp for the night|"
                       r"the (?:rest of the )?night passes|the night wears on|by morning)\b", re.I)  # 0.2.9: + "the rest of the night passes"
SURVIVOR = re.compile(r"\b(leave|leaves|left together|ride|rides|rode|walk|walks|walked|return|returns|returned|home|survive|survives|survived|"
                      r"goes on|go on|lives on|settles?|together)\b", re.I)
FALLEN = re.compile(r"\b(dead|died|fallen|fell|killed|grave|buried|burial|mourn\w*|memory|remember\w*|ashes|body|cairn|lost|"
                    r"plaque|carved|engraved|inscribed|statue|shrine|toasts?|honou?r\w*|memorial|tomb|epitaph|monument|candle|lament|elegy)\b", re.I)  # 0.2.12 (easy B2)
MEMORIAL_OF = r"'s\s+(?:name|grave|memory|honou?r|plaque|stone|cairn|ashes|blade|sword|shield|staff|bow|cloak|ring|tomb|statue|song)"


def spoiler_problems(reply):
    """0.2.7 (playtest brutal B10): DM-side ids and the word 'sealed' never reach the player."""
    body, _ = split_status(reply)
    out = [f"'{m}' is a sealed heading id: describe what the player sees instead" for m in sorted(set(SEALED_ID.findall(body)))]
    # 0.2.9 (easy N10): "sealed with the guild's mark" is fine; only DM-side uses are refused
    if re.search(r"\bsealed\s+(block|heading|section|card|notes?|text|files?|lines?|ids?|lore|fight|stage|secret)s?\b|\b(?:the|in|from) sealed\b(?!\s+(?:with|by|in|shut|tight|behind|away|up|off))", body, re.I):
        out.append("the word 'sealed' is DM-side wording here: say what happens in the story instead")
    return out


def void_problems(root, reply):
    from dice import voided  # noqa
    vd = voided(root)
    return [f"R-{n:04d} was voided ({vd[f'R-{n:04d}']}); cite the new roll" for n in cited_ids(reply) if f"R-{n:04d}" in vd]


def word_count(reply):
    """0.2.9: words of the reply body (status block left out when present; the Rolls line never counts)."""
    body, sl = split_status(reply)
    if not (len(sl) == 3 and STATUS_RE[0].match(sl[0].rstrip())):
        body = reply  # no status block: count everything (N-R3-9: it said 0 words)
    body = "\n".join(l for l in body.splitlines() if not re.match(r"^\s*\**Rolls?\b", l, re.I))
    return len(re.findall(r"[A-Za-z0-9']+", re.sub(r"\bR-\d{4}\b", "", body)))


def word_warnings(reply, kind):
    n = word_count(reply)  # roll ids and the Rolls line never count (0.2.8 m32; 0.2.9)
    cap = WORD_CAPS.get(kind)
    out = [f"WARNING: {n} words; the cap for '{kind}' replies is {cap} (cut recaps, keep every roll cited)"] if cap and n > cap else []
    if kind in WORD_MIN and n < WORD_MIN[kind]:
        out.append(f"WARNING: {n} words; an epilogue is {WORD_MIN[kind]}-{cap} words (CB-DM-CAMPAIGN-END), a party wipe too")
    return out


def _sentence_start(text, i):
    j = max(text.rfind(".", 0, i), text.rfind("!", 0, i), text.rfind("?", 0, i), text.rfind("\n", 0, i))
    return j + 1


def _sentence(text, i):
    a = _sentence_start(text, i)
    ends = [k for k in (text.find(".", i), text.find("!", i), text.find("?", i), text.find("\n", i)) if k != -1]
    return text[a:min(ends) if ends else len(text)]


TRAVEL_WORDS = re.compile(r"\b(half a day|a full day|a day|an hour|half an hour|a couple of hours|a few hours|(\d+|two|three|four|five|six|seven|eight|nine|ten|twelve) (hours?|days?))'?s?\s+"
                          r"(walk|ride|march|journey|travel|trek|drive|hike|sail|on the road|by cart|on foot|in the saddle)\b", re.I)
WORD_N = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12}


def travel_hours(phrase):
    """(low, high) hours a duration phrase means."""
    p = phrase.lower()
    if p.startswith("half a day"):
        return 4, 7
    if p.startswith(("a full day", "a day")):
        return 7, 12
    if p.startswith("half an hour"):
        return 0.4, 0.6
    if p.startswith("an hour"):
        return 0.75, 1.5
    if p.startswith("a couple of hours"):
        return 1.5, 2.5
    if p.startswith("a few hours"):
        return 2, 5
    m = re.match(r"(\d+|\w+) (hours?|days?)", p)
    n = int(m.group(1)) if m.group(1).isdigit() else WORD_N.get(m.group(1), 0)
    return (n * 0.8, n * 1.25) if m.group(2).startswith("hour") else (n * 7, n * 12)


def travel_warnings(root, reply):
    """0.2.9 (easy N12): a travel duration in the prose must match the ride-time chart leg being travelled (or just finished)."""
    body, _ = split_status(reply)
    loc = ((read_json(paths(root)["state"], {}) or {}).get("location") or {})
    leg = loc.get("travel_position") or loc.get("last_leg")
    try:
        import traveltime as TT
        chart = TT.rows(root)
    except Exception:  # noqa: BLE001
        chart = []
    if not leg and not chart:
        return []
    here = str(loc.get("place") or "")
    out = []
    for m in TRAVEL_WORDS.finditer(body):
        lo, hi = travel_hours(m.group(0))
        sent = _sentence(body, m.start()).lower()
        modes = [md for md, rx in (("foot", r"\b(on foot|walk|march|hike|trek)"), ("horse", r"\b(ride|in the saddle|horse)"), ("cart", r"\b(cart|drive|wagon)"))
                 if re.search(rx, m.group(0).lower())] or ["foot", "horse", "cart"]
        # 0.2.12 (easy B1 / hard / normal): match the leg the sentence is about: a chart place it names, else any leg from here
        named = sorted({p for r_ in chart for p in r_[:2] if re.search(rf"\b{re.escape(p.lower())}\b", sent)})
        cands = []
        for r_ in chart:
            ends = {r_[0].lower(), r_[1].lower()}
            if named:
                hit = [p for p in named if p.lower() in ends]
                if hit and (here.lower() in ends or len(hit) == 2):
                    cands.append(r_)
            elif here.lower() in ends:
                cands.append(r_)
        def hrs(r_):
            return [TT.to_hours(r_[2 + TT.MODES.index(md)]) for md in modes if r_[2 + TT.MODES.index(md)] != "-"]
        if cands:
            if any(lo <= h <= hi for r_ in cands for h in hrs(r_)):
                continue
            if not named and leg and lo <= leg["hours_total"] <= hi:
                continue
            r0 = cands[0]
            out.append(f"WARNING: the reply says '{m.group(0)}' but the chart has {r0[0]} <-> {r0[1]} at "
                       f"{', '.join(f'{md} {r0[2 + TT.MODES.index(md)]}' for md in modes if r0[2 + TT.MODES.index(md)] != '-')}; use the chart's time")
        elif leg and not named:
            want = leg["hours_total"]
            if not (lo <= want <= hi):
                out.append(f"WARNING: the reply says '{m.group(0)}' but the leg {leg['route']} is {want:g} h on the ride-time chart; use the chart's time")
    return out


def clock_warnings(root, reply, kind="play"):
    """0.2.8 M5: the story and the clock must agree. Warnings, not refusals (a character may talk about dawn)."""
    body, _ = split_status(reply)
    st = read_json(paths(root)["state"], {}) or {}
    loc = st.get("location") or {}
    if not loc:
        return []
    from campaign import time_label  # noqa
    now = time_label(loc.get("hour", 12))
    out = []
    for label, rx, fits in TIME_WORDS:
        if _fits(fits, loc.get("hour", 12), now):
            continue
        hit = None
        for m in re.finditer(rx, body, re.I):
            sent = _sentence(body, m.start())
            before = sent[:m.start() - _sentence_start(body, m.start())]
            if FUTURE.search(before) or NEGATION.search(before):
                continue  # 0.2.9: future, habit or negated
            if LATER.search(sent[m.end() - _sentence_start(body, m.start()):]):
                continue  # 0.2.12: "sunset is about two hours off"
            if re.search(rf"\b{now}\b", body[m.end():], re.I):
                continue  # 0.2.9 (hard N10): a recap that ends at the clock's time ("before noon ... arrive in the afternoon")
            hit = m; break
        if hit:
            out.append(f"WARNING: the reply narrates {label} but the clock says {now}; advance the clock (clock / rest) or change the words")
            break
    ov = next((m for m in OVERNIGHT.finditer(body) if not NEGATION.search(_sentence(body, m.start()))
               and not GENERIC.search(_sentence(body, m.start()))
               and not FUTURE.search(body[_sentence_start(body, m.start()):m.start()])), None)
    if ov:
        led = read_jsonl(ledger_path(root))
        prev = next((x.get("clock_hours") for x in reversed(led) if x.get("clock_hours") is not None), None)
        if prev is None or loc.get("clock_hours", 0) - prev < 6:
            if kind != "epilogue":  # 0.2.9 (normal N4/N5): negated text skips the overnight check
                out.append("WARNING: the reply says a night passed (or they rested), but the clock has not moved a night's worth: "
                           "run campaign.py rest long (or clock) first; if the rest was refused, narrate no overnight")
            else:  # 0.2.12 (easy B4): an epilogue's time words are compared with the clock too
                out.append(f"WARNING: the epilogue says '{ov.group(0)}' but the clock still says Day {loc.get('day')} {now}; advance the clock first "
                           "(campaign.py clock HOURS) or keep the epilogue to the same day")
    return out


def epilogue_problems(root, reply):
    """0.2.8 M7: an epilogue never sends a dead PC home with the survivors."""
    body, _ = split_status(reply)
    st = read_json(paths(root)["state"], {}) or {}
    dead = [c["name"] for c in st.get("party", []) if any(str(x).strip().lower() == "dead" for x in c.get("conditions", []))]
    dead += [f["name"] for f in st.get("fallen", []) if f.get("dead", True)]
    living_first = {c["name"].split()[0] for c in st.get("party", []) if c["name"] not in dead}
    dead += [n.split()[0] for n in list(dead) if " " in n and n.split()[0] not in living_first]  # 0.2.9 (easy M7): the first name alone
    out = []
    for c in st.get("party", []):  # 0.2.12 (normal W5 / M7): a PC dying at 0 HP can't act in the epilogue
        conds = [str(x).strip().lower() for x in c.get("conditions", [])]
        if c.get("hp", {}).get("cur", 1) <= 0 and "dead" not in conds and "stable" not in conds:
            out.append(f"{c['name']} is dying (0 HP, death saves still running): roll the death saves (campaign.py death-save) or stabilize "
                       f"{c['name']} before the epilogue, then write what really happened")
    for sent in re.split(r"(?<=[.!?])\s+|\n+", body):
        for n in dead:
            if re.search(rf"\b{re.escape(n)}{MEMORIAL_OF}", sent, re.I):
                continue  # 0.2.12 (easy B2): "a plaque with Tamsin's name" is a memorial, not a survivor
            if re.search(rf"\b{re.escape(n)}\b", sent) and SURVIVOR.search(sent) and not FALLEN.search(sent):
                out.append(f"{n} is dead but this sentence reads as a survivor: '{sent.strip()[:100]}' (say fallen, or leave the name out)")
    return sorted(set(out))


def check_reply(root, reply):
    from campaign import status_block  # noqa
    npcs = (read_json(paths(root)["npc_shared"], {"npcs": []}) or {"npcs": []})["npcs"]
    expected = status_block(read_json(paths(root)["state"]), npcs)
    lo, hi = window(root)
    return status_problems(reply, expected) + roll_problems(reply, lo, hi) + spoiler_problems(reply) + void_problems(root, reply), hi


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
    for w_ in word_warnings(reply, a.kind) + clock_warnings(root, reply, a.kind) + travel_warnings(root, reply):
        print(w_)
    if a.kind == "epilogue":
        problems = problems + epilogue_problems(root, reply)
        if word_count(reply) < WORD_MIN["epilogue"]:  # 0.2.9 (N-R3-9): a short epilogue is a problem, not only a warning
            problems.append(f"the epilogue is {word_count(reply)} words; it must be {WORD_MIN['epilogue']}-{WORD_CAPS['epilogue']} (CB-DM-CAMPAIGN-END)")
    if problems:
        print("PROBLEMS (fix the reply, do not send it):")
        for p in problems:
            print(f"  - {p}")
        return 3
    if a.commit:
        st_ = read_json(paths(root)["state"], {}) or {}
        append_jsonl(ledger_path(root), {"at": now_iso(root), "rolls_upto": hi, "kind": a.kind, "cited": cited_ids(reply),
                                         "clock_hours": (st_.get("location") or {}).get("clock_hours")})
    print(f"reply OK ({len(cited_ids(reply))} fresh roll ids){'; committed' if a.commit else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

