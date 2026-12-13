#!/usr/bin/env python3
"""Interview runner. The player picks Standard (15) or Custom (27) BEFORE any question (Q6).
Edition is fixed to 5e 2014 in the first shipped template and is never asked (Q1).

  interview.py path-question                        the one question asked first
  interview.py questions --path standard|custom [--with-optional]   numbered batches to ask
  interview.py record --path standard --answers answers.json [--carried-ok]   writes builder/interview.json (defaults fill the rest)
  interview.py prefill [--root R] [--path standard|custom]     (0.2.5) answers carried over from an earlier campaign: show them all to the
        player, let them change any; then record with --carried-ok so the unchanged ones are stored as source 'carried'.
  interview.py start-level                          prints the chosen starting level (1-5) for party_build.py
  interview.py style-profile                        writes builder/style_profile.md and prints the read-back
  interview.py reconcile [--root R] [--setting-type T] [--tone T] [--refs TEXT]
      if named examples span genres or conflict with the setting, prints a one-question follow-up (JSON)
  interview.py record-touchstones --notes TEXT      saves touchstone_notes on interview.json for plan-and-cards
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_json, atomic_write_text, campaign_root, ensure_layout, now_iso, paths, read_json  # noqa: E402

BANK = Path(__file__).resolve().parent.parent / "content" / "interview_questions.json"


def bank(path=None):
    return json.loads(Path(path or BANK).read_text(encoding="utf-8"))


def selected(b, path, with_optional=False):
    if path not in ("standard", "custom"):
        raise SystemExit("ERROR: path must be standard or custom; ask the path question first")
    qs = [q for q in b["questions"] if q[path]]
    if path == "custom" and with_optional:
        qs += [q for q in b["questions"] if q.get("optional")]
    return qs


def parse_start_level(text):
    """First whole number 1-5 in the answer ('level 5 start...' -> 5). Raises on none (tables cover levels 1-5)."""
    words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
    s = re.sub(r"\b(" + "|".join(words) + r")\b", lambda w: str(words[w.group(1).lower()]), str(text), flags=re.I)
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\b", s)
    if not m:
        raise SystemExit(f"ERROR: could not read a starting level from '{text}'. Ask again: a number from 1 to 5")
    n = int(m.group(1))
    if not 1 <= n <= 5:
        raise SystemExit(f"ERROR: this template builds sheets for levels 1-5; '{text}' says {n}. Ask the player to pick 1-5")
    return n


def batches(qs, size):
    return [qs[i:i + size] for i in range(0, len(qs), size)]


def record(root, path, answers, b=None, with_optional=False, carried_ok=False):
    b = b or bank()
    qs = selected(b, path, with_optional)
    asked = {q["id"] for q in qs}
    unknown = set(answers) - {q["id"] for q in b["questions"]}
    if unknown:
        raise SystemExit(f"ERROR: unknown answer ids: {sorted(unknown)}")
    if "edition" in answers:
        raise SystemExit("ERROR: edition is not asked in the first shipped template (5e 2014 only)")
    extra = set(answers) - asked
    if extra:
        raise SystemExit(f"ERROR: answers given for questions not on the {path} path: {sorted(extra)}")
    if "start_level" in answers:
        parse_start_level(answers["start_level"])  # refuse an unreadable or unsupported level before anything is written
    carried = (read_json(paths(root)["builder"] / "carry" / "prefill.json") or {}).get("answers", {})
    pending = [k for k in carried if k in asked and k not in answers]
    if pending and not carried_ok:
        raise SystemExit("ERROR: carried answers not confirmed: " + ", ".join(pending) + ". Show them to the player (`interview.py prefill`), "
                         "then record with --carried-ok (or answer them)")
    carried_ids = set((read_json(paths(root)["builder"] / "carry" / "prefill.json") or {}).get("answers", {})) if carried_ok else set()
    missing = [q["id"] for q in qs if q["id"] not in answers and q["id"] not in carried_ids and q["default"] is None]
    if missing:
        raise SystemExit(f"ERROR: these have no default and must be answered: {missing}")
    out = {"path": path, "recorded_at": now_iso(root), "edition": b["edition"]["value"], "answers": {}}
    for q in b["questions"]:
        if q["id"] in answers:
            out["answers"][q["id"]] = {"value": answers[q["id"]], "source": "player"}
        elif q["id"] in carried and carried_ok:
            out["answers"][q["id"]] = {"value": carried[q["id"]]["value"], "source": "carried", "from": carried[q["id"]].get("from", "")}
        else:
            out["answers"][q["id"]] = {"value": q["default"], "source": "default"}
    asked_n = sum(1 for v in out["answers"].values() if v["source"] == "player")
    out["asked_count"] = len(qs)
    out["answered_count"] = asked_n
    ensure_layout(root)
    atomic_write_json(paths(root)["builder"] / "interview.json", out)
    s = read_json(Path(root) / "settings.json", {}) or {}
    s["watchdog_enabled"] = False  # scheduled watchdog removed 2026-12-05; never enable
    s["start_level"] = parse_start_level(out["answers"]["start_level"]["value"])
    s["dm_message_cap"] = 250  # fixed (Q7); the interview never asks about session length or messages per sitting
    from combat_mode import mode_from_answer
    fp = out["answers"].get("fight_pacing", {}).get("value", "2")
    try:
        s["combat_mode"] = mode_from_answer(fp)  # fight_pacing answer -> 1 turn-by-turn, 2 bosses turn-by-turn/others auto, 3 all auto
    except ValueError:
        raise SystemExit(f"ERROR: fight_pacing must be 1, 2 or 3 (got {fp!r})")
    from card_check import parse_mode, DEFAULT as CT_DEFAULT
    ct = out["answers"].get("card_testing", {}).get("value", "2")
    try:
        s["card_testing"] = parse_mode(ct)  # 1 full, 2 quick (default), 3 none; changeable later (card_check.py set)
    except ValueError:
        raise SystemExit(f"ERROR: card_testing must be 1, 2 or 3 (got {ct!r})")
    from difficulty import parse_tier
    dt = out["answers"].get("difficulty_tier", {}).get("value", "3")
    try:
        s["difficulty_tier"] = parse_tier({"1": "easy", "2": "normal", "3": "hard", "4": "brutal"}.get(str(dt).strip(), dt))  # 0.2.6
    except ValueError as ex:
        raise SystemExit(f"ERROR: difficulty_tier: {ex}")
    from plan_cards import ratio_bucket
    sfr = out["answers"].get("story_fight_ratio", {}).get("value", "even split")
    if ratio_bucket(sfr) is None:  # 0.2.6: never record a ratio the fights-per-card check cannot read
        raise SystemExit(f"ERROR: story_fight_ratio: could not read '{sfr}'. Ask again: 1 story-heavy, 2 even split, or 3 fight-heavy")
    s["story_fight_ratio"] = ratio_bucket(sfr)
    s["staged_bosses"] = True  # 0.2.7 (the owner 2026-12-12): boss / set-piece fights are staged; the stage count comes from difficulty_tier
    # 0.2.7 (playtest m15/B14): the BOOTSTRAP step 4 keys are always present, whichever ran first (never overwritten if set)
    s.setdefault("scripts_dir", str(Path(__file__).resolve().parent))
    s.setdefault("dice_companion_url", "")
    s.setdefault("watchdog_threshold_minutes", 60)
    atomic_write_json(Path(root) / "settings.json", s)
    # 0.2.6: every campaign gets a rules profile (tone, lethality, hard lines, address, narration, crits, difficulty...) in its DM kits
    import rules_profile as RP
    prev = read_json(paths(root)["builder"] / "previous_campaign.json") or {}
    pr = prev.get("previous_root")
    kind = prev.get("source_kind")
    RP.write(root, RP.build(root, source_root=pr if kind == "builder" else None, source_folder=pr if kind == "foreign" else None,
                            interview_from=pr if kind == "builder" else None))
    return out


def _tier(root):
    from difficulty import get_tier, DESCRIBE
    t = get_tier(root)
    return f"{t} ({DESCRIBE[t]})" if t else "not set (before 0.2.6)"


def style_profile(root):
    iv = read_json(paths(root)["builder"] / "interview.json")
    if iv is None:
        raise SystemExit("ERROR: no interview.json")
    a = {k: v["value"] for k, v in iv["answers"].items()}
    party = a["party"]
    if isinstance(party, list):
        party_s = "; ".join(f"{c['name']} ({c['pronouns']}, {c['class']})" for c in party)
    else:
        party_s = str(party)
    lvl = parse_start_level(a["start_level"]) if a.get("start_level") else "not recorded"
    notes = (iv.get("touchstone_notes") or {}).get("value") or ""
    touch_line = f"- Touchstone notes: {notes}\n" if notes else ""
    md = f"""# Style profile (tester persona)

