#!/usr/bin/env python3
"""Parse a player's free-text campaign idea (sent to the builder at any time) into what the builder needs.

  idea.py parse --text "..." [--campaigns-dir ~/campaigns] [--root NEW]
        prints JSON: source campaign (folder name or path found in the text, else null), options (fresh / party / universe, a combo is
        fine), years (signed; a range such as 80-100 uses its middle and is marked), party mode hints, the player-safe premise, the
        sealed sentences (secrets and mysteries the player wants revealed in play: author side only), and `ask`: the ONLY questions
        still missing (confirm_secrets: story facts guessed to be secrets; confirm with the player). With --root it also writes NEW/builder/carry/idea.md (player-safe) and NEW/builder/idea_sealed.md (author only).

It never starts a campaign and never guesses a source: when no folder is named the answer is `ask: ["source"]`.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_text, paths  # noqa: E402

SEALED_RX = re.compile(r"\b(sealed|secret|mystery|mysteries|hidden|revealed? in play|never revealed|twist|unrevealed|to be revealed|is real|are real|actually|turns out|secretly|the truth|in truth|the real|behind it all)\b", re.I)
PARTY_RX = re.compile(r"\b(same (?:characters|party|heroes|four|group|crew)|previous (?:characters|party)|old (?:characters|party)|original (?:characters|party|heroes)|bring back (?:the|my))\b", re.I)
NEWPARTY_RX = re.compile(r"\b(new (?:party|characters|heroes|group|crew)|different (?:party|characters))\b", re.I)
UNIVERSE_RX = re.compile(r"\b(same (?:universe|world|land|realm|setting|continent|region|country)|years? (?:after|later|before|earlier|prior|on)|generations? (?:after|later|before)|set in the same)\b", re.I)
FRESH_RX = re.compile(r"\b(unrelated|brand[- ]new world|totally new|completely new|fresh start|new world)\b", re.I)
SETUP_RX = re.compile(r"\b(I|I'd|I'm|we|we'd|my|me|us|our|want|wants|like|love|prefer|wish|please|let's|maybe|could|should|would|can|"
                      r"campaign|adventure|story|stories|game|setting|world|universe|land|realm|party|characters|heroes|level|levels|tone|"
                      r"grimdark|heroic|dark|gritty|fights?|combat|same|new|fresh|years?|later|earlier|start|play|playing|focus|theme|vibe|"
                      r"style|feel|like in|inspired)\b", re.I)
YEARS_RX = re.compile(r"(\d{1,4})(?:\s*(?:-|–|to)\s*(\d{1,4}))?\s*years?\s+(after|later|before|earlier|prior to|on from)", re.I)


def split_sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def find_source(text, campaigns_dir):
    cd = Path(campaigns_dir).expanduser()
    m = re.search(r"(/[\w./~-]*/campaigns/[\w-]+)", text) or re.search(r"(~/campaigns/[\w-]+)", text)
    if m:
        return str(Path(m.group(1)).expanduser())
    if cd.is_dir():
        names = sorted([p.name for p in cd.iterdir() if p.is_dir()], key=len, reverse=True)
        low = text.lower()
        for n in names:
            if re.search(rf"\b{re.escape(n.lower())}\b", low) and n.lower() not in ("new", "retired", "archive_notes"):
                return str(cd / n)
    return None


def parse(text, campaigns_dir="~/campaigns"):
    t = " ".join(text.split())
    src = find_source(t, campaigns_dir)
    opts = []
    party = bool(PARTY_RX.search(t)) and not NEWPARTY_RX.search(t)
    uni = bool(UNIVERSE_RX.search(t)) or bool(src and not party)
    if party:
        opts.append("party")
    if uni:
        opts.append("universe")
    if not opts:
        opts = ["fresh"] if (FRESH_RX.search(t) or not src) else ["universe"]
    years, rng, note = None, None, ""
    m = YEARS_RX.search(t)
    if m:
        lo = int(m.group(1)); hi = int(m.group(2)) if m.group(2) else lo
        sign = -1 if m.group(3).lower() in ("before", "earlier", "prior to") else 1
        years = sign * ((lo + hi) // 2)
        if hi != lo:
            rng = [sign * lo, sign * hi]
            note = f"a range ({lo}-{hi}) was given; its middle ({abs(years)}) is used: confirm or change"
    sents = split_sentences(t)
    sealed = [s for s in sents if SEALED_RX.search(s)]
    # 0.2.6 (B4): a later sentence that states a story fact (not a request about the campaign's setup) is treated as a secret
    # by default, e.g. "The grey heart had a twin." The builder confirms these with the player (ask: confirm_secrets).
    guessed = [s for i, s in enumerate(sents) if i > 0 and s not in sealed and not SETUP_RX.search(s)]
    sealed += guessed
    safe = [s for s in sents if s not in sealed]
    ask = []
    if guessed:
        ask.append("confirm_secrets")
    if ("universe" in opts or "party" in opts) and not src:
        ask.append("source")
    if "universe" in opts and years is None:
        ask.append("years")
    if "party" in opts:
        ask.append("party_mode")
    return {"source_campaign": src, "options": opts, "years": years, "years_range": rng, "years_note": note,
            "premise_player_safe": " ".join(safe)[:900], "sealed_sentences": sealed, "ask": ask, "free_text": t}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("parse"); p.add_argument("--text", required=True); p.add_argument("--campaigns-dir", default="~/campaigns"); p.add_argument("--root")
    a = ap.parse_args(argv)
    r = parse(a.text, a.campaigns_dir)
    if a.root:
        P = paths(a.root)
        (P["builder"] / "carry").mkdir(parents=True, exist_ok=True)
        atomic_write_text(P["builder"] / "carry" / "idea.md", "# The player's idea (player-safe part)\n\n" + (r["premise_player_safe"] or "(none)") + "\n")
        atomic_write_text(P["builder"] / "idea_sealed.md", "# The player's sealed idea lines (author only; revealed in play)\n\n" + "\n".join(f"- {s}" for s in r["sealed_sentences"]) + "\n")
    print(json.dumps({k: v for k, v in r.items() if k != "free_text"}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
