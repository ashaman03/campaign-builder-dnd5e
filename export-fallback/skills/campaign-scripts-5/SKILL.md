---
name: campaign-scripts-5
description: Packed source of the Campaign Builder scripts, part 5 of 14. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 5 of 14)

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

<!-- FILE: scripts/lifecycle.py sha256=091c09dbd58ddf1790be3a5db97953b19b2a7068f5aba286758cf29dfa0a4f2a -->
~~~~~~python
#!/usr/bin/env python3
"""Builder lifecycle journal (builder/lifecycle.json). Every step is idempotent; on wake, `resume`
says what to do next. Steps: AWAIT_HANDOFF -> VALIDATED -> REVISING -> REVISED -> QA -> QA_PASSED -> SPAWNING -> DM_ACTIVE.
SPAWNING and DM_ACTIVE are written ONLY by `spawn_dm.py confirm-created` after the bot really exists; `step` refuses them.

  lifecycle.py init --campaign-id ID --cards 3
  lifecycle.py receive --card 01        validates handoff_01 (.done required); on pass writes .ack and prints ACK line
  lifecycle.py step STEP --card NN [--loops N] [--bot NAME]
  lifecycle.py rollback --to QA --card NN --reason "..." [--park-bot] [--allow-state-changes] [--extra-loop "WHO approved, WHEN"]
        sanctioned undo: moves a card back to the QA stage; archives (never deletes) dm/dmNN and the old journal.
        From QA_FAILED after the 2 allowed QA loops, it needs --extra-loop (the owner's approval, in words) and then grants
        2 fresh QA loops; the approval text is written into the journal.
  lifecycle.py resume                   prints the next action (never acts twice)
  lifecycle.py status
  lifecycle.py campaign-end --choice extend|new ... [--options fresh|party|universe (combos with commas) --years +N --party-mode keep|restart --level N ...]
        (0.2.5) `new` with --options carries what the player picked into a new campaign folder (see new_campaign.py)
  lifecycle.py new-campaign-check --options party,universe [--chat-messages N --old-share PCT]   run it myself or create a fresh builder bot?
  lifecycle.py name --title "The Salt Road" [--confirmed]    the builder's profile name, "Campaign Builder for D&D 5e - <title>"; logged in lifecycle.json
  lifecycle.py resume [--as-bot ID]                       says STOP if this campaign was handed to another builder bot
"""
import argparse
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_json, campaign_root, now_iso, paths, read_json  # noqa: E402

ORDER = ["EXTENDED", "PLANNED", "REVISING", "REVISED", "QA", "QA_FAILED", "QA_PASSED", "SPAWNING", "DM_ACTIVE",
         "AWAIT_HANDOFF", "VALIDATED", "HANDOFF_REJECTED", "FINALE"]
CONFIRM_ONLY = {"SPAWNING", "DM_ACTIVE"}  # written by spawn_dm.py confirm-created, after the bot exists
ROLLBACK_FROM = {"QA_PASSED", "QA_FAILED", "SPAWNING", "DM_ACTIVE", "AWAIT_HANDOFF"}
NEXT = {
    None: {"PLANNED"},
    "PLANNED": {"QA"},
    "REVISING": {"REVISED"},
    "REVISED": {"QA"},
    "QA": {"QA_PASSED", "QA_FAILED"},
    "QA_FAILED": {"REVISING", "QA", "BLOCKED_ON_PLAYER"},
    "QA_PASSED": {"SPAWNING"},
    "SPAWNING": {"DM_ACTIVE"},
    "DM_ACTIVE": {"AWAIT_HANDOFF"},
    "AWAIT_HANDOFF": {"VALIDATED", "HANDOFF_REJECTED"},
    "HANDOFF_REJECTED": {"VALIDATED", "HANDOFF_REJECTED"},
    "VALIDATED": {"REVISING", "FINALE"},
    "ROLLBACK": {"QA"},
    "BLOCKED_ON_PLAYER": {"REVISING", "QA"},
    "FINALE": {"EXTENDED"},
    "EXTENDED": {"REVISING"},
}
MAX_QA_LOOPS = 2


