#!/usr/bin/env python3
"""Builder: set up DM(n) for one card, in two steps, so the journal never claims a bot exists before it does.

  spawn_dm.py prepare --card 02
      Requires QA_PASSED for that card and pinned supplies. Builds dm/dmNN/ (card.md, sealed.md with only this card's
      sections, kit/ = that DM's supply files copied per the pinned manifest and sha256-checked, startup.md). Writes NO
      journal entry. Idempotent: never overwrites an existing startup.md. Prints the path of the bot request.
  spawn_dm.py confirm-created --card 02 --bot-id ID
      Run AFTER the bot has actually been created. Verifies the folder and kit, then journals SPAWNING and DM_ACTIVE
      (bot id recorded as confirmed), resets the card notes, and prints the START line to send to the DM.

If the bot was never created (or a journal shows DM_ACTIVE without confirmation): lifecycle.py rollback --to QA ...
"""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_text, campaign_root, paths, read_json, settings  # noqa: E402
from lifecycle import add_step, last, load  # noqa: E402
from plan_cards import front_matter, sync_shared_registry  # noqa: E402
from supplies import kit as make_kit, kit_verify  # noqa: E402

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "dm_startup.md"


def _difficulty_line(root):
    from difficulty import DESCRIBE, DEFAULT, get_tier
    t = get_tier(root)
    return f"{t} ({DESCRIBE[t]})" if t else f"{DEFAULT}, the default for campaigns made before 0.2.6 ({DESCRIBE[DEFAULT]})"


def build_folder(real_root, card, dest_root, template=TEMPLATE):
    """Build dm/dmNN under dest_root for the card: card, sealed sections, kit (from real_root's pinned supplies), startup.md.
    Used by `prepare` (dest_root == real_root) and by qa_run.py (dest_root == the QA sandbox), so QA grades a DM that is
    instructed exactly as the real one will be."""
    P = paths(real_root)
    lc = load(real_root)
    if not lc.get("supplies_version"):
        raise SystemExit("ERROR: supplies are not pinned; run `supplies.py --root R pin` first")
    d = paths(dest_root)["dm"] / f"dm{card}"
    d.mkdir(parents=True, exist_ok=True)
    created = "recorded existing"
    if not (d / "startup.md").exists():
        shutil.copyfile(P["cards"] / f"card_{card}.md", d / "card.md")
        shutil.copyfile(P["sealed"] / f"card_{card}.md", d / "sealed.md")
        fm = front_matter((d / "card.md").read_text(encoding="utf-8"))
        s = settings(real_root)
        text = Path(template).read_text(encoding="utf-8")
        for k, v in {"{{CARD}}": card, "{{TITLE}}": fm["title"], "{{CAMPAIGN_ID}}": lc["campaign_id"],
                     "{{KIT_VERSION}}": lc["supplies_version"], "{{KIT_DIR}}": str(d / "kit"), "{{ROOT}}": str(dest_root),
                     "{{DM}}": f"dm{card}", "{{CAP}}": str(s["dm_message_cap"]),
                     "{{SCRIPTS}}": s.get("scripts_dir") or str(Path(__file__).resolve().parent),
                     "{{DICE_COMPANION}}": s.get("dice_companion_url") or "(not chosen)",
                     "{{DIFFICULTY}}": _difficulty_line(real_root)}.items():
            text = text.replace(k, v)
        atomic_write_text(d / "startup.md", text)
        created = "created"
    if kit_verify(d / "kit"):  # missing or damaged kit (first time, or an interrupted earlier run)
        make_kit(real_root, card, d / "kit")
    return d, created


def prepare(root, card):
    lc = load(root)
    ad = lc.get("active_dm") or {}
    if ad.get("card") == card and ad.get("confirmed"):
        return paths(root)["dm"] / f"dm{card}", "exists", f"dm{card} already active (bot {ad.get('bot')}); nothing created"
    j = last(lc)
    if j is None or j["card"] != card or j["step"] not in ("QA_PASSED", "SPAWNING"):
        raise SystemExit(f"ERROR: card {card} has not passed QA (last step: {j and j['step']} card {j and j['card']})")
    d, created = build_folder(root, card, root)
    sync_shared_registry(root, card)
    return d, created, f"folder ready: {d} (no bot yet, nothing journaled)"


