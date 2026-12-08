# RETIRED 2026-12-05 — do not install or create this routine

The owner removed the stuck-handoff watchdog (2026-12-05 11:30 PM): it is not needed. Missed handoffs are caught when the builder next wakes and runs `lifecycle.py resume`, which scans `handoffs/`. Keep this file only as a record; never create the routine from it.

# Routine: Campaign Builder stuck-handoff watchdog

Name: Campaign Builder: stuck-handoff watchdog
Owner bot: D&D Campaign Builder
Created by: the builder itself, once, during bootstrap (supplies/builder/CB-BUILDER-BOOTSTRAP.md); status in $CB_HOME/builder_state.json
Schedule: every hour (on by default; the player can turn it off any time: the builder then pauses the routine and sets watchdog_enabled false)
Stop condition: one run = one scan; it never loops, retries, or creates anything.

## Prompt
Check for stuck campaign handoffs. Do this and nothing else:

1. For each campaign folder under `~/campaigns/` (at most 20 folders; skip anything that isn't a folder with `builder/lifecycle.json`), run:
   `python3 ~/campaign-builder/scripts/watchdog.py --root <folder>`
2. If every run printed nothing (exit code 0), STOP. Send no message, write no file, and end the run silently.
   Nothing stuck means nothing to say.
3. If a run printed STUCK or STALLED lines (exit code 10), wake the builder with one short message per campaign:
   "Watchdog: <campaign id> <the printed line>". The builder then runs `lifecycle.py receive --card NN` and `lifecycle.py resume`.
   Don't message the player unless the same handoff was flagged on 3 runs in a row; then tell the player one line:
   "Your next chapter is taking longer than usual; I'm on it."
4. If `settings.json` has `"watchdog_enabled": false`, the script prints nothing; that counts as nothing stuck.

Never read `builder/` content, cards, or plans in this routine. Never write into `handoffs/`. Never delete anything.
Usage note: this runs about 24 times a day while a campaign is active. To save usage, the player can turn it off
(`watchdog_enabled: false`) or pause the routine; handoffs still work without it, they're just not chased.