def load(root):
    lc = read_json(paths(root)["lifecycle"])
    if lc is None:
        raise SystemExit("ERROR: no lifecycle.json; run init")
    return lc


def last(lc):
    return lc["journal"][-1] if lc["journal"] else None


def qa_fails(lc, card):
    """QA_FAILED entries for the card since its last owner-approved extra loop (a rollback with --extra-loop starts a fresh count)."""
    n = 0
    for j in lc["journal"]:
        if j["card"] != card:
            continue
        if j["step"] == "ROLLBACK" and j.get("extra_loop_approval"):
            n = 0
        elif j["step"] == "QA_FAILED":
            n += 1
    return n


def add_step(root, step, card, **extra):
    lc = load(root)
    prev = last(lc)
    prev_step = prev["step"] if prev else None
    if prev and prev_step == step and prev["card"] == card:
        return lc, False  # idempotent: already recorded
    if step not in NEXT.get(prev_step, set()):
        raise SystemExit(f"ERROR: illegal step {prev_step} -> {step} (card {card})")
    if step == "QA_FAILED":
        extra["loops"] = qa_fails(lc, card) + 1
    entry = {"step": step, "card": card, "at": now_iso(root)}
    entry.update({k: v for k, v in extra.items() if v is not None})
    lc["journal"].append(entry)
    if step == "DM_ACTIVE":
        if lc.get("active_dm"):
            lc["parked_dms"].append(lc["active_dm"]["bot"])
        lc["active_dm"] = {"card": card, "bot": extra.get("bot") or f"dm{card}", "started": entry["at"],
                           "confirmed": bool(extra.get("confirmed"))}
    atomic_write_json(paths(root)["lifecycle"], lc)
    return lc, True



def campaign_end(root: Path, choice: str, reason: str, add: int = 3, new_id: str | None = None) -> str:
    """0.2.4 (player request): after the final DM's closing epilogue the player picks
    (1) extend = keep going: more cards in THIS campaign, built on its current party, state and world;
    (2) new = start a new campaign: a new campaign root and the whole process from the interview.
    The old campaign's files are never deleted or moved."""
    lc = load(root)
    step, card = last(lc)["step"], last(lc)["card"]
    n = int(lc["cards_total"])
    if not (int(card) >= n and step in ("VALIDATED", "FINALE")):
        raise SystemExit(f"ERROR: the campaign has not reached its ending (now {step} card {card}, cards_total {n}); "
                         "campaign-end is only for after the final card's handoff is validated")
    if step == "VALIDATED":
        add_step(root, "FINALE", card, reason="final handoff validated")
    try:  # 0.2.5: always export the world bible at campaign end (a new file under export/; never edits anything), in case option 3 is picked later
        import lore_export as LE
        b_ = LE.build(root); old_b = LE.latest_bible(root)
        if old_b is None or read_json(old_b).get("source") != b_["source"]:
            LE.write_bible(root, b_)
    except SystemExit as e:
        print(f"WARN: world bible not exported: {e}", file=sys.stderr)
    end = paths(root)["builder"] / "campaign_end.json"
    rec = {"choice": choice, "reason": reason, "at": now_iso(root), "from_cards_total": n}
    if choice == "extend":
        if add < 1:
            raise SystemExit("ERROR: --add must be 1 or more")
        lc = load(root)
        lc["cards_total"] = n + add
        atomic_write_json(P_life(root), lc)
        add_step(root, "EXTENDED", card, reason=f"player chose keep going (+{add} cards): {reason}")
        rec.update({"new_cards_total": n + add})
        msg = (f"EXTENDED: cards_total {n} -> {n + add}. Write cards {n + 1:02d}..{n + add:02d} with the builder's "
               f"plan-and-cards step, built on this campaign's party, state and world; then step REVISING --card {n + 1:02d} "
               "and run the normal loop. This campaign's files stay as they are.")
    else:
        nid = new_id or f"{lc['campaign_id']}-2"
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", nid):
            raise SystemExit(f"ERROR: bad new campaign id {nid!r}")
        new_root = root.parent / nid
        if new_root.exists():
            raise SystemExit(f"ERROR: {new_root} already exists; pick another --new-id (nothing is overwritten)")
        from cb_common import ensure_layout
        P_new = ensure_layout(new_root)  # the standard campaign layout; no lifecycle yet (init writes it after the plan)
        atomic_write_json(P_new["builder"] / "previous_campaign.json",
                          {"previous_campaign": lc["campaign_id"], "previous_root": str(root), "created_at": now_iso(root),
                           "reason": reason})
        rec.update({"new_campaign_id": nid, "new_root": str(new_root)})
        msg = (f"NEW CAMPAIGN {nid} at {new_root} (layout created, no lifecycle yet). Start the whole process from the interview "
               f"(Standard/Custom first), then `lifecycle.py --root {new_root} init --campaign-id {nid} --cards N`. "
               f"The old campaign {lc['campaign_id']} is kept untouched at {root}.")
    old_rec = read_json(end) if end.exists() else []
    old_rec.append(rec)
    atomic_write_json(end, old_rec)
    return msg


