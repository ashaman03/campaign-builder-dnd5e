#!/usr/bin/env python3
"""Reads the ride-time chart (shared/map_times.md); adds rows. The chart is the ONLY source for route times.

  traveltime.py get "Marlow Crossing" "Thistle Hollow" --mode foot
  traveltime.py add "Thistle Hollow" "Old Shrine" --foot 2h --horse 1h --cart 1.5h
  traveltime.py add "Gullhaven" "Bell Rocks" --foot 0.5h          (0.2.7: a mode left out is written "-": no route that way)
  traveltime.py list
Times are written like 5 h, 2.5 h, 2 d (1 d = 24 h of travel time as stated, not rolled).
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_text, campaign_root, paths  # noqa: E402

HEADER = "Route                                   Foot     Horse    Cart"
T_ = r"(\S+ [hd]|-)"  # 0.2.7 (playtest easy B1): "-" means no route by this mode (a footpath, a cliff stair)
ROW = re.compile(r"^(.+?)\s+<->\s+(.+?)\s{2,}" + T_ + r"\s+" + T_ + r"\s+" + T_ + r"\s*$")
MODES = ("foot", "horse", "cart")


def to_hours(t):
    n, u = t.split()
    return float(n) * (24 if u == "d" else 1)


def parse_time(s):
    if s is None or str(s).strip() in ("-", ""):
        return "-"
    m = re.fullmatch(r"\s*([\d.]+)\s*([hd])\s*", s)
    if not m:
        raise SystemExit(f"ERROR: bad time '{s}' (use like 5h or 2d)")
    return f"{float(m.group(1)):g} {m.group(2)}"


def rows(root):
    p = paths(root)["map_times"]
    out = []
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            m = ROW.match(line)
            if m:
                out.append((m.group(1).strip(), m.group(2).strip(), m.group(3), m.group(4), m.group(5)))
    return out


def get(root, a, b, mode):
    for r in rows(root):
        if {r[0].lower(), r[1].lower()} == {a.lower(), b.lower()}:
            return r[2 + MODES.index(mode)]
    return None


def route_modes(root, a, b):
    """{mode: time} for a listed route (modes with '-' left out), or None when the route is not on the chart."""
    for r in rows(root):
        if {r[0].lower(), r[1].lower()} == {a.lower(), b.lower()}:
            return {m: r[2 + i] for i, m in enumerate(MODES) if r[2 + i] != "-"}
    return None


def write_rows(root, rs):
    lines = ["# Ride-time chart (text only; the only source for route times)", "", "```", HEADER]
    for r in rs:
        lines.append(f"{(r[0] + ' <-> ' + r[1]):<40}{r[2]:<9}{r[3]:<9}{r[4]}")
    lines += ["```", ""]
    atomic_write_text(paths(root)["map_times"], "\n".join(lines))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("get"); g.add_argument("a"); g.add_argument("b"); g.add_argument("--mode", choices=MODES, required=True)
    ad = sub.add_parser("add"); ad.add_argument("a"); ad.add_argument("b")
    for m in MODES:
        ad.add_argument(f"--{m}", default=None, help="time, or leave out / '-' when there is no route this way")
    sub.add_parser("list")
    x = ap.parse_args(argv)
    root = campaign_root(x.root)
    if x.cmd == "get":
        t = get(root, x.a, x.b, x.mode)
        if t is None:
            print(f"NO ROW: add '{x.a} <-> {x.b}' before narrating the trip"); return 1
        if t == "-":
            ok = route_modes(root, x.a, x.b)
            print(f"NO ROUTE by {x.mode} on the chart for {x.a} <-> {x.b}; possible: " + (", ".join(f"{k} {v}" for k, v in ok.items()) or "none")); return 1
        print(f"{t} ({to_hours(t):g} h)"); return 0
    if x.cmd == "list":
        for r in rows(root):
            print(f"{r[0]} <-> {r[1]}: " + ", ".join(f"{m} {r[2 + i] if r[2 + i] != '-' else 'no route'}" for i, m in enumerate(MODES)))
        return 0
    rs = rows(root)
    if any({r[0].lower(), r[1].lower()} == {x.a.lower(), x.b.lower()} for r in rs):
        print("row exists; the chart never changes a listed route"); return 1
    tt = (parse_time(x.foot), parse_time(x.horse), parse_time(x.cart))
    if all(v == "-" for v in tt):
        raise SystemExit("ERROR: give at least one of --foot, --horse, --cart")
    rs.append((x.a, x.b) + tt)
    write_rows(root, rs)
    print("row added"); return 0


if __name__ == "__main__":
    sys.exit(main())