Path: {iv['path']} · Edition: {iv['edition']}

- Experience: {a['experience']}. Rolls: {a['who_rolls']}. Address as: {a['address']}. Start level: {lvl}.
- Tone: {a['tone']}. Setting type: {a['setting_type']}. Humor: {a['humor']}. Story vs fights: {_ratio_label(a['story_fight_ratio'])}. Lethality: {a['lethality']}.
- Hard lines: {a['hard_lines']}. Enemies: {a['enemies']}.
- Party: {party_s}.
- Narration: {a['narration']}. Fights: {a['fight_pacing']}. Fight difficulty: {_tier(root)}. Prep: {a['difficulty']}.
- Bookkeeping: {a['bookkeeping']}. Recommendations: {a['recommendations']}. Self-correct DM errors: {a['self_correct']}.
- Crits: {a['crits']}. Retcons: {a['retcons']}. Twists: {a['twists']}.
{touch_line}
How this player plays (for the tester): walks in and swings when a fight starts, asks "can I...?" questions before
committing, skips bookkeeping, and expects one message per turn ending in the status block.
"""
    atomic_write_text(paths(root)["builder"] / "style_profile.md", md)
    readback = ("Here's how I understood your style. Fix anything.\n"
                f"Tone {a['tone']}, {a['lethality']}, fights {(_tier(root).split(' (')[0])}, {_ratio_label(a['story_fight_ratio'])}; enemies: {a['enemies']}; "
                f"hard lines: {a['hard_lines']}; party: {party_s}; length: {a['length']}; "
                f"setting type: {a['setting_type']}; start level {lvl}.") + (f" Touchstones: {notes}." if notes else "")
    return md, readback


def _ratio_label(v):
    """0.2.7 (playtest m10/B11): read-backs say 'even split', never the raw answer code '2'."""
    from plan_cards import ratio_bucket
    return {"story-heavy": "story-heavy", "balanced": "even split", "fight-heavy": "fight-heavy"}.get(ratio_bucket(v), str(v))


# Published-work touchstones (genre labels + a short "what to take" hint). Used only to notice
# mixed-genre or setting-conflicting references and to draft one clarifying question.
TOUCHSTONES = [
    {"names": ["the expanse", "expanse"], "label": "The Expanse", "genre": "sci-fi", "take": "the grit"},
    {"names": ["game of thrones", "a song of ice and fire", "asoiaf"], "label": "Game of Thrones", "genre": "medieval", "take": "the politics"},
    {"names": ["the lord of the rings", "lord of the rings", "lotr"], "label": "The Lord of the Rings", "genre": "medieval", "take": "the fellowship and the long road"},
    {"names": ["the hobbit"], "label": "The Hobbit", "genre": "medieval", "take": "the cozy road and the dragon"},
    {"names": ["a wizard of earthsea", "earthsea"], "label": "Earthsea", "genre": "fantasy", "take": "the quiet magic"},
    {"names": ["spelljammer"], "label": "Spelljammer", "genre": "sci-fantasy", "take": "the ships among the stars"},
    {"names": ["eberron"], "label": "Eberron", "genre": "sci-fantasy", "take": "the magitech"},
    {"names": ["the witcher"], "label": "The Witcher", "genre": "medieval", "take": "the monster-hunting grit"},
    {"names": ["dune"], "label": "Dune", "genre": "sci-fi", "take": "the politics and the desert"},
    {"names": ["star wars"], "label": "Star Wars", "genre": "sci-fantasy", "take": "the space-opera sweep"},
    {"names": ["dark souls"], "label": "Dark Souls", "genre": "medieval", "take": "the ruined-world tone"},
    {"names": ["elden ring"], "label": "Elden Ring", "genre": "medieval", "take": "the ruined-world tone"},
    {"names": ["firefly", "serenity"], "label": "Firefly", "genre": "sci-fi", "take": "the frontier caravan grit"},  # 0.2.8 m11
    {"names": ["blade runner"], "label": "Blade Runner", "genre": "sci-fi", "take": "the rain-soaked mood"},
    # 0.2.7 (playtest brutal B11 / normal m11)
    {"names": ["the black company", "black company"], "label": "The Black Company", "genre": "medieval", "take": "the grim mercenary company"},
    {"names": ["mad max", "fury road"], "label": "Mad Max", "genre": "post-apocalyptic", "take": "the desperate, relentless road war"},
    {"names": ["pirates of the caribbean"], "label": "Pirates of the Caribbean", "genre": "early-modern", "take": "the swashbuckling and the cursed treasure"},
    {"names": ["conan"], "label": "Conan", "genre": "medieval", "take": "the sword-and-sorcery brawn"},
    {"names": ["berserk"], "label": "Berserk", "genre": "medieval", "take": "the dark, brutal tone"},
]
TOUCHSTONE_CUE = re.compile(r"(?:\blike|\bsuch as|\bas in|\binspired by|\bthink|\bvibes? of|\bin the style of)\s+([^.;:!?]+)", re.I)
GENRE_KEYWORDS = {
    "sci-fi": ["sci-fi", "scifi", "science fiction", "spaceship", "starship", "space opera", "cyberpunk"],
    "sci-fantasy": ["sci-fantasy", "spelljammer", "magitech", "science fantasy"],
    "medieval": ["medieval", "middle ages", "knights", "castle"],
    "fantasy": ["high fantasy", "epic fantasy"],
    "early-modern": ["pirate", "musket", "flintlock", "age of sail"],
    "post-apocalyptic": ["post-apocalyptic", "wasteland"],
}
SETTING_GENRE = {
    "classic medieval fantasy": "medieval",
    "low-magic and gritty": "medieval",
    "high fantasy": "fantasy",
    "sci-fantasy": "sci-fantasy",
    "custom": "custom",
}


def _norm(s):
    return " ".join((s or "").lower().replace("’", "'").split())


def setting_genre(setting_type):
    s = _norm(setting_type)
    for k, g in SETTING_GENRE.items():
        if s == k or s.startswith(k):
            return g
    if s.startswith("sci-fantasy") or "spelljammer" in s or "magitech" in s:
        return "sci-fantasy"
    if "low-magic" in s or "gritty" in s:
        return "medieval"
    if "high fantasy" in s:
        return "fantasy"
    if s in ("fantasy", "classic fantasy", "medieval fantasy"):
        return "medieval"
    return "custom"


def setting_world_phrase(setting_type):
    g = setting_genre(setting_type)
    return {
        "medieval": "medieval",
        "fantasy": "high-fantasy",
        "sci-fantasy": "sci-fantasy (5e-compatible)",
        "sci-fi": "sci-fi",
        "custom": "the world you described",
    }.get(g, g or "fantasy")


def detect_touchstones(text):
    """Return [{'name', 'genre', 'take'}, ...] for works or genre cues found in free text."""
    blob = _norm(text)
    if not blob:
        return []
    found, seen = [], set()
    for w in TOUCHSTONES:
        if any(n in blob for n in w["names"]):
            key = w["names"][0]
            if key not in seen:
                seen.add(key)
                # display name: first catalog name, title-cased modestly
                found.append({"name": w["label"], "genre": w["genre"], "take": w["take"]})
    for genre, keys in GENRE_KEYWORDS.items():
        if any(k in blob for k in keys) and genre not in {f["genre"] for f in found}:
            found.append({"name": None, "genre": genre, "take": f"the {genre} feel"})
    return found


def unknown_touchstones(text):
    """0.2.7 (playtest brutal B11): titles named after 'like' / 'such as' that the catalog does not know."""
    known = [n for w in TOUCHSTONES for n in w["names"]]
    out = []
    for m in TOUCHSTONE_CUE.finditer(text or ""):
        for part in re.split(r",|\band\b|\bor\b|/|&", m.group(1)):
            p_ = part.strip(" '\"")
            if not p_ or not re.match(r"^(?:the |a )?[A-Z0-9]", p_, re.I) or not any(ch.isupper() for ch in p_):
                continue
            if any(k in _norm(p_) for k in known) or _norm(p_) in GENRE_KEYWORDS:
                continue
            out.append(p_)
    return out


def reconcile(setting_type, tone="", refs=""):
    """If named examples span genres, or conflict with the chosen setting/tone, return a follow-up.

    Return dict: needed (bool), question (str or ""), reason, works.
    """
    works = detect_touchstones(" ".join([tone or "", refs or "", setting_type or ""]))
    genres = []
    for w in works:
        if w["genre"] not in genres:
            genres.append(w["genre"])
    chosen = setting_genre(setting_type)
    mixed = len(genres) >= 2
    mismatch = bool(genres) and chosen not in ("custom",) and any(g != chosen for g in genres)
    # sci-fi vs medieval is the main clash; high-fantasy vs medieval is mild and not a conflict
    mild = {"medieval", "fantasy"}
    if mismatch and not mixed and set(genres) <= mild and chosen in mild:
        mismatch = False
    if mixed and set(genres) <= mild and chosen in mild | {"custom"}:
        mixed = False
    unknown = unknown_touchstones(" ".join([tone or "", refs or ""]))
    needed = mixed or mismatch
    question = ""
    if unknown and not needed:
        return {"needed": True, "question": (f"I don't know {', '.join(unknown)} well enough to copy its feel. In one line: what do you want "
                                             f"from {'it' if len(unknown) == 1 else 'them'} (tone, kind of world, pacing)?"),
                "reason": "unknown touchstone(s): " + ", ".join(unknown), "works": works, "setting_genre": chosen, "unknown": unknown}
    if needed:
        named = [w for w in works if w["name"]]
        world = setting_world_phrase(setting_type)
        if len(named) >= 2:
            a, b = named[0], named[1]
            question = (f"Your examples span different kinds of world. Do you want {a['take']} from {a['name']} "
                        f"and {b['take']} from {b['name']}, in a {world} world?")
        elif named:
            w = named[0]
            question = (f"Your example leans {w['genre']}, but you picked {setting_type or 'classic medieval fantasy'}. "
                        f"Should the world stay {world}, and we take {w['take']} from {w['name']}?")
        else:
            question = (f"Your references pull toward {' and '.join(genres)}, but you picked "
                        f"{setting_type or 'classic medieval fantasy'}. Should the world stay {world}, "
                        f"and which parts of those examples should I keep?")
    reason = ""
    if mixed:
        reason = "examples span " + " and ".join(genres)
    elif mismatch:
        reason = f"examples lean {genres[0]}, setting is {chosen}"
    return {"needed": needed, "question": question, "reason": reason, "works": works, "setting_genre": chosen}


def refs_from_interview(iv):
    a = {k: (v or {}).get("value") or "" for k, v in (iv.get("answers") or {}).items()}
    return a.get("setting_type") or "", a.get("tone") or "", " ".join(str(a.get(k) or "") for k in ("tone", "setting_type", "setting"))


def record_touchstones(root, notes):
    p = paths(root)["builder"] / "interview.json"
    iv = read_json(p)
    if iv is None:
        raise SystemExit("ERROR: no interview.json; record the interview first")
    iv["touchstone_notes"] = {"value": notes, "source": "player"}
    atomic_write_json(p, iv)
    return iv



def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root"); ap.add_argument("--bank")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("path-question")
    q = sub.add_parser("questions"); q.add_argument("--path", required=True); q.add_argument("--with-optional", action="store_true")
    r = sub.add_parser("record"); r.add_argument("--path", required=True); r.add_argument("--answers", required=True)
    r.add_argument("--with-optional", action="store_true"); r.add_argument("--carried-ok", action="store_true")
    pf = sub.add_parser("prefill"); pf.add_argument("--path", default="standard", choices=["standard", "custom"])
    sub.add_parser("style-profile")
    sub.add_parser("start-level")
    ssl = sub.add_parser("set-start-level"); ssl.add_argument("--level", type=int, required=True)
    ssl.add_argument("--answer", default="", help="the player's own words, kept on interview.json")
    rec = sub.add_parser("reconcile")
    rec.add_argument("--setting-type"); rec.add_argument("--tone"); rec.add_argument("--refs", default="")
    tn = sub.add_parser("record-touchstones"); tn.add_argument("--notes", required=True)
    a = ap.parse_args(argv)
    b = bank(a.bank)
    root = campaign_root(a.root)
    if a.cmd == "path-question":
        print(b["path_question"]); return 0
    if a.cmd == "questions":
        qs = selected(b, a.path, a.with_optional)
        for i, bt in enumerate(batches(qs, b["batch_size"]), 1):
            print(f"--- batch {i} ---")
            for q_ in bt:
                print(f"[{q_['id']}] {q_['text']}")
        print(f"({len(qs)} questions; everything else uses its stated default)")
        return 0
    if a.cmd == "record":
        out = record(root, a.path, json.loads(Path(a.answers).read_text(encoding="utf-8")), b, a.with_optional, a.carried_ok)
        print(f"interview recorded: path={out['path']} asked={out['asked_count']} answered={out['answered_count']}"); return 0
    if a.cmd == "prefill":
        pre = read_json(paths(root)["builder"] / "carry" / "prefill.json")
        if not pre:
            print("nothing carried: ask the full interview"); return 0
        qs = {q["id"]: q for q in selected(b, a.path)}
        print(f"Carried from an earlier campaign ({', '.join(pre['carried'])}). Show these to the player; they may change any of them:")
        for k, v in pre["answers"].items():
            if k in qs:
                print(f"- {k}: {v['value']}   [{v.get('from', '')}]")
        left = [k for k in qs if k not in pre["answers"] and qs[k]["default"] is None]
        print(f"Still to ask ({len(qs) - sum(1 for k in pre['answers'] if k in qs)} of {len(qs)}): " + ", ".join(k for k in qs if k not in pre["answers"]))
        return 0
    if a.cmd == "set-start-level":  # for an interview recorded before the start-level question existed (or a changed mind)
        n = parse_start_level(a.level)
        iv = read_json(paths(root)["builder"] / "interview.json")
        if iv is None:
            raise SystemExit("ERROR: no interview.json")
        iv["answers"]["start_level"] = {"value": a.answer or f"level {n} start", "source": "player"}
        atomic_write_json(paths(root)["builder"] / "interview.json", iv)
        s = read_json(Path(root) / "settings.json", {}) or {}
        s["start_level"] = n
        atomic_write_json(Path(root) / "settings.json", s)
        print(f"start level set to {n}"); return 0
    if a.cmd == "start-level":
        iv = read_json(paths(campaign_root(a.root))["builder"] / "interview.json")
        if iv is None or "start_level" not in iv["answers"]:
            raise SystemExit("ERROR: no start_level answer on interview.json (older interview): ask the one question and record it")
        print(parse_start_level(iv["answers"]["start_level"]["value"])); return 0
    if a.cmd == "style-profile":
        _, rb = style_profile(root); print(rb); return 0
    if a.cmd == "reconcile":
        st, tone, refs = a.setting_type, a.tone, a.refs
        if a.setting_type is None and a.tone is None:
            iv = read_json(paths(root)["builder"] / "interview.json")
            if iv is None:
                raise SystemExit("ERROR: no interview.json; pass --setting-type and --tone, or record first")
            st, tone, refs = refs_from_interview(iv)
            if a.refs:
                refs = a.refs
        print(json.dumps(reconcile(st or "", tone or "", refs or ""), indent=2, ensure_ascii=False)); return 0
    if a.cmd == "record-touchstones":
        record_touchstones(root, a.notes)
        print("touchstone notes recorded"); return 0


if __name__ == "__main__":
    sys.exit(main())