def campaign_end_new_options(root, a):
    """`campaign-end --choice new --options ...`: the whole carry-over (new_campaign.create). The old folder stays read-only."""
    import types
    lc = load(root)
    step, card = last(lc)["step"], last(lc)["card"]
    if not (int(card) >= int(lc["cards_total"]) and step in ("VALIDATED", "FINALE")):
        raise SystemExit("ERROR: the campaign has not reached its ending")
    if step == "VALIDATED":
        add_step(root, "FINALE", card, reason="final handoff validated")
    from new_campaign import create
    ns = types.SimpleNamespace(options=a.options, old_root=str(root), source_folder=None, new_id=a.new_id or f"{lc['campaign_id']}-2", new_root=None,
                               party_mode=a.party_mode, level=a.level, dead=a.dead, years=a.years, party_role=a.party_role, idea_text=a.idea_text,
                               decision=a.decision, left=a.left, reason=a.reason, chat_messages=a.chat_messages, old_share=a.old_share, scratch=None)
    new, chk, notes, ug, _ = create(ns)
    end = paths(root)["builder"] / "campaign_end.json"
    old_rec = read_json(end) if end.exists() else []
    old_rec.append({"choice": "new", "options": a.options, "reason": a.reason, "at": now_iso(root), "new_campaign_id": ns.new_id, "new_root": str(new),
                    "decision": chk["decision"]})
    atomic_write_json(end, old_rec)
    print(f"NEW CAMPAIGN {ns.new_id} at {new}. TELL THE PLAYER: {chk['line']}")
    for n in notes: print(f"  {n}")
    print("next: " + ("`new_campaign.py --root NEW package-build`, then `request-bot` (a fresh builder runs it; the player only opens the bot you name)"
                      if chk["decision"] == "new_builder" else "run the interview in the new folder (`interview.py --root NEW prefill`)"))
    return 0


def P_life(root: Path) -> Path:
    return paths(root)["lifecycle"]

