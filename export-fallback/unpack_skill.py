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
