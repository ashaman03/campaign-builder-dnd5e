#!/usr/bin/env python3
"""Install (or refresh) the builder's single home from this build folder.

  python3 tools/install_home.py [--home ~/campaign-builder] [--dry-run]

Copies scripts/, supplies/, templates/, content/, routines/, builder/, tests/ into the home (replacing those folders
only; CHANGELOG.md, builder_state.json and anything else already there is left alone), verifies the supplies manifest and
that every copied file is byte-identical, and appends one line to the home's CHANGELOG.md when the installed content changed.
Never copies dryrun/, export-fallback/, tools/ or __pycache__. Never writes into the build folder.
"""
import argparse
import hashlib
import shutil
import sys
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
FOLDERS = ["scripts", "supplies", "templates", "content", "routines", "builder", "tests", "archive"]
sys.path.insert(0, str(BASE / "scripts"))


def tree_hash(root):
    h = hashlib.sha256()
    for sub in FOLDERS:
        for f in sorted((root / sub).rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                h.update(f.relative_to(root).as_posix().encode() + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--home", default=str(Path.home() / "campaign-builder"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    home = Path(a.home).expanduser().resolve()
    if home == BASE or BASE in home.parents or home in BASE.parents:
        raise SystemExit("ERROR: home must be outside the build folder (and not contain it)")
    from supplies import verify
    errs = verify(BASE)
    if errs:
        raise SystemExit("ERROR: supplies do not verify, run `supplies.py refresh` first:\n  " + "\n  ".join(errs))
    if a.dry_run:
        print(f"would install {', '.join(FOLDERS)} into {home}"); return 0
    home.mkdir(parents=True, exist_ok=True)
    for sub in FOLDERS:
        dst = home / sub
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(BASE / sub, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    if tree_hash(home) != tree_hash(BASE):
        raise SystemExit("ERROR: installed copy differs from the build")
    from supplies import load_manifest
    ver = load_manifest(home)["supplies_version"]
    marker = home / ".install_hash"
    new = tree_hash(home)
    if not marker.exists() or marker.read_text().strip() != new:
        with (home / "CHANGELOG.md").open("a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d} | installer | installed supplies {ver} ({new[:12]}) | one-bot build, no shared skills | owner approval, 2026-12-05\n")
        marker.write_text(new + "\n")
    readme = home / "README.md"
    readme.write_text(f"""# Campaign Builder for D&D 5e: installed home (supplies {ver})

Unofficial fan tool, not affiliated with Wizards of the Coast.

The single home of the one-bot builder (no shared skills).

- `scripts/`: every script (campaign state, dice, handoff, lifecycle, watchdog, supplies, bootstrap, ...). Python 3 stdlib only.
- `supplies/`: rule packs as labeled files. `supplies/manifest.json` lists each item (id, version, audience, path, purpose, sha256).
  - `supplies/builder/CB-BUILDER-*.md`: the builder's own procedures.
  - `supplies/dm-all/CB-DM-*.md`: copied into every DM's kit (`dm/dmNN/kit/`) when that DM is spawned.
  - `supplies/dm-card-NN/`: kit items for one card's DM only (none shipped in this version).
- `archive/stuck-handoff-watchdog.md`: retired 2026-12-05; the scheduled watchdog routine is not used. `watchdog.py` remains for a manual check.
- `templates/`, `content/`: DM startup template, QA tester brief, interview questions, and the sample test campaign.
- `builder/INSTRUCTIONS.md`, `builder/DESCRIPTION.txt`: the bot's instructions and description.
- `tests/`: `python3 -m unittest discover -s tests`.
- `CHANGELOG.md`: one line per change to supplies, scripts or instructions; never delete lines.
""", encoding="utf-8")
    print(f"installed into {home} (supplies {ver}); {sum(1 for _ in (home / 'supplies').rglob('*.md'))} supply files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