def resume(lc):
    j = last(lc)
    n = lc["cards_total"]
    if j is None:
        return "write plan and cards, then: step PLANNED --card 01"
    s, c = j["step"], j["card"]
    nxt = f"{int(c) + 1:02d}"
    if j.get("after_rollback"):
        return (f"card {c} was rolled back to QA ({lc['journal'][-2].get('reason', '')}); run QA from the start. "
                f"Re-prepare: `supplies.py pin --version <new>` if supplies changed, `plan_cards.py install ... --cards {c}` if the card "
                f"changed, then `qa_run.py prepare --card {c}` (QA is already journaled; it archives the old sandbox)")
    ad = lc.get("active_dm")
    if s in ("DM_ACTIVE", "AWAIT_HANDOFF", "SPAWNING") and ad and ad.get("card") == c and not ad.get("confirmed"):
        return (f"journal says DM for card {c} is active but no created bot was ever confirmed (older entry). Check the bot exists; "
                f"if it does not, run `lifecycle.py rollback --to QA --card {c} --reason \"bot was never created\"`, then QA and spawn again")
    return {
        "PLANNED": f"run QA on card {c} (step QA --card {c})",
        "REVISING": f"finish revising card {c}, then step REVISED --card {c}",
        "REVISED": f"run QA on card {c}",
        "QA": f"QA on card {c} was interrupted; rerun it from the start",
        "QA_FAILED": (f"tell the player 'the next chapter needs a bit more work' and wait (QA failed {j.get('loops')} times). "
                      f"If the owner approves another loop: `lifecycle.py rollback --to QA --card {c} --reason \"<fixes made>\" "
                      f"--extra-loop \"<who approved, when>\"`"
                      if j.get("loops", 0) >= MAX_QA_LOOPS else f"fix card {c} or the DM brief, then QA again"),
        "BLOCKED_ON_PLAYER": "waiting on the player's guidance",
        "QA_PASSED": (f"`spawn_dm.py prepare --card {c}` (folder + kit only), create the bot ONCE, then "
                      f"`spawn_dm.py confirm-created --card {c} --bot-id <id>`"),
        "SPAWNING": f"check whether the bot for card {c} exists; if yes `spawn_dm.py confirm-created --card {c} --bot-id <id>`, else create it ONCE",
        "DM_ACTIVE": f"tell the player DM{int(c)} is ready, then step AWAIT_HANDOFF --card {c}",
        "ROLLBACK": f"card {c} was rolled back; run QA again (step QA --card {c})",
        "AWAIT_HANDOFF": f"idle until HANDOFF_READY for card {c} (or scan handoffs/ for handoff_{c}.done)",
        "HANDOFF_REJECTED": f"handoff {c} was rejected; ask DM{int(c)} to fix state and rewrite (BLOCKED path)",
        "VALIDATED": (f"finale: the final DM writes the closing epilogue and asks (1) keep going / (2) new campaign (CB-DM-CAMPAIGN-END); "
                          f"step FINALE --card {c}, then `lifecycle.py campaign-end --choice extend|new ...`" if int(c) >= n else f"revise card {nxt} (step REVISING --card {nxt})"),
        "FINALE": ("campaign complete: the final DM's closing epilogue asked the player (1) keep going or (2) start a new campaign. "
                   "(1) `lifecycle.py campaign-end --choice extend --add N --reason \"<player's words>\"` adds N cards to THIS campaign; "
                   "(2) offer the options (new_campaign.py menu: new world / same party / same world another time / mix / free text), then "
                   "`lifecycle.py campaign-end --choice new --options <fresh|party|universe,...> --new-id <id> ...` carries the pick into a NEW folder "
                   "and restarts from the interview with carried answers pre-filled. Nothing of the old campaign is deleted or edited"),
        "EXTENDED": f"write and install the new cards {int(c) + 1:02d}..{n:02d}, then step REVISING --card {int(c) + 1:02d}",
    }[s]


