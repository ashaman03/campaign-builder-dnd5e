# Campaign Builder for D&D 5e: installed home (supplies 0.2.12)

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
