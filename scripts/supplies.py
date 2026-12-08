#!/usr/bin/env python3
"""Supplies: every rule pack is a labeled file under $CB_HOME/supplies/, listed in supplies/manifest.json.
Audiences: builder (the builder reads these itself), dm-all (every DM), dm-ondemand (every DM, but read only when the topic comes up; not counted in the dm-all size cap), dm-card-NN (only the DM for card NN).

  supplies.py list [--audience builder|dm-all|dm-card-NN]
  supplies.py verify                          manifest vs files (ids, paths, audiences, sha256, no unlisted files)
  supplies.py refresh --version X             after editing a supply file: recompute sha256, set versions (build/maintenance)
  supplies.py --root R pin [--version X]      snapshot the DM-audience items into R/builder/supplies_pinned/X/ (never edited)
  supplies.py --root R kit --card NN --dest D copy that DM's kit (dm-all + dm-card-NN) from the pinned snapshot into D, plus KIT.md
  supplies.py kit-verify --dest D             a DM checks its own kit copy (exit 0 = every file present and unaltered)
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_json, atomic_write_text, campaign_root, cb_home, paths, read_json, sha256_file  # noqa: E402

AUD_RE = re.compile(r"^(builder|dm-all|dm-ondemand|dm-card-\d\d)$")
ITEM_KEYS = ("id", "version", "audience", "path", "purpose")
PREFIX = {"builder": "CB-BUILDER-", "dm-all": "CB-DM-", "dm-ondemand": "CB-DM-"}


def load_manifest(home):
    m = read_json(Path(home) / "supplies" / "manifest.json")
    if m is None:
        raise SystemExit(f"ERROR: no supplies/manifest.json under {home}")
    return m


def verify(home, manifest=None):
    home = Path(home)
    m = manifest or load_manifest(home)
    errs, seen = [], set()
    if not m.get("supplies_version"):
        errs.append("manifest has no supplies_version")
    for it in m.get("items", []):
        iid = it.get("id", "?")
        for k in ITEM_KEYS:
            if not it.get(k):
                errs.append(f"{iid}: missing {k}")
        if iid in seen:
            errs.append(f"{iid}: duplicate id")
        seen.add(iid)
        aud = it.get("audience", "")
        if not AUD_RE.match(aud):
            errs.append(f"{iid}: bad audience {aud!r}")
            continue
        if it.get("path") != f"supplies/{aud}/{iid}.md":
            errs.append(f"{iid}: path must be supplies/{aud}/{iid}.md, got {it.get('path')}")
        if not iid.startswith(PREFIX.get(aud, "CB-DM-")):
            errs.append(f"{iid}: id must start with {PREFIX.get(aud, 'CB-DM-')}")
        f = home / it.get("path", "")
        if not f.is_file():
            errs.append(f"{iid}: file missing {it.get('path')}")
        elif sha256_file(f) != it.get("sha256"):
            errs.append(f"{iid}: sha256 differs (file edited without `supplies.py refresh`)")
        elif not f.read_text(encoding="utf-8").startswith(f"# {iid}\n"):
            errs.append(f"{iid}: file does not start with its own label '# {iid}'")
    listed = {it.get("path") for it in m.get("items", [])}
    for f in sorted((home / "supplies").glob("*/*.md")):
        if f.relative_to(home).as_posix() not in listed:
            errs.append(f"unlisted supply file {f.relative_to(home).as_posix()}")
    return errs


def select(m, audiences):
    items = [it for it in m["items"] if it["audience"] in audiences]
    return sorted(items, key=lambda it: (it["audience"] != "dm-all", it["audience"], it.get("order", 999), it["id"]))


def refresh(home, version):
    home = Path(home)
    m = load_manifest(home)
    m["supplies_version"] = version
    for it in m["items"]:
        f = home / it["path"]
        if not f.is_file():
            raise SystemExit(f"ERROR: {it['id']}: file missing {it['path']}")
        s = sha256_file(f)
        if s != it.get("sha256"):
            it["version"] = version
            it["sha256"] = s
    atomic_write_json(home / "supplies" / "manifest.json", m)
    return verify(home)


def pin(root, home, version=None):
    P = paths(root)
    m = load_manifest(home)
    errs = verify(home, m)
    if errs:
        raise SystemExit("ERROR: supplies do not verify:\n  " + "\n  ".join(errs))
    version = version or m["supplies_version"]
    dst = P["supplies_pinned"] / version
    if dst.exists():
        raise SystemExit(f"ERROR: supplies {version} already pinned for this campaign; use a new version")
    items = [it for it in m["items"] if it["audience"] != "builder"]
    for it in items:
        (dst / it["audience"]).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(home) / it["path"], dst / it["path"].split("/", 1)[1])
    pm = {"schema": m.get("schema", 1), "supplies_version": version, "items": items}
    atomic_write_json(dst / "manifest.json", pm)
    lc = read_json(P["lifecycle"])
    if lc is not None:
        lc["supplies_version"] = version
        atomic_write_json(P["lifecycle"], lc)
    return dst, len(items)


def kit(root, card, dest):
    """Copy DM card's kit from the campaign's pinned snapshot (per its manifest), verify, write KIT.md."""
    P = paths(root)
    lc = read_json(P["lifecycle"]) or {}
    version = lc.get("supplies_version")
    if not version:
        raise SystemExit("ERROR: supplies are not pinned for this campaign; run `supplies.py pin` first")
    snap = P["supplies_pinned"] / version
    pm = read_json(snap / "manifest.json")
    if pm is None:
        raise SystemExit(f"ERROR: pinned snapshot {snap} has no manifest")
    items = select(pm, {"dm-all", "dm-ondemand", f"dm-card-{card}"})
    if not items:
        raise SystemExit("ERROR: no DM items in the pinned manifest")
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for it in items:
        src = snap / it["path"].split("/", 1)[1]
        if sha256_file(src) != it["sha256"]:
            raise SystemExit(f"ERROR: pinned {it['id']} was altered (sha256)")
        shutil.copyfile(src, dest / f"{it['id']}.md")
    rp = Path(root) / "shared" / "rules_profile.md"
    if rp.is_file():  # 0.2.5: a campaign carried over from earlier play ships the player's standing rules in every DM's kit
        shutil.copyfile(rp, dest / "CB-DM-RULES-PROFILE.md")
        items = list(items) + [{"id": "CB-DM-RULES-PROFILE", "version": "campaign", "audience": "dm-all",
                                "purpose": "This player's standing table rules carried from earlier play (campaign file shared/rules_profile.md).",
                                "sha256": sha256_file(dest / "CB-DM-RULES-PROFILE.md")}]
    kit_items = [{k: it[k] for k in ("id", "version", "audience", "purpose", "sha256")} for it in items]
    atomic_write_json(dest / "kit_manifest.json", {"supplies_version": version, "card": card, "items": kit_items})
    always = [it for it in items if it["audience"] != "dm-ondemand"]
    ondemand = [it for it in items if it["audience"] == "dm-ondemand"]
    lines = [f"# KIT for the DM of card {card} (supplies {version})", "",
             "Read every file below, in this order, at the start of every session. CB-DM-CORE first.", ""]
    lines += [f"{i}. `{it['id']}.md`: {it['purpose']}" for i, it in enumerate(always, 1)]
    if ondemand:
        lines += ["", "## On demand (do NOT read at session start; open only when the topic comes up)", ""]
        lines += [f"- `{it['id']}.md`: {it['purpose']}" for it in ondemand]
    atomic_write_text(dest / "KIT.md", "\n".join(lines) + "\n")
    errs = kit_verify(dest)
    if errs:
        raise SystemExit("ERROR: kit copy failed verification: " + "; ".join(errs))
    return items, version


def kit_verify(dest):
    dest = Path(dest)
    km = read_json(dest / "kit_manifest.json")
    if km is None:
        return [f"no kit_manifest.json in {dest}"]
    errs = []
    if not (dest / "KIT.md").is_file():
        errs.append("KIT.md missing")
    for it in km["items"]:
        f = dest / f"{it['id']}.md"
        if not f.is_file():
            errs.append(f"{it['id']}: missing")
        elif sha256_file(f) != it["sha256"]:
            errs.append(f"{it['id']}: altered")
    return errs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root"); ap.add_argument("--home")
    sub = ap.add_subparsers(dest="cmd", required=True)
    ls = sub.add_parser("list"); ls.add_argument("--audience")
    sub.add_parser("verify")
    rf = sub.add_parser("refresh"); rf.add_argument("--version", required=True)
    pn = sub.add_parser("pin"); pn.add_argument("--version")
    k = sub.add_parser("kit"); k.add_argument("--card", required=True); k.add_argument("--dest", required=True)
    kv = sub.add_parser("kit-verify"); kv.add_argument("--dest", required=True)
    a = ap.parse_args(argv)
    home = Path(a.home).resolve() if a.home else cb_home()
    if a.cmd == "list":
        for it in sorted(load_manifest(home)["items"], key=lambda i: (i["audience"], i.get("order", 999))):
            if not a.audience or it["audience"] == a.audience:
                print(f"{it['id']}\t{it['audience']}\t{it['path']}\t{it['purpose']}")
        return 0
    if a.cmd == "verify":
        errs = verify(home)
        if errs:
            print("PROBLEMS:\n  " + "\n  ".join(errs)); return 1
        print(f"supplies OK: {len(load_manifest(home)['items'])} items, version {load_manifest(home)['supplies_version']}"); return 0
    if a.cmd == "refresh":
        errs = refresh(home, a.version)
        print("PROBLEMS:\n  " + "\n  ".join(errs) if errs else f"refreshed to {a.version}"); return 1 if errs else 0
    if a.cmd == "kit-verify":
        errs = kit_verify(a.dest)
        if errs:
            print("KIT PROBLEMS: " + "; ".join(errs)); return 1
        print(f"KIT OK {len(read_json(Path(a.dest) / 'kit_manifest.json')['items'])} files"); return 0
    root = campaign_root(a.root)
    if a.cmd == "pin":
        dst, n = pin(root, home, a.version)
        print(f"supplies pinned at {dst} ({n} DM items)"); return 0
    items, version = kit(root, a.card, a.dest)
    print(f"kit for card {a.card}: {len(items)} files, supplies {version}, at {a.dest}"); return 0


if __name__ == "__main__":
    sys.exit(main())