def rollback(root, to, card, reason, park_bot=False, allow_state_changes=False, extra_loop=None):
    """Sanctioned undo for a card that moved past QA by mistake (for example, no bot was ever created).
    Archives dm/dmNN and the journal; deletes nothing. Refuses when a DM has really played."""
    import shutil
    from datetime import datetime
    if to != "QA":
        raise SystemExit("ERROR: rollback only supports --to QA")
    if not (reason or "").strip():
        raise SystemExit("ERROR: --reason is required (it goes in the journal)")
    P = paths(root)
    lc = load(root)
    j = last(lc)
    if j is None or j["card"] != card:
        raise SystemExit(f"ERROR: last journal entry is for card {j and j['card']}, not {card}")
    if j["step"] == "QA" and len(lc["journal"]) > 1 and lc["journal"][-2]["step"] == "ROLLBACK":
        return None, "already rolled back; run QA"
    if j["step"] not in ROLLBACK_FROM:
        raise SystemExit(f"ERROR: cannot roll back from {j['step']} (allowed from {', '.join(sorted(ROLLBACK_FROM))})")
    extra_loop = (extra_loop or "").strip() or None
    if j["step"] == "QA_FAILED" and qa_fails(lc, card) >= MAX_QA_LOOPS and not extra_loop:
        raise SystemExit(f"ERROR: card {card} has used its {MAX_QA_LOOPS} QA loops. Another loop needs the owner's approval: "
                         "rerun with --extra-loop \"<who approved it and when>\" (it is written into the journal). "
                         "Otherwise tell the player 'the next chapter needs a bit more work' and wait.")
    if extra_loop and j["step"] != "QA_FAILED":
        raise SystemExit("ERROR: --extra-loop only applies when the card's last step is QA_FAILED")
    hdir = P["handoffs"]
    if any((hdir / f"handoff_{card}{ext}").exists() for ext in (".json", ".done", ".json.tmp", ".ack")):
        raise SystemExit(f"ERROR: handoff files exist for card {card}; a DM has played it. Not rolling back.")
    ad = lc.get("active_dm") or {}
    mine = ad.get("card") == card
    if mine and ad.get("confirmed") and not park_bot:
        raise SystemExit(f"ERROR: bot {ad.get('bot')} was confirmed as created. Pass --park-bot to park it, or leave it running.")
    if mine and not allow_state_changes:
        from cb_common import read_jsonl
        started = ad.get("started")
        newer = []
        for ln in read_jsonl(P["state_log"]):
            if ln.get("op") in ("init", "rebuild-party") or not started:
                continue
            try:
                if datetime.fromisoformat(ln["at"]) >= datetime.fromisoformat(started):
                    newer.append(ln["op"])
            except Exception:
                pass
        if newer:
            raise SystemExit(f"ERROR: state changed after the DM started ({len(newer)} changes, e.g. {newer[0]}). "
                             "Pass --allow-state-changes only if you will review state.json first.")
    arch = P["archive"] / f"rollback_{card}_{datetime.now():%Y%m%d-%H%M%S}"
    arch.mkdir(parents=True, exist_ok=False)
    atomic_write_json(arch / "lifecycle_before.json", lc)
    moved = []
    d = P["dm"] / f"dm{card}"
    if d.exists():
        shutil.move(str(d), str(arch / f"dm{card}"))
        moved.append(f"dm/dm{card}")
    if mine:
        if ad.get("confirmed"):
            lc["parked_dms"].append(ad["bot"])
        lc["active_dm"] = None
    now = now_iso(root)
    entry = {"step": "ROLLBACK", "card": card, "at": now, "from": j["step"], "to": "QA", "reason": reason.strip(),
             "archive": str(arch), "archived": moved}
    if extra_loop:
        entry["extra_loop_approval"] = extra_loop
    lc["journal"].append(entry)
    lc["journal"].append({"step": "QA", "card": card, "at": now, "after_rollback": True})
    atomic_write_json(P["lifecycle"], lc)
    atomic_write_json(arch / "note.json", {"reason": reason.strip(), "from": j["step"], "archived": moved, "at": now,
                                           "extra_loop_approval": extra_loop})
    return arch, (f"rolled card {card} back from {j['step']} to QA; archived {moved or 'nothing'} in {arch}"
                  + (f"; extra QA loops granted ({extra_loop})" if extra_loop else ""))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init"); i.add_argument("--campaign-id", required=True); i.add_argument("--cards", type=int, required=True)
    r = sub.add_parser("receive"); r.add_argument("--card", required=True)
    s = sub.add_parser("step"); s.add_argument("step", choices=sorted(set(ORDER) | {"BLOCKED_ON_PLAYER"}))
    rb = sub.add_parser("rollback"); rb.add_argument("--to", required=True); rb.add_argument("--card", required=True)
    rb.add_argument("--reason", required=True); rb.add_argument("--park-bot", action="store_true")
    rb.add_argument("--allow-state-changes", action="store_true")
    rb.add_argument("--extra-loop", default="", help="the owner's approval of one more QA round, in words (who, when)")
    s.add_argument("--card", required=True); s.add_argument("--loops", type=int); s.add_argument("--bot")
    s.add_argument("--reason")
    rs = sub.add_parser("resume"); rs.add_argument("--as-bot"); sub.add_parser("status")
    nc = sub.add_parser("new-campaign-check"); nc.add_argument("--options", default="fresh"); nc.add_argument("--chat-messages", type=int)
    nc.add_argument("--old-share", type=float); nc.add_argument("--mode", default="new-campaign", choices=["new-campaign", "mid-campaign"])
    nm = sub.add_parser("name"); nm.add_argument("--title", required=True); nm.add_argument("--confirmed", action="store_true"); nm.add_argument("--by", default="builder")
    ce = sub.add_parser("campaign-end", help="record the player's end-of-campaign choice after the closing epilogue")
    ce.add_argument("--choice", required=True, choices=["extend", "new"]); ce.add_argument("--reason", required=True)
    ce.add_argument("--add", type=int, default=3, help="extend: how many new cards to add (default 3)")
    ce.add_argument("--new-id", help="new: id of the new campaign (default <old-id>-2)")
    ce.add_argument("--options", help="new: fresh | party | universe, comma-separated combos (0.2.5)"); ce.add_argument("--years"); ce.add_argument("--party-mode", default="keep")
    ce.add_argument("--level", type=int, default=1); ce.add_argument("--dead", default="error"); ce.add_argument("--party-role"); ce.add_argument("--idea-text")
    ce.add_argument("--decision"); ce.add_argument("--chat-messages", type=int); ce.add_argument("--old-share", type=float); ce.add_argument("--left", type=float)
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    P = paths(root)
    if a.cmd == "init":
        if P["lifecycle"].exists():
            print("lifecycle.json exists; leaving it alone"); return 0
        pins = sorted(p_.name for p_ in P["supplies_pinned"].iterdir()) if P["supplies_pinned"].is_dir() else []
        atomic_write_json(P["lifecycle"], {"campaign_id": a.campaign_id, "cards_total": a.cards, "supplies_version": pins[-1] if len(pins) == 1 else None,
                                           "active_dm": None, "journal": [], "parked_dms": []})
        print("lifecycle initialised" + (f" (supplies {pins[0]} already pinned by the new-campaign package)" if len(pins) == 1 else "")); return 0
    if a.cmd == "status":
        lc = load(root)
        print(f"campaign {lc['campaign_id']} active_dm={lc['active_dm']} parked={lc['parked_dms']}")
        for j in lc["journal"][-8:]:
            print(f"  {j['at']} {j['step']} card {j['card']}")
        return 0
    if a.cmd == "resume":
        hf = read_json(P["builder"] / "builder_handoff.json")
        if hf and hf.get("state") == "HANDED_OFF" and (a.as_bot or "") != hf.get("bot"):
            print(f"STOP: this campaign was handed to builder bot {hf.get('bot')}. Do nothing here; point the player to that bot."); return 0
        print(resume(load(root))); return 0
    if a.cmd == "name":
        from new_campaign import build_name
        nm_ = build_name(a.title)
        lc = load(root)
        ren = lc.setdefault("renames", [])
        if not ren or ren[-1]["name"] != nm_ or (a.confirmed and ren[-1]["status"] != "applied"):
            ren.append({"at": now_iso(root), "title": a.title.strip(), "name": nm_, "status": "applied" if a.confirmed else "requested", "by": a.by})
            atomic_write_json(P["lifecycle"], lc)
        if a.confirmed:
            print(f"rename logged as applied: {nm_}")
        else:
            print(f"RENAME: set your profile name to '{nm_}' (name only; keep your description and title), then run this again with --confirmed")
        return 0
    if a.cmd == "new-campaign-check":
        from new_campaign import check
        import json as _j
        print(_j.dumps(check(root, [o.strip() for o in a.options.split(",")], a.chat_messages, a.old_share, a.mode), indent=2)); return 0
    if a.cmd == "campaign-end":
        if a.choice == "new" and a.options:
            return campaign_end_new_options(root, a)
        print(campaign_end(root, a.choice, a.reason, a.add, a.new_id)); return 0
    if a.cmd == "rollback":
        _, msg = rollback(root, a.to, a.card, a.reason, a.park_bot, a.allow_state_changes, a.extra_loop)
        print(msg); return 0
    if a.cmd == "step":
        if a.step in CONFIRM_ONLY:
            raise SystemExit(f"ERROR: {a.step} is written only by `spawn_dm.py confirm-created --card {a.card} --bot-id ID`, "
                             "after the bot really exists")
        _, added = add_step(root, a.step, a.card, loops=a.loops, bot=a.bot, reason=a.reason)
        print(f"{a.step} card {a.card}" + ("" if added else " (already recorded)")); return 0
    if a.cmd == "receive":
        from handoff import handoff_paths, validate  # noqa
        final, tmp, done, ack = handoff_paths(root, a.card)
        lc = load(root)
        if ack.exists():
            print(f"ACK campaign={lc['campaign_id']} card={a.card} (already acknowledged)"); return 0
        if not done.exists() or not final.exists():
            print(f"NOT READY: no trusted handoff for card {a.card} (.done marker missing); ignoring any .tmp"); return 3
        errs = validate(read_json(final), root)
        if errs:
            add_step(root, "HANDOFF_REJECTED", a.card, reason="; ".join(errs)[:500])
            # never delete: move the bad handoff to archive/ so the DM can write a corrected one
            arch = P["archive"]; arch.mkdir(parents=True, exist_ok=True)
            k = 1 + len(list(arch.glob(f"handoff_{a.card}.rejected_*.json")))
            os.replace(final, arch / f"handoff_{a.card}.rejected_{k}.json")
            os.replace(done, arch / f"handoff_{a.card}.rejected_{k}.done")
            print(f"HANDOFF REJECTED, no ACK sent (moved to archive/handoff_{a.card}.rejected_{k}.json):\n  "
                  + "\n  ".join(errs)); return 1
        add_step(root, "VALIDATED", a.card)
        line = f"ACK campaign={lc['campaign_id']} card={a.card}"
        ack.write_text(now_iso(root) + " " + line + "\n", encoding="utf-8")
        print(line); return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

