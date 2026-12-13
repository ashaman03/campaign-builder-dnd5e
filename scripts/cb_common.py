"""Shared helpers for the Campaign Builder for D&D 5e scripts. Plain Python 3, stdlib only, no network."""
import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

SCHEMA_VERSION = 1


def campaign_root(arg=None):
    """Root of one campaign: --root, else $CAMPAIGN_ROOT, else ~/campaigns/default."""
    r = arg or os.environ.get("CAMPAIGN_ROOT") or str(Path.home() / "campaigns" / "default")
    return Path(r).expanduser().resolve()


def cb_home():
    """The installed home (holds scripts/ and supplies/): $CB_HOME, else the folder above scripts/."""
    return Path(os.environ.get("CB_HOME") or Path(__file__).resolve().parent.parent).expanduser().resolve()


def read_json(path, default=None):
    p = Path(path)
    if not p.exists():
        return default
    with p.open(encoding="utf-8") as f:
        return json.load(f)


def atomic_write_text(path, text):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=p.name + ".", suffix=".part")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def atomic_write_json(path, obj):
    atomic_write_text(path, json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=False) + "\n")


def append_jsonl(path, obj):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())


def read_jsonl(path):
    p = Path(path)
    if not p.exists():
        return []
    out = []
    with p.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def sha256_file(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def settings(root):
    s = read_json(Path(root) / "settings.json", {}) or {}
    s.setdefault("timezone", "UTC")
    s.setdefault("watchdog_enabled", False)
    s.setdefault("watchdog_threshold_minutes", 60)
    s.setdefault("dm_message_cap", 250)
    s.setdefault("dice_companion_url", "")
    return s


def now_iso(root=None, tz=None):
    tzname = tz or (settings(root)["timezone"] if root else "") or "UTC"
    if tzname.upper() == "UTC":
        return datetime.now(timezone.utc).isoformat(timespec="seconds")
    if ZoneInfo:
        return datetime.now(ZoneInfo(tzname)).isoformat(timespec="seconds")
    return datetime.now().astimezone().isoformat(timespec="seconds")


def paths(root):
    r = Path(root)
    return {
        "root": r,
        "builder": r / "builder",
        "cards": r / "builder" / "cards",
        "sealed": r / "builder" / "sealed",
        "canon": r / "builder" / "canon",
        "qa": r / "builder" / "qa",
        "lifecycle": r / "builder" / "lifecycle.json",
        "supplies_pinned": r / "builder" / "supplies_pinned",
        "shared": r / "shared",
        "state": r / "shared" / "state.json",
        "state_log": r / "shared" / "state_log.jsonl",
        "rolllog": r / "shared" / "rolllog.jsonl",
        "notes": r / "shared" / "card_notes.json",
        "npc_shared": r / "shared" / "npc_registry.json",
        "map_times": r / "shared" / "map_times.md",
        "rulings": r / "shared" / "rulings.md",
        "sealed_opened": r / "shared" / "sealed_opened.jsonl",
        "dm": r / "dm",
        "handoffs": r / "handoffs",
        "recaps": r / "recaps",
        "archive": r / "archive",
    }


def ensure_layout(root):
    p = paths(root)
    for k in ("builder", "cards", "sealed", "canon", "qa", "shared", "dm", "handoffs", "recaps", "archive"):
        p[k].mkdir(parents=True, exist_ok=True)
    return p


def die(msg, code=1):
    import sys
    print(f"ERROR: {msg}", file=sys.stderr)
    raise SystemExit(code)
