#!/usr/bin/env python3
"""Build-time only (template-export fallback, Q2; not part of the installed home): packs the installed home's
scripts, supplies, interview bank, templates, and routine prompt into campaign-scripts skill text. If one part would
exceed --max-chars, it splits into campaign-scripts-2, -3, ... Writes into export-fallback/skills/.

  python3 pack_skills.py [--max-chars 45000]
"""
import argparse
import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
FENCE = "~~~~~~"
PACKED = sorted((BASE / "scripts").glob("*.py")) + [HERE / "unpack_skill.py"] + \
    [BASE / "content" / "interview_questions.json", BASE / "templates" / "dm_startup.md", BASE / "templates" / "qa_tester_brief.md",
     BASE / "supplies" / "manifest.json"] + \
    sorted((BASE / "supplies").glob("*/*.md"))

HEADER = """---
name: {name}
description: {desc}
---
# Campaign scripts, packed (Q2 fallback{part})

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

"""


def blocks(path, max_chars):
    """One FILE block per file; a file too big for one part is split at line ends into numbered chunks
    (header `part=i/n`, sha256 is always the whole file's) that the unpacker joins and checks as one file."""
    text = path.read_text(encoding="utf-8")
    if FENCE in text:
        raise SystemExit(f"{path} contains the fence string")
    data = text if text.endswith("\n") else text + "\n"
    rel = "scripts/unpack_skill.py" if path.name == "unpack_skill.py" else path.relative_to(BASE).as_posix()
    lang = "python" if path.suffix == ".py" else "json" if path.suffix == ".json" else "markdown"
    sha = hashlib.sha256(data.encode("utf-8")).hexdigest()

    def one(body, part=""):
        return f"<!-- FILE: {rel} sha256={sha}{part} -->\n{FENCE}{lang}\n{body[:-1]}\n{FENCE}\n\n"
    if len(one(data)) <= max_chars:
        return [one(data)]
    limit = max_chars - 500  # room for the header and fences
    chunks, cur = [], ""
    for line in data.splitlines(keepends=True):
        if len(line) > limit:
            raise SystemExit(f"{rel}: one line is longer than {limit} characters; cannot split it")
        if cur and len(cur) + len(line) > limit:
            chunks.append(cur); cur = ""
        cur += line
    chunks.append(cur)
    return [one(c, f" part={i}/{len(chunks)}") for i, c in enumerate(chunks, 1)]


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--max-chars", type=int, default=45000)
    a = ap.parse_args(argv)
    all_blocks = [b for p in PACKED for b in blocks(p, a.max_chars)]
    # unpacker first
    all_blocks.sort(key=lambda b: 0 if "scripts/unpack_skill.py" in b.split("\n", 1)[0] else 1)
    parts, cur = [], ""
    for b in all_blocks:
        if cur and len(cur) + len(b) > a.max_chars:
            parts.append(cur); cur = ""
        cur += b
    parts.append(cur)
    import shutil
    for old in HERE.glob("skills/campaign-scripts*"):  # our own previous output; avoids stale extra parts
        shutil.rmtree(old)
    out = []
    for i, body in enumerate(parts, 1):
        name = "campaign-scripts" if i == 1 else f"campaign-scripts-{i}"
        desc = (f"Packed source of the Campaign Builder scripts, part {i} of {len(parts)}. Use only on first run when the "
                "template import did not carry script files; the builder writes them to the box from here.")
        d = HERE / "skills" / name
        d.mkdir(parents=True, exist_ok=True)
        part = f", part {i} of {len(parts)}" if len(parts) > 1 else ""
        text = HEADER.format(name=name, desc=desc, part=part) + body
        (d / "SKILL.md").write_text(text, encoding="utf-8")
        out.append((d / "SKILL.md", len(text)))
    for p, n in out:
        print(f"{p} {n} chars")
    return 0


if __name__ == "__main__":
    sys.exit(main())
