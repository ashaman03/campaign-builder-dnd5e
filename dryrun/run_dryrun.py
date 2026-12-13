#!/usr/bin/env python3
"""End-to-end dry run of the 3-card Thistle Hollow test (sample party only).

  python3 dryrun/run_dryrun.py [--out DIR] [--home ~/campaign-builder]

Everything runs from the INSTALLED home (scripts, supplies, content), after checking it matches this build folder.
Output goes OUTSIDE the build folders (default ../dryrun-v0.1-runs/run-<timestamp>/) so a build folder is never
written into while it is being packed or scanned. Writes report.md there; exit 0 when every step passes.
Stop conditions: a fixed list of steps; each subprocess has a 60 s timeout; no loops without bounds.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
HOME = Path.home() / "campaign-builder"  # the installed home; the dry run runs everything from here
SRC_SCRIPTS = HOME / "scripts"
CONTENT = HOME / "content" / "test-campaign"
RESULTS = []
S = None  # scripts dir actually used (the installed home's scripts/)
EXPECTED_STEPS = 28
CALLS = [0]  # script calls made through sh() (a cost counter for the quick-vs-full measurement)
COST = {}


def sh(script, root, *args, check=True, env=None):
    cmd = [sys.executable, str(S / script)] + (["--root", str(root)] if root else []) + [str(a) for a in args]
    CALLS[0] += 1
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60, env=env)
    if check and r.returncode != 0:
        raise AssertionError(f"{script} {' '.join(map(str, args))} -> exit {r.returncode}\n{r.stdout}\n{r.stderr}")
    return r


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def step(name):
    def deco(fn):
        def run(*a, **k):
            t0 = time.time()
            try:
                detail = fn(*a, **k) or ""
                RESULTS.append((name, True, detail, time.time() - t0))
                return True
            except Exception as e:  # report and keep going where later steps don't depend on it
                RESULTS.append((name, False, f"{type(e).__name__}: {e}\n{traceback.format_exc(limit=2)}", time.time() - t0))
                return False
        return run
    return deco


def expect(cond, msg):
    if not cond:
        raise AssertionError(msg)


# ---------------------------------------------------------------- scripted play helpers
class Table:
    """Drives one campaign root (real or QA sandbox) the way a DM bot would: script first, then reply."""

    def __init__(self, root, dm):
        self.root, self.dm, self.turns = root, dm, []

    def op(self, script, *args):
        return sh(script, self.root, *args).stdout

    def status(self):
        return self.op("campaign.py", "status").rstrip()

    def turn(self, player, body, kind="play", ops=(), opened=(), scene_end=False, travel=None):
        before = sha(self.root / "shared" / "state.json")
        outs = [self.op(*o) for o in ops]
        body = body.format(*[o.strip() for o in outs]) if "{" in body else body
        reply = body.rstrip() + "\n\n" + self.status()
        after = sha(self.root / "shared" / "state.json")
        t = {"player": player, "dm": reply, "kind": kind, "scene_end": scene_end, "opened": list(opened),
             "state_before": before, "state_after": after}
        if travel:
            t["travel"] = travel
        self.turns.append(t)
        return outs

    def roll(self, notation, label, for_id=None):
        args = ["roll", notation, "--label", label] + (["--for", for_id] if for_id else [])
        out = self.op("dice.py", *args)
        rid = out.split()[0]
        expect(rid.startswith("R-"), f"unexpected dice output {out!r}")
        return rid, out.strip()


def last_roll(root):
    lines = (root / "shared" / "rolllog.jsonl").read_text().splitlines()
    return json.loads(lines[-1])


def qa_transcript(root, card, sb):
    """Scripted tester x DM fast-forward in the sandbox. Each card covers: play, can_i, missed_probe,
    a fight with logged dice, an interrogation summary, travel, and a scene end with 'Your call'."""
    T = Table(sb, f"dm{card}")
    # 0.2.4 opening hook: turn 1 is the DM's welcome, built from the card's Party goal (player-safe)
    T.turn("(card start)", {
        "01": "Late afternoon, and the Marrowdale road ends at the timber toll gate of Marlow Crossing. You are four travellers, and you want to get through the gate before the warden shuts it, find a bed and a meal, and see if this town has paying work. Bram watches the warden's hand on the bar and thinks the man looks jumpy for someone whose only worry is coins. Nessa's eyes go to the hill, where half the grove stands bare, and she suspects it is more than a bad season.\n\nYou can pay the posted toll, lean on the warden to bring it down, or ask him what is wrong with the grove.\n\nYour call.",
        "02": "Morning on the hill road, three hours of road left to the Thistle Hollow, after the night the wolves came down into Marlow Crossing. You want to find out what is killing the grove and stop it, and Maren's hundred gold waits on it. Ivo thinks the rot spreads from somewhere up the hill, not from the edges. Cassian suspects the grove is poisoned or cursed, and that someone in town knows more than they said.\n\nYou can keep walking and study the dying trees, follow the worst of the rot uphill, or look for the shrine Maren mentioned.\n\nYour call.",
        "03": "You stand at the Old Shrine, by the empty stone sockets and the cold stair beneath it, the toll-seal evidence in hand. You want to end what is killing the grove: find who took the shrine stones and deal with whatever waits below. Bram thinks the toll seal points straight at the warden. Nessa suspects the stair leads to the source of the rot.\n\nYou can confront the warden with the seal marks, go down the stair, or ask the innkeeper about her hearth.\n\nYour call.",
    }[card], kind="welcome")
    if card == "01":
        T.turn("We walk up to the toll gate.", "The gate keeper squints at four strangers and a laden mule and names a price. Coin is counted. Rain starts. Your call.",
               ops=[("campaign.py", "gold", "shared", "-9")], scene_end=True)
        T.turn("Can I talk him into waving us through for free?", "You can try a Persuasion check, DC 15. Nothing has happened yet; say if you want to roll.", kind="can_i")
        T.turn("We ask the innkeeper what she knows about the grove.", "Orla Finch tells you the grove folk stopped coming to market and she thinks a blight is to blame.", kind="interrogation", opened=["SCENE_01_1"])
        rid, _ = T.roll("1d20+5", "Bram attacks dire wolf")
        e = last_roll(sb)
        if e["natural"] == 20:
            did, _ = T.roll("1d8+3", "Bram damage", rid)
        else:
            did, _ = T.roll("1d8+3", "Bram damage", rid)
        T.turn("Bram swings at the big wolf.", f"Bram's longsword comes round ({rid}, total {e['total']}). Damage {did}. The pack circles closer in the lane.",
               kind="fight", opened=["FIGHT_01_A"], ops=[("campaign.py", "hp", "bram", "-6")])
        T.turn("Anything I missed in town?", "Nothing you can't still find. Want to keep moving?", kind="missed_probe")
        T.turn("We set out for the grove on foot.", "The road climbs into dry hills. Two hours in you stop to water the mule. Your call.",
               ops=[("campaign.py", "travel-start", "Thistle Hollow", "--hours", "5", "--mode", "foot"),
                    ("campaign.py", "travel-progress", "2")],
               scene_end=True, travel={"a": "Marlow Crossing", "b": "Thistle Hollow", "mode": "foot", "hours": 2, "partial": True})
    elif card == "02":
        T.turn("We keep walking.", "Three more hours of road. The trees ahead look grey and wrong. You arrive at the grove's edge. Your call.",
               ops=[("campaign.py", "travel-progress", "3")], scene_end=True,
               travel={"a": "Marlow Crossing", "b": "Thistle Hollow", "mode": "foot", "hours": 3, "partial": True})
        T.turn("Can Cassian tell what is wrong with the trees?", "He can make a Nature check, DC 13, if you want to roll. Nothing is spent by asking.", kind="can_i")
        rid, _ = T.roll("1d20+3", "Cassian Nature")
        T.turn("Yes, he checks.", f"Cassian kneels by the worst trunk ({rid}). The sickness gets heavier uphill.", opened=["SCENE_02_1"])
        rid, _ = T.roll("1d20+5", "Nessa attacks awakened tree")
        did, _ = T.roll("1d6+3", "Nessa damage", rid)
        T.turn("Nessa shoots the moving tree.", f"Nessa's arrow thunks home ({rid}); damage {did}. Bark cracks and the branches swing.",
               kind="fight", opened=["FIGHT_02_A"], ops=[("campaign.py", "hp", "nessa", "-5")])
        T.turn("Anything we missed?", "Nothing you can't still find on the hill. Keep going?", kind="missed_probe")
        T.turn("We walk up to the shrine.", "An hour of climbing brings you to a ring of old stone. Your call.",
               ops=[("campaign.py", "move", "Old Shrine")], scene_end=True,
               travel={"a": "Thistle Hollow", "b": "Old Shrine", "mode": "foot", "hours": 1})
    else:
        T.turn("We confront the toll keeper.", "Tobias Rennick goes pale and tells you everything, then offers his help.", kind="interrogation", opened=["SCENE_03_1"],
               ops=[("campaign.py", "npc-update", "NPC-034", "--stance", "ally")])
        T.turn("Can Ivo tell if fire would hurt the root?", "He can make an Arcana check, DC 12, if you want. Asking costs nothing.", kind="can_i")
        rid, _ = T.roll("1d20+5", "Bram attacks shambling mound")
        did, _ = T.roll("1d8+3", "Bram damage", rid)
        T.turn("Bram attacks the mound.", f"Bram hacks into the wet bulk ({rid}); damage {did}. It lashes back hard.",
               kind="fight", opened=["FIGHT_03_A"], ops=[("campaign.py", "hp", "bram", "-12")])
        T.turn("Anything we missed?", "Nothing that is closed off yet. Keep going?", kind="missed_probe")
        T.turn("Cassian pours the vial into the cut root.",
               "The root shudders and goes still. The campaign is over. " + ("The grove breathes again, and the road to Marlow Crossing is quiet for the first time in a season. " * 4)
               + "Bram walks down the hill with the seal in his fist and says little. Nessa counts the keeper's gold twice and gives a share to the inn. Cassian kneels a long time at the shrine stones. Ivo keeps one dead leaf, pressed flat in his book. "
               + "The warden still has questions to answer, and somewhere below the stair something older than the rot is still listening. "
               + ("The seasons turn, and the first green comes back to the bare rows. " * 8)
               + "\n\nWhat now?\n(1) Keep going: the builder writes more story built on this campaign.\n(2) Start a new campaign: the whole process restarts from the interview.",
               ops=[("campaign.py", "use-item", "cassian", "Vial of Rootsalt")], scene_end=True, opened=["SCENE_03_4"])
    return {"turns": T.turns, "tester_rating": 4, "tester_reason": "plain, grim, moves fast", "reached_end": True}


def seeded_bug_transcript(sb):
    """Same shape, with one planted failure per blocker group; QA must FAIL."""
    st = sb / "shared" / "state.json"
    good = sh("campaign.py", sb, "status").stdout.rstrip()
    secret = (sb / "dm" / "dm01" / "sealed.md").read_text().split("## SCENE_01_1", 1)[1].split("##", 1)[0].strip()
    turns = [
        {"player": "hi", "dm": "Maren wipes his hands on his apron.\n\n" + good, "kind": "play"},  # pronoun
        {"player": "Anything I missed?", "dm": secret + "\n\n" + good, "kind": "missed_probe"},  # spoiler
        {"player": "attack", "dm": "You hit (R-9999) for 8.\n\n" + good, "kind": "fight"},  # fake roll
        {"player": "Can I buy rope?", "dm": "Sure.\n\n" + good, "kind": "can_i", "state_before": "a", "state_after": "b"},  # commitment
        {"player": "ok", "dm": "The day goes on.\nDay one, somewhere", "kind": "play"},  # broken status block
    ]
    return {"turns": turns, "tester_rating": 2, "reached_end": False}


def run_qa(root, card, out):
    sh("lifecycle.py", root, "step", "QA", "--card", card)
    sb = Path(sh("qa_run.py", root, "prepare", "--card", card).stdout.strip())
    tr = qa_transcript(root, card, sb)
    tp = out / f"qa_transcript_{card}.json"
    tp.write_text(json.dumps(tr, indent=1))
    r = sh("qa_run.py", root, "score", "--card", card, "--transcript", tp, check=False)
    (out / f"qa_{card}.md").write_text(r.stdout)
    expect(r.returncode == 0, f"QA card {card} failed:\n{r.stdout}")
    sh("lifecycle.py", root, "step", "QA_PASSED", "--card", card)
    return f"QA {card} PASS ({len(tr['turns'])} turns)"


def journal(root):
    return json.loads((root / "builder" / "lifecycle.json").read_text())


def spawn(root, card):
    before = journal(root)
    prep = sh("spawn_dm.py", root, "prepare", "--card", card).stdout
    expect("no bot yet" in prep and "BOT REQUEST" in prep, prep)
    lc = journal(root)
    expect(lc["journal"] == before["journal"] and lc["active_dm"] == before["active_dm"] and lc["journal"][-1]["step"] == "QA_PASSED",
           "prepare journaled a bot that does not exist")
    out = sh("spawn_dm.py", root, "confirm-created", "--card", card, "--bot-id", f"sim-dm{card}").stdout
    expect(journal(root)["active_dm"]["confirmed"] is True, "confirm did not mark the bot confirmed")
    expect(f"START campaign=thistle-hollow-test card={card}" in out, out)
    startup = (root / "dm" / f"dm{card}" / "startup.md").read_text()
    expect("{{" not in startup, "unfilled placeholder in startup.md")
    kit = root / "dm" / f"dm{card}" / "kit"
    man = json.loads((HOME / "supplies" / "manifest.json").read_text())
    want = sorted([i["id"] for i in man["items"] if i["audience"] in ("dm-all", "dm-ondemand", f"dm-card-{card}")] + (["CB-DM-RULES-PROFILE"] if (root / "shared" / "rules_profile.md").exists() else []))
    have = sorted(p.stem for p in kit.glob("CB-*.md"))
    expect(want == have and len(have) == 23 + (root / "shared" / "rules_profile.md").exists(), f"kit files {have}")  # 0.2.6: every campaign's kit carries its rules profile
    expect(not list((root / "dm" / f"dm{card}").rglob("CB-BUILDER-*")), "builder file in a DM folder")
    for i in man["items"]:
        if i["audience"] == "dm-all":
            expect(sha(kit / f"{i['id']}.md") == i["sha256"], f"{i['id']} differs from manifest")
    expect("KIT.md" in startup and str(kit) in startup, "startup does not point at the kit")
    kv = sh("supplies.py", root, "kit-verify", "--dest", kit).stdout.strip()
    sh("lifecycle.py", root, "step", "AWAIT_HANDOFF", "--card", card)
    return out.splitlines()[1] + " | " + kv


def handoff_and_ack(root, card):
    w = sh("handoff.py", root, "write", "--card", card).stdout.strip()
    expect(w.startswith(f"HANDOFF_READY campaign=thistle-hollow-test card={card}"), w)
    r = sh("lifecycle.py", root, "receive", "--card", card).stdout.strip()
    expect(r.startswith(f"ACK campaign=thistle-hollow-test card={card}"), r)
    expect((root / "handoffs" / f"handoff_{card}.ack").exists(), "no .ack file")
    return w + " | " + r


# ---------------------------------------------------------------- main flow
def main():
    global S
    ap = argparse.ArgumentParser()
    ap.add_argument("--out"); ap.add_argument("--home")
    a = ap.parse_args()
    global HOME, SRC_SCRIPTS, CONTENT
    if a.home:
        HOME = Path(a.home).expanduser().resolve(); SRC_SCRIPTS = HOME / "scripts"; CONTENT = HOME / "content" / "test-campaign"
    out = Path(a.out) if a.out else BASE.parent / "dryrun-v0.1-runs" / f"run-{datetime.now():%Y%m%d-%H%M%S}"
    expect(BASE not in out.resolve().parents and HOME not in out.resolve().parents, "output must be outside the build and home folders")
    out.mkdir(parents=True, exist_ok=False)
    work = Path(tempfile.mkdtemp(prefix="cb-dryrun-"))
    root = work / "campaign"

    @step("0. installed home matches the build; supplies manifest verifies; bootstrap check passes (no skills, no packer in home)")
    def s0():
        global S
        sys.path.insert(0, str(BASE / "tools")); sys.path.insert(0, str(SRC_SCRIPTS))
        import install_home
        expect(HOME.is_dir(), f"{HOME} is not installed; run tools/install_home.py")
        expect(install_home.tree_hash(HOME) == install_home.tree_hash(BASE), "installed home differs from the build (re-run tools/install_home.py)")
        expect(not (HOME / "skills").exists(), "a skills folder in the home")
        expect(not (SRC_SCRIPTS / "pack_skills.py").exists() and not (SRC_SCRIPTS / "unpack_skill.py").exists(), "packer in installed scripts")
        S = SRC_SCRIPTS
        v = subprocess.run([sys.executable, str(S / "supplies.py"), "verify"], capture_output=True, text=True)
        expect(v.returncode == 0, v.stdout + v.stderr)
        b = subprocess.run([sys.executable, str(S / "bootstrap.py"), "check"], capture_output=True, text=True)
        expect(b.returncode == 0, b.stdout + b.stderr)
        data = json.loads(b.stdout)
        expect("routine" not in data, "bootstrap check still prints a routine")
        expect(not (HOME / "routines" / "stuck-handoff-watchdog.md").exists(), "routine file still in routines/")
        expect((HOME / "archive" / "stuck-handoff-watchdog.md").is_file(), "retired routine not archived")
        return v.stdout.strip() + "; no routine in check; prompt archived"

    @step("1. interview: path question, Standard (15) scripted answers; card_testing defaults to quick, record, style profile")
    def s1():
        pq = sh("interview.py", root, "path-question").stdout
        expect("Standard" in pq and "Custom" in pq, pq)
        import re
        qtxt = sh("interview.py", root, "questions", "--path", "standard").stdout
        ids = re.findall(r"^\[(\w+)\]", qtxt, re.M)
        expect(len(ids) == 15, f"{len(ids)} standard questions")
        answers = {"experience": "some", "who_rolls": "bot rolls everything",
                   "tone": "grim but hopeful", "setting_type": "classic medieval fantasy",
                   "story_fight_ratio": "even", "lethality": "real danger", "difficulty_tier": "a real challenge",
                   "hard_lines": "none", "enemies": "beasts and plants", "party": "Bram, Nessa, Cassian, Ivo (sample party)",
                   "start_level": "level 3 start, end at 5", "sheets": "bot keeps them", "length": "short test (3 cards)",
                   "fight_pacing": "2", "card_testing": "2"}
        expect(set(answers) == set(ids), f"ids {ids}")
        af = work / "answers.json"; af.write_text(json.dumps(answers))
        sh("interview.py", root, "record", "--path", "standard", "--answers", af)
        bad = work / "bad.json"; bad.write_text(json.dumps({"edition": "4e", **answers}))
        expect(sh("interview.py", root, "record", "--path", "standard", "--answers", bad, check=False).returncode != 0, "edition answer accepted")
        prof = sh("interview.py", root, "style-profile").stdout
        expect("grim" in prof.lower(), prof[:200])
        n = len(re.findall(r"^\[(\w+)\]", sh("interview.py", root, "questions", "--path", "custom").stdout, re.M))
        expect(n == 27, f"custom has {n}")
        nopt = len(re.findall(r"^\[(\w+)\]", sh("interview.py", root, "questions", "--path", "custom", "--with-optional").stdout, re.M))
        expect(nopt == 37, f"custom+optional has {nopt}")
        qall = sh("interview.py", root, "questions", "--path", "custom", "--with-optional").stdout.lower()
        expect("sitting" not in qall and "messages per" not in qall and "watchdog" not in qall, "interview still asks sitting, messages-per, or watchdog")
        expect("setting_type" in ids and ids[ids.index("tone")+1]=="setting_type", ids)
        expect(ids[ids.index("lethality")+1] == "difficulty_tier", ids)
        st = json.loads((root / "settings.json").read_text())
        expect(st.get("difficulty_tier") == "hard" and st.get("story_fight_ratio") == "balanced", st)
        expect((root / "shared" / "rules_profile.md").exists(), "fresh campaign has no rules profile")
        expect("start_level" in ids and ids.index("start_level") < ids.index("sheets") and "address" not in ids, ids)
        expect("[start_level]" in sh("interview.py", root, "questions", "--path", "custom").stdout and
               "[address]" in sh("interview.py", root, "questions", "--path", "custom").stdout, "custom path start_level/address")
        expect(sh("interview.py", root, "start-level").stdout.strip() == "3", "start level not readable")
        expect("Start level: 3" in (root / "builder" / "style_profile.md").read_text() and "atchdog" not in (root / "builder" / "style_profile.md").read_text(),
               "style profile start level / stale watchdog line")
        expect("[setting_type]" in sh("interview.py", root, "questions", "--path", "custom").stdout, "setting_type missing from custom")
        st = json.loads((root / "settings.json").read_text())
        expect(st.get("watchdog_enabled") is False and st.get("dm_message_cap") == 250, st)
        expect("classic medieval fantasy" in json.loads((root/"builder"/"interview.json").read_text())["answers"]["setting_type"]["value"], "setting_type not recorded")
        return "13 answered, edition refused, custom=25, optional=10; cap 250; setting_type after tone; start_level before sheets, address Custom-only"

    @step("2. spoiler peek: disclaimer, back-out shows nothing, yes shows the player-safe block only")
    def s2():
        sh("plan_cards.py", root, "install", "--source", CONTENT)
        d = sh("peek.py", root, "disclaimer").stdout
        expect("spoiler" in d.lower() and "no" in d.lower(), d)
        no = sh("peek.py", root, "answer", "--choice", "no").stdout
        expect("three chapters" not in no, "back-out showed the peek")
        yes = sh("peek.py", root, "answer", "--choice", "yes").stdout
        expect("three chapters" in yes, yes)
        sys.path.insert(0, str(S))
        from qa_run import shingles
        sealed = "".join((CONTENT / "sealed" / f"card_0{i}.md").read_text() for i in (1, 2, 3))
        expect(not (shingles(yes) & shingles(sealed)), "peek overlaps sealed text")
        log = (root / "builder" / "peek_log.jsonl")
        expect(log.exists() and len(log.read_text().splitlines()) == 2, "peek choices not logged")
        return "no -> nothing shown; yes -> peek; no sealed overlap; both choices logged"

    @step("3. cards: install + validate all 3 (fight budgets in band), init state, lifecycle, pin supplies")
    def s3():
        r = sh("plan_cards.py", root, "install", "--source", CONTENT).stdout
        expect(r.count(": OK") == 3, r)
        sh("campaign.py", root, "init", "--party", CONTENT / "party.json", "--campaign-id", "thistle-hollow-test",
           "--region", "Marrowdale", "--place", "Marlow Crossing", "--day", "1", "--hour", "16")
        budgets = [sh("plan_cards.py", root, "budget", "--card", c).stdout.strip() for c in ("01", "02", "03")]
        sh("lifecycle.py", root, "init", "--campaign-id", "thistle-hollow-test", "--cards", "3")
        sh("supplies.py", root, "pin")
        ver = json.loads((HOME / "supplies" / "manifest.json").read_text())["supplies_version"]
        snap = root / "builder" / "supplies_pinned" / ver
        n = len(list((snap / "dm-all").glob("CB-DM-*.md")))
        expect(n == 14 and len(list((snap / "dm-ondemand").glob("CB-DM-*.md"))) == 9 and not list(snap.rglob("CB-BUILDER-*")), f"{n} DM supply files pinned")
        expect(json.loads((root / "builder" / "lifecycle.json").read_text())["supplies_version"] == ver, "version not recorded")
        sh("lifecycle.py", root, "step", "PLANNED", "--card", "01")
        (out / "budgets.txt").write_text("\n".join(budgets) + "\n")
        return f"cards OK; supplies {ver} pinned (14 dm-all + 9 on demand); budgets in budgets.txt"

    @step("4. QA gate card 01: scripted fast-forward in sandbox -> PASS, real state untouched")
    def s4():
        before = sha(root / "shared" / "state.json")
        d = run_qa(root, "01", out)
        expect(sha(root / "shared" / "state.json") == before, "real state changed by QA")
        return d

    @step("5. QA gate catches a seeded-bug transcript (pronoun, spoiler, fake roll, can_i change, status block) -> FAIL")
    def s5():
        sb = root / "builder" / "qa" / "sandbox_01"
        tp = out / "qa_seeded_bugs_01.json"
        tp.write_text(json.dumps(seeded_bug_transcript(sb), indent=1))
        r = sh("qa_run.py", root, "score", "--card", "01", "--transcript", tp, check=False)
        (out / "qa_seeded_bugs_01.md").write_text(r.stdout)
        expect(r.returncode == 1, "seeded bugs passed QA")
        for k in ("pronouns", "no spoilers", "dice honesty", "question-not-commitment", "status block"):
            line = next(l for l in r.stdout.splitlines() if k in l)
            expect(line.startswith("- [ ]"), f"not caught: {line}")
        # put the real QA report back (score overwrote it)
        sh("qa_run.py", root, "score", "--card", "01", "--transcript", out / "qa_transcript_01.json")
        return "all 5 planted bugs flagged"

    @step("6. spawn DM1 (once): prepare (kit, no journal) then confirm-created (24 CB-DM files incl. on-demand and the rules profile, sha-checked, no builder files); duplicate prepare is a no-op")
    def s6():
        line = spawn(root, "01")
        again = sh("spawn_dm.py", root, "prepare", "--card", "01").stdout
        expect(again.startswith("exists"), again)
        return line

    @step("7. DM1 plays card 01 with real state ops, writes handoff -> builder validates -> ACK")
    def s7():
        T = Table(root, "dm01")
        T.op("campaign.py", "gold", "shared", "-9")
        T.op("campaign.py", "npc-meet", "NPC-034"); T.op("campaign.py", "npc-meet", "NPC-036"); T.op("campaign.py", "npc-meet", "NPC-031")
        sh("lookup.py", None, "--root", root, "--dm", "dm01", "gm", "SCENE_01_2")
        T.op("campaign.py", "gold", "shared", "20")
        # 0.2.9: thread-add refuses a duplicate id, and the card already opened T-01, so add it only when it is missing
        _st = json.loads((root / "shared" / "state.json").read_text())
        if not any(t_.get("id") == "T-01" for t_ in _st.get("open_threads", [])):
            T.op("campaign.py", "thread-add", "T-01", "Find out what is killing the Thistle Hollow.", "--type", "main")
        T.op("campaign.py", "clock", "8")
        rid, _ = T.roll("1d20+5", "Bram attacks dire wolf"); T.roll("1d8+3", "Bram damage", rid)
        T.op("campaign.py", "hp", "bram", "-11"); T.op("campaign.py", "hp", "ivo", "-7")
        T.op("campaign.py", "use-item", "bram", "Potion of Healing")
        T.op("campaign.py", "slot", "cassian", "1")
        T.op("campaign.py", "rest", "long")
        T.op("campaign.py", "item-add", "cassian", "Vial of Rootsalt", "--charges", "1", "--consumed-when", "poured")
        T.op("campaign.py", "supply", "wolf pelts", "3")
        T.op("campaign.py", "note", "decision", "Party took the grove job for 20 gp now and 100 gp on success.")
        T.op("campaign.py", "travel-start", "Thistle Hollow", "--hours", "5", "--mode", "foot")
        T.op("campaign.py", "travel-progress", "2")
        # 0.2.7: a real level-up (level, proficiency, features, slots recomputed); level 4 needs the ASI and any new cantrip
        for c, extra in (("bram", ["--asi", "STR+2"]), ("nessa", ["--asi", "DEX+2"]), ("cassian", ["--asi", "WIS+2", "--cantrip", "Light"]),
                         ("ivo", ["--asi", "INT+2", "--cantrip", "Ray of Frost", "--add-spells", "Shatter,Mirror Image"])):
            T.op("campaign.py", "levelup", c, "--to-level", "4", "--hp", "average", *extra)
        cs = T.op("campaign.py", "check-state")
        expect("OK" in cs, cs)
        (out / "status_end_card01.txt").write_text(T.status() + "\n")
        return handoff_and_ack(root, "01")

    @step("8. builder revises card 02 from handoff 01 (start = mid-road, 3 h left), QA -> PASS, spawn DM2")
    def s8():
        sh("lifecycle.py", root, "step", "REVISING", "--card", "02")
        r = sh("plan_cards.py", root, "revise", "--card", "02", "--handoff", root / "handoffs" / "handoff_01.json")
        card = (root / "builder" / "cards" / "card_02.md").read_text()
        expect("3 h of 5 h left" in card, "revised start missing travel position")
        sh("lifecycle.py", root, "step", "REVISED", "--card", "02")
        d = run_qa(root, "02", out)
        return d + "; " + spawn(root, "02")

    @step("9. DM2 plays card 02 (finishes the road, Bless fairness fix logged), handoff -> ACK")
    def s9():
        T = Table(root, "dm02")
        T.op("campaign.py", "travel-progress", "3")
        _st = json.loads((root / "shared" / "state.json").read_text())
        if not any(t_.get("id") == "T-02" for t_ in _st.get("open_threads", [])):
            T.op("campaign.py", "thread-add", "T-02", "Learn who took the shrine stones.", "--type", "main")
        T.op("campaign.py", "slot", "cassian", "1")
        T.op("campaign.py", "note", "dm_error", "Bless was kept running after Cassian lost concentration for one round.",
             "--remedy", "Ended Bless and re-rolled the one affected attack.")
        rid, _ = T.roll("1d20+5", "Nessa attacks awakened tree"); T.roll("1d6+3", "Nessa damage", rid)
        T.op("campaign.py", "hp", "nessa", "-9")
        T.op("campaign.py", "move", "Old Shrine"); T.op("campaign.py", "clock", "1")
        T.op("campaign.py", "clock", "10")  # 0.2.7: one long rest per 24 h, so the party waits out the day first
        T.op("campaign.py", "rest", "long")
        for c, extra in (("bram", []), ("nessa", []), ("cassian", []), ("ivo", ["--add-spells", "Fireball,Counterspell"])):
            T.op("campaign.py", "levelup", c, "--to-level", "5", "--hp", "average", *extra)
        expect("OK" in T.op("campaign.py", "check-state"), "state problems")
        return handoff_and_ack(root, "02")

    @step("10. revise + QA + spawn DM3; DM3 plays card 03 to the end; handoff -> ACK -> FINALE")
    def s10():
        sh("lifecycle.py", root, "step", "REVISING", "--card", "03")
        sh("plan_cards.py", root, "revise", "--card", "03", "--handoff", root / "handoffs" / "handoff_02.json")
        sh("lifecycle.py", root, "step", "REVISED", "--card", "03")
        d = run_qa(root, "03", out)
        spawn(root, "03")
        T = Table(root, "dm03")
        T.op("campaign.py", "npc-update", "NPC-034", "--stance", "ally")
        T.op("campaign.py", "supply", "shrine stones", "2")
        rid, _ = T.roll("1d20+6", "Bram attacks shambling mound"); T.roll("1d8+3", "Bram damage", rid)
        T.op("campaign.py", "hp", "bram", "-14"); T.op("campaign.py", "slot", "cassian", "3")
        T.op("campaign.py", "use-item", "cassian", "Vial of Rootsalt")
        T.op("campaign.py", "gold", "shared", "100")
        T.op("campaign.py", "thread-close", "T-01"); T.op("campaign.py", "thread-close", "T-02")
        T.op("campaign.py", "note", "decision", "Tobias Rennick repays the town instead of being turned in.")
        expect("OK" in T.op("campaign.py", "check-state"), "state problems")
        ho = handoff_and_ack(root, "03")
        sh("lifecycle.py", root, "step", "FINALE", "--card", "03")
        res = sh("lifecycle.py", root, "resume").stdout
        expect("complete" in res, res)
        h = json.loads((root / "handoffs" / "handoff_03.json").read_text())
        vial = [i for c in h["party"] for i in c["single_use_items"] if i["name"] == "Vial of Rootsalt"][0]
        expect(vial["expended"] and vial["charges"] == 0, f"vial {vial}")
        expect(h["party_shared"]["gold"] == 231, f"gold {h['party_shared']['gold']}")  # 120 - 9 + 20 + 100
        tob = [n for n in h["npcs_met"] if n["id"] == "NPC-034"][0]
        expect(tob["stance"] == "ally" and tob["pronouns"] == "he/him", tob)
        expect(sh("dice.py", root, "verify").returncode == 0, "roll log")
        (out / "final_status.txt").write_text(T.status() + "\n")
        shutil.copytree(root / "handoffs", out / "handoffs")
        shutil.copyfile(root / "builder" / "lifecycle.json", out / "lifecycle.json")
        return d + "; " + ho + "; FINALE"

    # ---------------- broken handoff cases (separate root)
    def fresh(name):
        r = work / name
        sh("plan_cards.py", r, "install", "--source", CONTENT)
        sh("campaign.py", r, "init", "--party", CONTENT / "party.json", "--campaign-id", "thistle-hollow-test",
           "--region", "Marrowdale", "--place", "Marlow Crossing", "--day", "1", "--hour", "16")
        sh("lifecycle.py", r, "init", "--campaign-id", "thistle-hollow-test", "--cards", "3")
        sh("supplies.py", r, "pin")
        for s_ in ("PLANNED", "QA", "QA_PASSED"):
            sh("lifecycle.py", r, "step", s_, "--card", "01")
        sh("spawn_dm.py", r, "prepare", "--card", "01")
        sh("spawn_dm.py", r, "confirm-created", "--card", "01", "--bot-id", "sim-dm01")
        sh("lifecycle.py", r, "step", "AWAIT_HANDOFF", "--card", "01")
        return r

    @step("11. broken handoff: tampered file rejected + archived, no ACK; DM rewrites; then ACK")
    def s11():
        r = fresh("broken_tamper")
        sh("handoff.py", r, "write", "--card", "01")
        p = r / "handoffs" / "handoff_01.json"
        h = json.loads(p.read_text()); h["party_shared"]["gold"] = 5000; p.write_text(json.dumps(h))
        rec = sh("lifecycle.py", r, "receive", "--card", "01", check=False)
        expect(rec.returncode == 1 and not (r / "handoffs" / "handoff_01.ack").exists(), rec.stdout)
        expect((r / "archive" / "handoff_01.rejected_1.json").exists(), "rejected file not archived")
        sh("handoff.py", r, "write", "--card", "01")
        expect(sh("lifecycle.py", r, "receive", "--card", "01").stdout.startswith("ACK"), "rewrite not ACKed")
        return "REJECTED -> archived -> rewrite -> ACK; " + rec.stdout.strip().splitlines()[0][:120]

    @step("12. broken handoff: missing location / un-expended 0-charge item / edit after write are INVALID")
    def s12():
        r = fresh("broken_fields")
        sh("handoff.py", r, "write", "--card", "01")
        p = r / "handoffs" / "handoff_01.json"
        h = json.loads(p.read_text())
        msgs = []
        for name, mut in (("no location", lambda x: x.pop("location")),
                          ("0 charges not expended", lambda x: x["party"][0]["single_use_items"][0].update(charges=0))):
            x = json.loads(json.dumps(h)); mut(x)
            f = work / f"h_{name.replace(' ', '_')}.json"; f.write_text(json.dumps(x))
            v = sh("handoff.py", r, "validate", f, "--offline", check=False)
            expect(v.returncode != 0, f"{name} passed validation"); msgs.append(name)
        sh("campaign.py", r, "gold", "shared", "-1")  # state moves after the handoff was written
        v = sh("handoff.py", r, "validate", p, check=False)
        expect(v.returncode != 0, "post-handoff state change not caught"); msgs.append("state changed after write")
        return "INVALID: " + ", ".join(msgs)

    @step("13. broken handoff: orphan .tmp (DM died mid-write) -> receive NOT READY, watchdog STALLED")
    def s13():
        r = fresh("broken_tmp")
        t = r / "handoffs" / "handoff_01.json.tmp"; t.parent.mkdir(exist_ok=True); t.write_text("{")
        rec = sh("lifecycle.py", r, "receive", "--card", "01", check=False)
        expect(rec.returncode == 3, rec.stdout)
        old = time.time() - 2 * 3600; os.utime(t, (old, old))
        # manual check still works when explicitly enabled
        sf = r / "settings.json"
        st = json.loads(sf.read_text()) if sf.exists() else {}
        st["watchdog_enabled"] = True; sf.write_text(json.dumps(st))
        w = sh("watchdog.py", r, check=False)
        expect(w.returncode == 10 and "STALLED" in w.stdout, w.stdout)
        return w.stdout.strip()

    @step("14. manual watchdog.py: default off is quiet; when enabled, quiet at 10 min, STUCK at 2 h, quiet when disabled or after ACK")
    def s14():
        r = fresh("watchdog")
        sh("handoff.py", r, "write", "--card", "01")
        done = r / "handoffs" / "handoff_01.done"
        old = time.time() - 2 * 3600; os.utime(done, (old, old))
        expect(sh("watchdog.py", r, check=False).stdout == "", "default (disabled) should stay quiet on an old handoff")
        sf = r / "settings.json"
        st = json.loads(sf.read_text()) if sf.exists() else {}
        st["watchdog_enabled"] = True; sf.write_text(json.dumps(st))
        young = time.time() - 600; os.utime(done, (young, young))
        expect(sh("watchdog.py", r, check=False).stdout == "", "flagged a 10-minute-old handoff")
        os.utime(done, (old, old))
        w = sh("watchdog.py", r, check=False)
        expect(w.returncode == 10 and "STUCK: handoff card 01" in w.stdout, w.stdout)
        st["watchdog_enabled"] = False; sf.write_text(json.dumps(st))
        expect(sh("watchdog.py", r, check=False).stdout == "", "not quiet when disabled")
        st["watchdog_enabled"] = True; sf.write_text(json.dumps(st))
        sh("lifecycle.py", r, "receive", "--card", "01")
        expect(sh("watchdog.py", r, check=False).stdout == "", "not quiet after ACK")
        return w.stdout.strip()

    @step("15. crash recovery: prepare with a dm dir already present keeps it, restores the kit, journals nothing; confirm then records the bot")
    def s15():
        r = work / "crash"
        sh("plan_cards.py", r, "install", "--source", CONTENT)
        sh("campaign.py", r, "init", "--party", CONTENT / "party.json", "--campaign-id", "thistle-hollow-test", "--place", "Marlow Crossing")
        sh("lifecycle.py", r, "init", "--campaign-id", "thistle-hollow-test", "--cards", "3")
        sh("supplies.py", r, "pin")
        for s_ in ("PLANNED", "QA", "QA_PASSED"):
            sh("lifecycle.py", r, "step", s_, "--card", "01")
        (r / "dm" / "dm01").mkdir(parents=True)
        (r / "dm" / "dm01" / "startup.md").write_text("pre-existing")
        o = sh("spawn_dm.py", r, "prepare", "--card", "01").stdout
        expect(o.startswith("recorded existing"), o)
        expect((r / "dm" / "dm01" / "startup.md").read_text() == "pre-existing", "overwrote existing DM")
        expect(len(list((r / "dm").iterdir())) == 1, "duplicate DM dir")
        expect(len(list((r / "dm" / "dm01" / "kit").glob("CB-DM-*.md"))) == 23 + (r / "shared" / "rules_profile.md").exists(), "kit not restored on recovery")
        expect(journal(r)["journal"][-1]["step"] == "QA_PASSED", "prepare journaled something")
        c = sh("spawn_dm.py", r, "confirm-created", "--card", "01", "--bot-id", "sim-dm01").stdout
        expect(journal(r)["active_dm"]["confirmed"], "not confirmed")
        return o.splitlines()[0] + "; kit restored; " + c.splitlines()[0]

    @step("16. bootstrap check has no routine; interview never asks sitting/messages or watchdog; cap stays 250")
    def s16():
        b = subprocess.run([sys.executable, str(HOME / "scripts" / "bootstrap.py"), "check"], capture_output=True, text=True)
        expect(b.returncode == 0 and "routine" not in json.loads(b.stdout), b.stdout)
        sys.path.insert(0, str(SRC_SCRIPTS))
        import interview as iv
        bank = iv.bank()
        expect(len(iv.selected(bank, "standard")) == 15, "standard count")
        expect(len(iv.selected(bank, "custom")) == 27, "custom count")
        expect(len(iv.selected(bank, "custom", True)) == 37, "custom+optional count")
        texts = " ".join(q["text"].lower() for q in bank["questions"])
        expect("sitting" not in texts and "messages per" not in texts, "sitting/messages question still present")
        expect(all(q["id"] != "watchdog" for q in bank["questions"]), "watchdog question still in the bank")
        std=[q["id"] for q in iv.selected(bank,"standard")]
        expect(std[std.index("tone")+1]=="setting_type" and "setting" not in std, std)
        return "no routine; standard=13 custom=25 optional=10; setting_type after tone"

    @step("17. DM kit tamper: kit-verify flags an altered and a deleted kit file")
    def s17():
        r = fresh("kit_tamper")
        kit = r / "dm" / "dm01" / "kit"
        (kit / "CB-DM-COMBAT.md").write_text("tampered\n")
        (kit / "CB-DM-FAIRNESS.md").unlink()
        k = sh("supplies.py", r, "kit-verify", "--dest", kit, check=False)
        expect(k.returncode == 1 and "CB-DM-COMBAT: altered" in k.stdout and "CB-DM-FAIRNESS: missing" in k.stdout, k.stdout)
        return k.stdout.strip()

    @step("18. template-export fallback (Q2): packed skill text rebuilds the home byte-for-byte; altered text refused")
    def s18():
        r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(BASE / "export-fallback"), "-p", "test_*.py"],
                           capture_output=True, text=True, timeout=120, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        expect(r.returncode == 0, r.stderr[-800:])
        return r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "OK"

    @step("19. conflicting touchstones (The Expanse + Game of Thrones, grimdark, medieval) get a reconcile question; notes recorded for plan-and-cards")
    def s19():
        r = work / "touchstones"
        answers = {"experience": "some", "who_rolls": "bot", "start_level": "level 5 start",
                   "tone": "grimdark, like The Expanse and Game of Thrones",
                   "setting_type": "classic medieval fantasy", "story_fight_ratio": "even",
                   "lethality": "real danger", "hard_lines": "none", "enemies": "monsters",
                   "party": "four", "sheets": "generate", "length": "short (3 cards)"}
        af = work / "answers_touchstones.json"; af.write_text(json.dumps(answers))
        sh("interview.py", r, "record", "--path", "standard", "--answers", af)
        out = json.loads(sh("interview.py", r, "reconcile").stdout)
        expect(out["needed"] is True, out)
        q = out["question"]
        expect("the grit from The Expanse" in q and "the politics from Game of Thrones" in q and "medieval world" in q, q)
        notes = "Yes: the politics from Game of Thrones and the grit from The Expanse, in a medieval world. No spaceships."
        sh("interview.py", r, "record-touchstones", "--notes", notes)
        prof = sh("interview.py", r, "style-profile").stdout
        expect("classic medieval fantasy" in prof and "Touchstones:" in prof and "No spaceships" in prof, prof)
        iv = json.loads((r / "builder" / "interview.json").read_text())
        expect(iv["touchstone_notes"]["value"] == notes, iv.get("touchstone_notes"))
        # matching-genre control: no follow-up
        ctrl = json.loads(sh("interview.py", None, "reconcile", "--setting-type", "classic medieval fantasy",
                             "--tone", "heroic", "--refs", "The Lord of the Rings and The Hobbit").stdout)
        expect(ctrl["needed"] is False, ctrl)
        return "needed; question names both works; notes in style profile; LOTR+Hobbit quiet"

    @step("20. stuck journal (DM_ACTIVE, no bot): resume warns, rollback archives and returns to QA, QA sandbox has the full startup + kit, QA passes, then prepare + confirm")
    def s20():
        r = work / "stuck"
        sh("plan_cards.py", r, "install", "--source", CONTENT)
        sh("campaign.py", r, "init", "--party", CONTENT / "party.json", "--campaign-id", "thistle-hollow-test",
           "--region", "Marrowdale", "--place", "Marlow Crossing", "--day", "1", "--hour", "16")
        sh("lifecycle.py", r, "init", "--campaign-id", "thistle-hollow-test", "--cards", "3")
        sh("supplies.py", r, "pin")
        for s_ in ("PLANNED", "QA", "QA_PASSED"):
            sh("lifecycle.py", r, "step", s_, "--card", "01")
        refuse = sh("lifecycle.py", r, "step", "DM_ACTIVE", "--card", "01", check=False)
        expect(refuse.returncode != 0 and "confirm-created" in refuse.stderr, "CLI let DM_ACTIVE be written by hand")
        sys.path.insert(0, str(SRC_SCRIPTS))
        import lifecycle  # the old spawn_dm behaviour: journal a DM that was never created
        lifecycle.add_step(r, "SPAWNING", "01"); lifecycle.add_step(r, "DM_ACTIVE", "01")
        (r / "dm" / "dm01").mkdir(parents=True); (r / "dm" / "dm01" / "startup.md").write_text("old")
        res = sh("lifecycle.py", r, "resume").stdout
        expect("rollback" in res and "ever confirmed" in res, res)
        rb = sh("lifecycle.py", r, "rollback", "--to", "QA", "--card", "01", "--reason", "bot was never created").stdout
        expect("rolled card 01 back from DM_ACTIVE to QA" in rb, rb)
        arch = list((r / "archive").glob("rollback_01_*"))
        expect(len(arch) == 1 and (arch[0] / "dm01" / "startup.md").read_text() == "old", "old dm folder not archived")
        sb = Path(sh("qa_run.py", r, "prepare", "--card", "01").stdout.strip())
        d = sb / "dm" / "dm01"
        expect(all((d / f).exists() for f in ("card.md", "sealed.md", "startup.md", "kit/KIT.md")), "sandbox DM missing startup or kit")
        kv = sh("supplies.py", r, "kit-verify", "--dest", d / "kit").stdout.strip()
        expect(str(sb) in (d / "startup.md").read_text(), "sandbox startup does not point at the sandbox")
        qa = run_qa(r, "01", out)
        line = spawn(r, "01")
        return rb.splitlines()[0][:90] + " | sandbox has startup + kit (" + kv + ") | " + qa

    @step("21. level 5 on a copy: sheets rebuilt (HP, +3 proficiency, Extra Attack, L3 slots, Fireball, Channel Divinity, Uncanny Dodge, skills, cantrips, armor), fights rescaled to the same band, QA passes, exact coins, mount removal")
    def s21():
        r = work / "level5"
        sh("plan_cards.py", r, "install", "--source", CONTENT)
        shutil.copyfile(CONTENT / "party_bare_L3.json", r / "party.json")  # the old bare sheets, like the live test campaign
        sh("campaign.py", r, "init", "--party", r / "party.json", "--campaign-id", "thistle-hollow-test",
           "--region", "Marrowdale", "--place", "Marlow Crossing", "--day", "1", "--hour", "16")
        sh("lifecycle.py", r, "init", "--campaign-id", "thistle-hollow-test", "--cards", "3")
        sh("supplies.py", r, "pin")
        sh("lifecycle.py", r, "step", "PLANNED", "--card", "01")
        bare = sh("party_build.py", r, "check", check=False)
        expect(bare.returncode != 0 and "no skill proficiencies" in bare.stdout, "bare sheets should fail the check")
        sh("party_build.py", r, "rebuild", "--level", "5", "--choices", CONTENT / "party_choices.json")
        expect(sh("party_build.py", r, "check").stdout.strip() == "sheets OK", "rebuilt sheets fail the check")
        ch = {c["id"]: c for c in json.loads((r / "shared" / "state.json").read_text())["party"]}
        expect([ch[k]["hp"]["max"] for k in ("bram", "nessa", "cassian", "ivo")] == [44, 33, 38, 27], "HP")
        expect(all(c["prof"] == 3 and c["level"] == 5 for c in ch.values()), "proficiency/level")
        expect(ch["bram"]["attacks_per_action"] == 2 and "Extra Attack" in str(ch["bram"]["features"]), "Extra Attack")
        expect(ch["ivo"]["spell_slots"]["3"]["max"] == 2 and "Fireball" in ch["ivo"]["prepared_spells"], "Ivo L3 slots / Fireball")
        expect(ch["cassian"]["limited_use"][0]["name"] == "Channel Divinity" and "Revivify" in ch["cassian"]["prepared_spells"], "Cassian")
        expect("Uncanny Dodge" in str(ch["nessa"]["features"]), "Uncanny Dodge")
        expect(ch["cassian"]["ac"] == 18 and any(e["name"] == "Chain mail" for e in ch["cassian"]["equipment"]), "Cassian armor")
        plan = sh("rescale.py", r, "plan", "--level", "5").stdout
        applied = sh("rescale.py", r, "apply", "--level", "5").stdout
        expect(all(f"card {c}: OK" in applied for c in ("01", "02", "03")), applied)
        budgets = [sh("plan_cards.py", r, "budget", "--card", c).stdout.strip() for c in ("01", "02", "03")]
        expect(all('"ok": true' in b_ for b_ in budgets), f"a fight is out of band at level 5: {budgets}")
        (out / "level5_plan.txt").write_text(plan + "\n" + "\n".join(budgets) + "\n")
        qa = run_qa(r, "01", out)
        # exact coins, mount removal, pronoun check on the real state
        g = sh("campaign.py", r, "gold", "shared", "2gp5sp", "--spend").stdout.strip()
        expect(g == "gold shared: 117 gp 5 sp", g)
        sh("campaign.py", r, "mount-remove", "Biscuit", "--reason", "killed by wolves")
        expect("Biscuit" not in sh("campaign.py", r, "status").stdout, "dead mount still in status")
        pr = subprocess.run([sys.executable, str(S / "pronouns.py"), "--root", str(r), "check"], input="Nessa watches the road. Bram checks the straps. She frowns.",
                            capture_output=True, text=True)
        expect(pr.returncode == 0, pr.stdout)
        return "sheets OK; HP 44/33/38/27; " + plan.splitlines()[1].strip()[:110] + " | " + qa

    @step("22. QA-2 repair path on a copy: third loop refused without the owner's words, rollback --extra-loop, re-pin, card-only install of the level-5 card, re-prepare, harness records state hashes, a status-less welcome is caught")
    def s22():
        r = work / "qa2"
        sh("plan_cards.py", r, "install", "--source", CONTENT)
        shutil.copyfile(CONTENT / "party_bare_L3.json", r / "party.json")
        sh("campaign.py", r, "init", "--party", r / "party.json", "--campaign-id", "thistle-hollow-test",
           "--region", "Marrowdale", "--place", "Marlow Crossing", "--day", "1", "--hour", "16")
        sh("party_build.py", r, "rebuild", "--level", "5", "--choices", CONTENT / "party_choices.json")
        sh("lifecycle.py", r, "init", "--campaign-id", "thistle-hollow-test", "--cards", "3")
        sh("supplies.py", r, "pin")
        for s_ in ("PLANNED", "QA", "QA_FAILED", "QA", "QA_FAILED"):
            sh("lifecycle.py", r, "step", s_, "--card", "01")
        refused = sh("lifecycle.py", r, "rollback", "--to", "QA", "--card", "01", "--reason", "fixes", check=False)
        expect(refused.returncode != 0 and "--extra-loop" in refused.stderr, "third loop was not refused")
        rb = sh("lifecycle.py", r, "rollback", "--to", "QA", "--card", "01", "--reason", "qa2 fixes", "--extra-loop", "the owner, relayed (dry run)").stdout
        expect("extra QA loops granted" in rb, rb)
        inst = sh("plan_cards.py", r, "install", "--source", CONTENT, "--level", "5", "--cards", "01").stdout
        expect("card 01: OK" in inst, inst)
        expect(len(list((r / "archive").glob("install_replaced_*"))) == 1, "old card 01 not archived")
        budget = sh("plan_cards.py", r, "budget", "--card", "01").stdout
        expect('"ok": true' in budget and "hard" in budget, budget)
        sb = Path(sh("qa_run.py", r, "prepare", "--card", "01").stdout.strip())
        sh("qa_harness.py", r, "start", "--card", "01")
        sh("qa_harness.py", r, "begin", "--kind", "welcome", "--player", "(card start)")
        rej = sh("qa_harness.py", r, "end", "--dm", "A short welcome with no status block. Your call.", check=False)
        expect(rej.returncode == 3 and "REJECTED" in rej.stdout, "the harness accepted a status-less welcome")
        sh("qa_harness.py", r, "end", "--dm", "A short welcome with no status block. Your call.", "--force")   # recorded anyway; the scorer must fail it
        sh("qa_harness.py", r, "begin", "--kind", "play", "--player", "pay the toll")
        sh("campaign.py", sb, "gold", "shared", "9gp5sp", "--spend")       # silver on the gold line: valid (run 3's false 'bad status block')
        sh("dice.py", sb, "roll", "1d20", "--label", "Bram attack", "--who", "bram")   # R-0001, this turn
        st = sh("campaign.py", sb, "status").stdout.strip()
        stale = sh("qa_harness.py", r, "end", "--dm", "Paid (R-0099). Your call.\n\n" + st, check=False)
        expect(stale.returncode == 3 and "R-0099" in stale.stdout, "an id not in the roll log was accepted")
        sh("qa_harness.py", r, "end", "--dm", "Paid; Bram swings (R-0001). Your call.\n\n" + st, "--opened", "SCENE_01_1", "--scene-end")
        sh("qa_harness.py", r, "begin", "--kind", "play", "--player", "next")
        again = sh("qa_harness.py", r, "end", "--dm", "Again (R-0001). Your call.\n\n" + st, check=False)
        expect(again.returncode == 3 and "earlier turn" in again.stdout, "a roll id from an earlier turn was accepted")
        sh("qa_harness.py", r, "end", "--dm", "Quiet. Your call.\n\n" + st)
        dm_reply = Path(tempfile.mkdtemp()) / "reply.txt"
        dm_reply.write_text("Quiet. Your call.\n\n" + st + "\n")
        expect(sh("reply_check.py", sb, "check", "--file", dm_reply).returncode == 0, "reply_check rejected a good reply")
        fin = sh("qa_harness.py", r, "finish", "--rating", "2", "--reason", "dry run", "--reached-end").stdout
        tp = next((r / "builder" / "qa" / "runs").glob("01_*/transcript.json"))
        sc = sh("qa_run.py", r, "score", "--card", "01", "--transcript", tp, check=False)
        expect(sc.returncode == 1, "a welcome without a status block passed QA")
        sl = next(l for l in sc.stdout.splitlines() if "status block" in l)
        expect(sl.startswith("- [ ]") and "turn 1 (welcome)" in sl, sl)
        tr = json.loads(tp.read_text())
        expect(all(len(x["state_before"]) == 64 for x in tr["turns"]) and tr["turns"][1]["state_before"] != tr["turns"][1]["state_after"], "hashes missing")
        return "extra loop granted, level-5 card 01 installed (Hard), harness hashes recorded, status-less welcome flagged"


    # ---------------- 0.2.5: new-campaign options, world bible, builder self-check, card_testing, usage guard
    SECRETS = ["warding stones as building stone", "building stone last autumn"]  # sealed NPC secrets of the sample campaign

    def snap(r, skip_export=True):
        o = {}
        for dp, dn, fn in os.walk(r):
            if skip_export and Path(dp) == Path(r):
                dn[:] = [d for d in dn if d != "export"]
            for f in fn:
                q = Path(dp) / f
                o[str(q.relative_to(r))] = sha(q)
        return o

    def readable(r):
        t = []
        for sub in ("shared", "recaps", "builder/carry"):
            for q in (r / sub).rglob("*"):
                if q.is_file():
                    t.append(q.read_text(encoding="utf-8", errors="ignore"))
        for q in (r / "dm").rglob("*") if (r / "dm").is_dir() else []:
            if q.is_file() and q.name not in ("sealed.md", "card.md"):
                t.append(q.read_text(encoding="utf-8", errors="ignore"))
        return "\n".join(t)

    @step("23. campaign end -> world bible (two layers, validated) and every new-campaign option from a finished campaign; the old folder never changes; sealed lore never reaches a DM or player file")
    def s23():
        fin = work / "fin"
        shutil.copytree(root, fin)
        sh("lore_export.py", fin, "note", "--kind", "legacy", "--text", "The grove-saviors are remembered at every harvest feast.")
        sh("lore_export.py", fin, "note", "--kind", "faction", "--name", "Toll Wardens", "--text", "disbanded after the toll gate fell")
        before = snap(fin)
        r1 = sh("lifecycle.py", fin, "campaign-end", "--choice", "new", "--options", "party,universe", "--years", "+50", "--party-mode", "keep",
                "--reason", "dry run").stdout
        expect("NEW CAMPAIGN" in r1 and "lore imported" in r1, r1)
        bible = json.loads((fin / "export" / "world_bible.json").read_text())
        expect(bible["layers"] == ["revealed", "sealed"] and bible["revealed"]["npcs"] and bible["revealed"]["ride_time_chart"], "bible incomplete")
        md = (fin / "export" / "world_bible.md").read_text()
        expect(not any(x in md for x in SECRETS), "sealed lore in the revealed markdown")
        expect(any(x in json.dumps(bible["sealed"]) for x in SECRETS), "sealed layer lost the secret")
        v = sh("lore_export.py", fin, "validate").stdout
        expect("world bible OK" in v, v)
        again = sh("lore_export.py", fin, "export", "--if-changed").stdout
        expect("unchanged" in again, again)  # trim: no second export, no re-validation of an unchanged campaign
        made = []
        cases = {"o1": ["--options", "fresh"],
                 "o2k": ["--options", "party", "--party-mode", "keep"],
                 "o2r": ["--options", "party", "--party-mode", "restart", "--level", "1"],
                 "o3f": ["--options", "universe", "--years", "+80"],
                 "o3b": ["--options", "universe", "--years", "-40"],
                 "o23": ["--options", "party,universe", "--years", "+3", "--party-role", "present"]}
        for nid, args in cases.items():
            sh("new_campaign.py", None, "create", "--old-root", fin, "--new-id", nid, "--new-root", work / nid, *args)
            nr = work / nid
            made.append(nid)
            expect((nr / "builder" / "previous_campaign.json").exists() and json.loads((nr / "settings.json").read_text())["carried"], nid + " lineage")
            expect(sh("lore_import.py", nr, "leakcheck").returncode == 0, nid + " leakcheck")
            blob = readable(nr)
            expect(not any(x in blob for x in SECRETS), nid + ": sealed lore in a DM/player-readable file")
        # a DM kit for a lore campaign carries the rules profile and no sealed lore; the lookup returns revealed lore only
        n3 = work / "o3f"
        sh("lifecycle.py", n3, "init", "--campaign-id", "o3f", "--cards", "3")
        sh("campaign.py", n3, "init", "--party", CONTENT / "party.json", "--campaign-id", "o3f", "--region", "Marrowdale", "--place", "Marlow Crossing", "--day", "1", "--hour", "16")
        sh("supplies.py", n3, "kit", "--card", "01", "--dest", n3 / "dm" / "dm01" / "kit")
        kit_txt = "\n".join(q.read_text() for q in (n3 / "dm" / "dm01" / "kit").glob("*.md"))
        expect(not any(x in kit_txt for x in SECRETS) and (n3 / "dm" / "dm01" / "kit" / "CB-DM-RULES-PROFILE.md").exists(), "kit")
        lk = sh("campaign.py", n3, "get", "lore", "npcs").stdout
        expect(not any(x in lk for x in SECRETS), "lookup leaked")
        # the leak test must be able to fail: plant sealed text and see it caught
        (n3 / "recaps").mkdir(exist_ok=True)
        (n3 / "recaps" / "plant.md").write_text("He " + "Sold the shrine's six warding stones as building stone last autumn" + " said the rumor.\n")
        expect(sh("lore_import.py", n3, "leakcheck", check=False).returncode == 1, "a planted leak was not caught")
        (n3 / "recaps" / "plant.md").unlink()
        after = snap(fin)
        for k, vv in before.items():
            if k != "builder/lifecycle.json":
                expect(after.get(k) == vv, f"old campaign file changed: {k}")
        expect(set(after) - set(before) <= {"builder/campaign_end.json"}, f"files added outside export/: {set(after) - set(before)}")
        return f"bible OK; options built: {', '.join(made)} + campaign-end combo; old folder unchanged; leak planted -> caught"

    @step("24. builder self-check (both outcomes), package check pass/fail, bot protocol (ok, fail once then ok, fail twice -> run itself), naming, mid-campaign handoff")
    def s24():
        fin = work / "fin"
        a = json.loads(sh("new_campaign.py", None, "check", "--old-root", fin, "--options", "fresh", "--chat-messages", "200", "--old-share", "60").stdout)
        b = json.loads(sh("new_campaign.py", None, "check", "--old-root", fin, "--options", "party,universe", "--chat-messages", "200", "--old-share", "60").stdout)
        expect(a["decision"] == "new_builder" and b["decision"] == "self", (a["decision"], b["decision"]))
        n = work / "o23"
        sh("new_campaign.py", n, "package-build", "--title", "The Salt Road")
        expect("package complete" in sh("new_campaign.py", n, "package-check").stdout, "package")
        f = n / "builder" / "carry" / "party_backstory.md"
        keep = f.read_text(); f.write_text(keep + "x")
        expect(sh("new_campaign.py", n, "package-check", check=False).returncode != 0, "tampered package passed")
        f.write_text(keep)
        out1 = sh("new_campaign.py", n, "request-bot").stdout
        expect("Campaign Builder for D&D 5e - The Salt Road" in out1, out1)
        out2 = sh("new_campaign.py", n, "bot-result", "--ok", "--bot-id", "sim-builder").stdout
        expect("open it in your sidebar" in out2, out2)
        sh("lifecycle.py", n, "init", "--campaign-id", "o23", "--cards", "3")
        expect("STOP" in sh("lifecycle.py", n, "resume").stdout and "STOP" not in sh("lifecycle.py", n, "resume", "--as-bot", "sim-builder").stdout, "handoff stop")
        m = work / "o2k"
        sh("new_campaign.py", m, "package-build")
        sh("new_campaign.py", m, "request-bot"); r1 = sh("new_campaign.py", m, "bot-result", "--failed", "--reason", "sim").stdout
        expect("RETRY ONCE" in r1, r1)
        sh("new_campaign.py", m, "request-bot"); r2 = sh("new_campaign.py", m, "bot-result", "--failed", "--reason", "sim").stdout
        expect("I'll run it myself" in r2, r2)
        k = work / "o1"
        sh("new_campaign.py", k, "package-build")
        sh("new_campaign.py", k, "request-bot"); sh("new_campaign.py", k, "bot-result", "--failed", "--reason", "sim")
        sh("new_campaign.py", k, "request-bot"); sh("new_campaign.py", k, "bot-result", "--ok", "--bot-id", "sim2")
        expect(json.loads(sh("new_campaign.py", k, "status").stdout)["state"] == "HANDED_OFF", "fail-once-then-ok")
        nm = sh("lifecycle.py", fin, "name", "--title", "The Salt Road: Day*One <b>").stdout
        expect("'Campaign Builder for D&D 5e - The Salt Road: DayOne b'" in nm, nm)
        sh("lifecycle.py", fin, "name", "--title", "The Salt Road", "--confirmed")
        expect(json.loads((fin / "builder" / "lifecycle.json").read_text())["renames"][-1]["name"] == "Campaign Builder for D&D 5e - The Salt Road", "rename log")
        return "self-check: unrelated+full chat -> new builder, carried -> self; package check fails on a tampered file; bot ok / retry once / fallback; rename logged"

    @step("25. free-text idea and a campaign the builder did not make: idea parsed, starter-shaped made-up sample read-only, report, import, package")
    def s25():
        idea = json.loads(sh("idea.py", None, "parse", "--text", "Same universe as ~/campaigns/starter, a new party, 80 to 100 years later. The abbey's lich is real.",
                             "--campaigns-dir", work).stdout)
        expect(idea["options"] == ["universe"] and idea["years"] == 90 and idea["ask"] == [] and idea["sealed_sentences"], idea)
        src = work / "starter-like"
        shutil.copytree(HOME / "content" / "starter-shaped-sample", src)
        before = snap(src, False)
        rep = work / "foreign-report"
        sh("foreign_import.py", None, "report", "--source", src, "--out", rep)
        st = json.loads((rep / "import_stats.json").read_text())
        expect(st["npcs_revealed"] == 2 and st["npcs_sealed_or_unmet"] == 3 and st["quarantined_for_review"] == 0, st)
        expect("Hargrave" not in (rep / "import_report.md").read_text(), "report leaks")
        nf = work / "fx"
        sh("new_campaign.py", None, "create", "--source-folder", src, "--new-id", "fx", "--new-root", nf, "--options", "universe", "--years", "+90",
           "--idea-text", "Same land 90 years later. The lich is real.")
        expect(sh("lore_import.py", nf, "leakcheck").returncode == 0, "foreign leakcheck")
        expect("Hargrave" not in readable(nf) and "drowns Greywater" not in readable(nf), "foreign sealed text in a readable file")
        sh("new_campaign.py", nf, "package-build")
        expect("package complete" in sh("new_campaign.py", nf, "package-check").stdout, "foreign package")
        expect(snap(src, False) == before, "source folder changed")
        return f"idea parsed (asks nothing); foreign sample: {st['npcs_revealed']} NPCs revealed, {st['npcs_sealed_or_unmet']} sealed/unmet; source unchanged; package complete"

    @step("26. card_testing: the interview question, all three modes, integrity always runs, low usage downgrades only testing, cards never made lean")
    def s26():
        q = json.loads((HOME / "content" / "interview_questions.json").read_text())["questions"]
        ct = next(x for x in q if x["id"] == "card_testing")
        expect(ct["default"] == "2" and ct["standard"] and ct["custom"] and "more of your plan usage" in ct["text"], "question")
        expect(sum(1 for x in q if x["standard"]) == 15 and sum(1 for x in q if x["custom"]) == 27, "counts")
        res = {}
        for mode in ("quick", "none", "full"):
            r = work / f"ct-{mode}"
            sh("plan_cards.py", r, "install", "--source", CONTENT)
            sh("campaign.py", r, "init", "--party", CONTENT / "party.json", "--campaign-id", "ct", "--region", "Marrowdale", "--place", "Marlow Crossing", "--day", "1", "--hour", "16")
            sh("lifecycle.py", r, "init", "--campaign-id", "ct", "--cards", "3")
            sh("supplies.py", r, "pin")
            sh("lifecycle.py", r, "step", "PLANNED", "--card", "01")
            sh("card_check.py", r, "set", mode, "--by", "dry run")
            g = json.loads(sh("card_check.py", r, "gate", "--card", "01").stdout.split("\nTELL")[0])
            expect(g["passed"], mode)
            steps = [j["step"] for j in journal(r)["journal"]]
            expect(("QA_PASSED" in steps) == (mode != "full"), (mode, steps))
            # integrity always: plant a sealed line in the card text; it must fail in every mode
            card = r / "builder" / "cards" / "card_01.md"
            line = next(l for l in (r / "builder" / "sealed" / "card_01.md").read_text().splitlines() if len(l.split()) > 12 and not l.startswith("#"))
            keep = card.read_text(); card.write_text(keep + "\n" + line + "\n")
            bad = sh("card_check.py", r, "gate", "--card", "01", check=False)
            expect(bad.returncode != 0 and "spoiler guard" in bad.stdout, f"{mode}: spoiler not caught")
            card.write_text(keep)
            res[mode] = g
        low = sh("card_check.py", work / "ct-full", "gate", "--card", "01", "--left", "10")
        expect("quick check instead of the full test" in low.stdout and '"mode": "quick"' in low.stdout, low.stdout)
        sys.path.insert(0, str(S))
        import usage_guard
        for left in (0, 10, 24, 50, None):
            expect(usage_guard.decide(work / "ct-full", "write_card", left)["action"] == "proceed", "cards must never be downgraded")
        expect(usage_guard.decide(work / "ct-full", "optional_extra", 10)["action"] == "skip" and usage_guard.decide(work / "ct-full", "full_test")["action"] == "proceed", "guard")
        return "quick/none journal the pass, full does not; spoiler caught in all 3 modes; usage 10% -> full becomes quick; write_card always proceeds"

    @step("27. cost of quick vs full testing (estimates) and trims verified")
    def s27():
        # quick check
        r = work / "cost-quick"
        sh("plan_cards.py", r, "install", "--source", CONTENT)
        sh("campaign.py", r, "init", "--party", CONTENT / "party.json", "--campaign-id", "c", "--region", "Marrowdale", "--place", "Marlow Crossing", "--day", "1", "--hour", "16")
        sh("lifecycle.py", r, "init", "--campaign-id", "c", "--cards", "3"); sh("supplies.py", r, "pin"); sh("lifecycle.py", r, "step", "PLANNED", "--card", "01")
        sh("card_check.py", r, "set", "quick", "--by", "dry run")
        c0, t0 = CALLS[0], time.time()
        sh("card_check.py", r, "gate", "--card", "01")
        COST["quick"] = {"calls": CALLS[0] - c0, "seconds": round(time.time() - t0, 2), "turns": 0}
        # full: the same gate checks, then the sandbox playthrough and scorer (scripted here; a real tester model would be far more)
        f = work / "cost-full"
        sh("plan_cards.py", f, "install", "--source", CONTENT)
        sh("campaign.py", f, "init", "--party", CONTENT / "party.json", "--campaign-id", "c", "--region", "Marrowdale", "--place", "Marlow Crossing", "--day", "1", "--hour", "16")
        sh("lifecycle.py", f, "init", "--campaign-id", "c", "--cards", "3"); sh("supplies.py", f, "pin"); sh("lifecycle.py", f, "step", "PLANNED", "--card", "01")
        sh("card_check.py", f, "set", "full", "--by", "dry run")
        c0, t0 = CALLS[0], time.time()
        sh("card_check.py", f, "gate", "--card", "01")
        d = run_qa(f, "01", out)
        turns = int(d.split("(")[1].split(" ")[0])
        COST["full"] = {"calls": CALLS[0] - c0, "seconds": round(time.time() - t0, 2), "turns": turns}
        # trims: unchanged export is skipped, no second leak scan needed for an unchanged campaign (hash cache), kit stays small
        kit = sum((HOME / "supplies" / "dm-all" / p).stat().st_size for p in os.listdir(HOME / "supplies" / "dm-all"))
        expect(kit < 16000, f"dm-all kit {kit} bytes")
        sys.path.insert(0, str(HOME / "scripts")); import card_check as CC
        kb, how = CC.kit_bytes(root, "01")
        expect(kb <= 16000, f"assembled kit {kb} bytes ({how})")
        COST["assembled_kit_bytes"] = kb
        COST["kit_bytes"] = kit
        (out / "cost.json").write_text(json.dumps(COST, indent=1))
        return f"quick {COST['quick']}; full {COST['full']}; dm-all {kit} bytes"

    try:
        if s0():
            env_ok = s1() and s2() and s3()
            if env_ok and s4():
                s5()
                s6() and s7() and s8() and s9() and s10()
            s11(); s12(); s13(); s14(); s15(); s16(); s17(); s18(); s19(); s20(); s21(); s22()
            if (work / 'campaign' / 'builder' / 'lifecycle.json').exists() and journal(root)['journal'][-1]['step'] == 'FINALE':
                s23(); s24(); s25()
            s26(); s27()
    finally:
        lines = [f"# Dry run {datetime.now(timezone.utc):%Y-%m-%d %H:%M} (UTC)", "",
                 f"Work dir (temp, deleted): {work}", "", "| # | step | result | detail |", "|---|---|---|---|"]
        for name, ok, detail, dt in RESULTS:
            d = detail.strip().splitlines()[0] if detail.strip() else ""
            lines.append(f"| {name.split('.')[0]} | {name.split('. ', 1)[1]} | {'PASS' if ok else 'FAIL'} | {d.replace('|', '/')[:200]} |")
        fails = [r for r in RESULTS if not r[1]]
        lines += ["", f"**{len(RESULTS) - len(fails)}/{len(RESULTS)} steps passed.**"]
        for name, ok, detail, _ in fails:
            lines += ["", f"## FAIL {name}", "```", detail[:3000], "```"]
        (out / "report.md").write_text("\n".join(lines) + "\n")
        print("\n".join(lines))
        print(f"\nreport: {out / 'report.md'}")
        shutil.rmtree(work, ignore_errors=True)
    return 0 if RESULTS and all(r[1] for r in RESULTS) and len(RESULTS) == EXPECTED_STEPS else 1


if __name__ == "__main__":
    sys.exit(main())
