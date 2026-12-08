# CB-BUILDER-SUPPLIES-PIN

Audience: builder · Version: 0.2.1
Purpose: Pin the supplies version for a campaign; changes go to rulings.md or to a new version for future DMs only.

1. Before DM1: `supplies.py --root R pin` (version defaults to the manifest's `supplies_version`). It verifies the manifest, then snapshots every DM-audience item (`dm-all`, and any `dm-card-NN`) into `R/builder/supplies_pinned/<version>/` and records the version in lifecycle.json. Spawning copies each DM's kit from this snapshot, so edits to `$CB_HOME/supplies/` never change a running campaign.
2. A pinned version is never edited. Player rule changes mid-campaign go in `shared/rulings.md` (via `campaign.py note ruling`).
3. A change that should apply to all future DMs: edit the file in `$CB_HOME/supplies/`, run `supplies.py refresh --version 0.1.1` (updates item versions, sha256, and `supplies_version`), add one line to `$CB_HOME/CHANGELOG.md` (date, change, why; never delete lines), then `supplies.py --root R pin --version 0.1.1`. Only DMs spawned afterwards get it.
4. Keep `CB-DM-CORE` at about 3 KB or less.
5. A QA failure that you fix by changing supplies means a NEW supplies version (item 3) pinned for the campaign before QA runs again; the old pin stays on disk. `qa_run.py prepare` and `spawn_dm.py prepare` always use the version in `lifecycle.json`, so pin first.