def _seed_threads(root, card):
    """0.2.8 m14: the card's 'Thread T-NN (main|side): "text"' seeds become open threads when the DM starts (never twice)."""
    import re as _re
    c = paths(root)["cards"] / f"card_{card}.md"
    st = read_json(paths(root)["state"], None)
    if not c.exists() or not st:
        return []
    have = {t["id"] for t in st.get("open_threads", [])}
    have_text = {t["text"].strip().lower() for t in st.get("open_threads", [])}  # 0.2.12 (N-R4-7): never the same thread twice
    added = []
    for tid, typ, text in _re.findall(r"Thread (T-\d+) \((main|side)\):\s*\"?([^\"\n]+)\"?", c.read_text(encoding="utf-8")):
        if tid in have or text.strip().lower() in have_text:
            continue
        r = subprocess.run([sys.executable, str(Path(__file__).with_name("campaign.py")), "--root", str(root), "thread-add", tid, text.strip(),
                            "--type", typ], capture_output=True, text=True)
        if r.returncode == 0:
            added.append(tid)
    return added


def confirm_created(root, card, bot_id):
    if not (bot_id or "").strip():
        raise SystemExit("ERROR: --bot-id is required: confirm only after the bot really exists")
    P = paths(root)
    lc = load(root)
    ad = lc.get("active_dm") or {}
    if ad.get("card") == card and ad.get("confirmed"):
        if ad.get("bot") != bot_id:
            raise SystemExit(f"ERROR: card {card} already has confirmed bot {ad.get('bot')}; not recording {bot_id}")
        return "already confirmed", _start_line(lc, card, P)
    j = last(lc)
    if j is None or j["card"] != card or j["step"] not in ("QA_PASSED", "SPAWNING"):
        raise SystemExit(f"ERROR: card {card} is not ready to confirm (last step: {j and j['step']} card {j and j['card']})")
    if (P["handoffs"] / f"handoff_{card}.done").exists():  # 0.2.7 (playtest easy B12): never after the card was already handed off
        raise SystemExit(f"ERROR: card {card} already has a handoff; confirm-created comes before play, never after (it would reset the card notes)")
    d = P["dm"] / f"dm{card}"
    if not (d / "startup.md").exists() or kit_verify(d / "kit"):
        raise SystemExit(f"ERROR: dm/dm{card} is not prepared (startup.md or kit missing/damaged); run `spawn_dm.py prepare` first")
    if j["step"] == "QA_PASSED":
        add_step(root, "SPAWNING", card)
    add_step(root, "DM_ACTIVE", card, bot=bot_id, confirmed=True)
    _seed_threads(root, card)  # 0.2.8 m14
    subprocess.run([sys.executable, str(Path(__file__).with_name("campaign.py")), "--root", str(root), "notes-reset"],
                   check=True, capture_output=True)
    return "confirmed", _start_line(load(root), card, P)


def _start_line(lc, card, P):
    return f"START campaign={lc['campaign_id']} card={card} state={P['state']} supplies={lc['supplies_version']}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare"); p.add_argument("--card", required=True)
    c = sub.add_parser("confirm-created"); c.add_argument("--card", required=True); c.add_argument("--bot-id", required=True)
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    if a.cmd == "prepare":
        d, created, msg = prepare(root, a.card)
        print(f"{created}: {d}")
        print(msg)
        if created != "exists":
            try:  # 0.2.7 (playtest m13): the name CB-BUILDER-SPAWN-DM gives, "DM NN: <card title>"
                from plan_cards import front_matter as _fm
                _title = (_fm((paths(root)["cards"] / f"card_{a.card}.md").read_text(encoding="utf-8")) or {}).get("title", "")
            except Exception:
                _title = ""
            print(f"BOT REQUEST: create one DM bot named 'DM {a.card}{': ' + _title if _title else ''}' whose instructions are {d / 'startup.md'}; "
                  f"then run: spawn_dm.py --root {root} confirm-created --card {a.card} --bot-id <id>")
        return 0
    status, start = confirm_created(root, a.card, a.bot_id)
    print(f"{status}: bot {a.bot_id} for card {a.card}")
    print(start)
    return 0


if __name__ == "__main__":
    sys.exit(main())
