---
name: campaign-scripts
description: Packed source of the Campaign Builder scripts, part 1 of 20. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 1 of 20)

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

<!-- FILE: scripts/unpack_skill.py sha256=82cef4ccd8b678d5eec62e71195554a145a0976fdf6162cacb1524b4d070d108 -->
~~~~~~python
#!/usr/bin/env python3
"""Q2 fallback unpacker: rebuild the campaign scripts from the campaign-scripts skill text.
Each file in the skill is a block:  <!-- FILE: path sha256=HEX -->  followed by a six-tilde fenced body.

  python3 unpack_skill.py SKILL.md [SKILL_PART2.md ...] --dest ~/campaign-builder
Refuses to write if any sha256 does not match. Never overwrites a file whose content differs unless --force.
"""
import argparse
import hashlib
import re
import sys
from pathlib import Path

FENCE = "~" * 6  # built, not written literally, so this file can be packed inside the fence
BLOCK = re.compile(r"<!-- FILE: (\S+) sha256=([0-9a-f]{64})(?: part=(\d+)/(\d+))? -->\n" + FENCE + r"[a-z]*\n(.*?)\n" + FENCE + r"\n", re.S)


def unpack(texts, dest, force=False):
    dest = Path(dest).expanduser()
    found = []
    for t in texts:
        found += BLOCK.findall(t)
    if not found:
        raise SystemExit("ERROR: no FILE blocks found")
    # a file too big for one part is stored as chunks (part=i/n); join them in order, then check the whole file's sha256
    chunks = {}
    for rel, sha, i, n, body in found:
        chunks.setdefault((rel, sha), []).append((int(i or 1), int(n or 1), body + "\n"))
    files = []
    for (rel, sha), cs in chunks.items():
        cs.sort()
        if [c[0] for c in cs] != list(range(1, cs[0][1] + 1)) or any(c[1] != cs[0][1] for c in cs):
            raise SystemExit(f"ERROR: {rel} is split into {cs[0][1]} chunks but the parts given do not hold exactly those")
        files.append((rel, sha, "".join(c[2] for c in cs)[:-1]))
    for rel, sha, body in files:
        data = body + "\n"
        if hashlib.sha256(data.encode("utf-8")).hexdigest() != sha:
            raise SystemExit(f"ERROR: checksum mismatch for {rel}; the skill text was altered")
        if ".." in Path(rel).parts or Path(rel).is_absolute():
            raise SystemExit(f"ERROR: unsafe path {rel}")
    written = []
    for rel, sha, body in files:
        p = dest / rel
        data = body + "\n"
        if p.exists() and p.read_text(encoding="utf-8") != data and not force:
            raise SystemExit(f"ERROR: {p} exists with different content (use --force after checking)")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(data, encoding="utf-8")
        if rel.endswith(".py"):
            p.chmod(0o755)
        written.append(str(p))
    return written


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("skill_files", nargs="+"); ap.add_argument("--dest", required=True); ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    w = unpack([Path(f).read_text(encoding="utf-8") for f in a.skill_files], a.dest, a.force)
    print(f"unpacked {len(w)} files into {a.dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

<!-- FILE: scripts/bootstrap.py sha256=4446b579618930986938cb1dde4f85a4f7b0f849ae18547fbbadd156d5015c4f -->
~~~~~~python
#!/usr/bin/env python3
"""Builder first-run helper.

  bootstrap.py check     python, scripts present, supplies verify
Exit 0 = ok, 1 = a problem (printed). Never creates anything outside the home.
There is no watchdog routine (removed 2026-12-05); this script does not print or install one.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import cb_home  # noqa: E402
from supplies import verify  # noqa: E402

REQUIRED = ["cb_common.py", "dice.py", "campaign.py", "handoff.py", "lifecycle.py", "watchdog.py", "interview.py", "peek.py",
            "plan_cards.py", "qa_run.py", "spawn_dm.py", "lookup.py", "traveltime.py", "name_check.py", "pronouns.py", "supplies.py",
            "combat_mode.py", "hook_check.py", "qa_harness.py", "reply_check.py", "lore_export.py", "lore_import.py", "foreign_import.py",
            "rules_profile.py", "idea.py", "new_campaign.py", "card_check.py", "usage_guard.py", "levelup.py"]


def check(home):
    problems = []
    if sys.version_info < (3, 9):
        problems.append(f"Python {sys.version_info.major}.{sys.version_info.minor} is too old (need 3.9+)")
    for s in REQUIRED:
        if not (home / "scripts" / s).is_file():
            problems.append(f"missing script {s}")
    problems += verify(home) if (home / "supplies" / "manifest.json").is_file() else ["missing supplies/manifest.json"]
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--home")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    a = ap.parse_args(argv)
    home = Path(a.home).resolve() if a.home else cb_home()
    if a.cmd == "check":
        problems = check(home)
        print(json.dumps({"ok": not problems, "home": str(home), "problems": problems}, indent=2))
        return 1 if problems else 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