<!-- FILE: scripts/lookup.py sha256=0a54bc482fc874ff5deeccc921227dddcee8eed32258071caab3d9edb40ad50c -->
~~~~~~python
#!/usr/bin/env python3
"""Returns ONE sealed section for the DM, and records that it was opened. The DM may only open headings
its own card points to (`lookup gm HEADING` lines in dm/dmNN/card.md).

  lookup.py --dm dm02 gm FIGHT_02_A
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import append_jsonl, atomic_write_json, campaign_root, now_iso, paths, read_json  # noqa: E402

POINTER = re.compile(r"lookup gm ([A-Z0-9_]+)")


def allowed(root, dm):
    card = paths(root)["dm"] / dm / "card.md"
    if not card.exists():
        raise SystemExit(f"ERROR: {card} not found")
    return set(POINTER.findall(card.read_text(encoding="utf-8"))), card


def section(text, heading):
    m = re.search(rf"^## {re.escape(heading)}\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1).strip() if m else None


def open_sealed(root, dm, heading):
    ok, card = allowed(root, dm)
    if heading not in ok:
        raise SystemExit(f"ERROR: {heading} is not referenced by {dm}'s card; refusing")
    num = dm[-2:]
    sealed = paths(root)["dm"] / dm / "sealed.md"
    if not sealed.exists():
        raise SystemExit(f"ERROR: no sealed file for {dm}")
    body = section(sealed.read_text(encoding="utf-8"), heading)
    if body is None:
        raise SystemExit(f"ERROR: heading {heading} not found in sealed file")
    append_jsonl(paths(root)["sealed_opened"], {"at": now_iso(root), "dm": dm, "heading": heading})
    notes_p = paths(root)["notes"]
    notes = read_json(notes_p, {}) or {}
    notes.setdefault("sealed_in_play", [])
    if heading not in notes["sealed_in_play"]:
        notes["sealed_in_play"].append(heading)
        atomic_write_json(notes_p, notes)
    return body


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root"); ap.add_argument("--dm", required=True)
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gm"); g.add_argument("heading")
    a = ap.parse_args(argv)
    print(open_sealed(campaign_root(a.root), a.dm, a.heading)); return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

