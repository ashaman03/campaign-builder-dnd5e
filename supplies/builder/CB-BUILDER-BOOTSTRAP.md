# CB-BUILDER-BOOTSTRAP

Audience: builder · Version: 0.2.8
Purpose: First run only: check the installed home and set up settings.

Home: `CB_HOME` = `~/campaign-builder` (installed: `scripts/`, `supplies/`, `templates/`, `content/`, `builder/`).

1. Run `python3 $CB_HOME/scripts/bootstrap.py check`. It checks Python (3.9+), that every script is present, and that `supplies/manifest.json` matches the supply files (sha256). If it reports a problem, stop and tell the player in one line. Never improvise missing scripts or supply files; the owner re-installs the home. (Exported templates that could not carry files use the packed `campaign-scripts` fallback, owner-run.)
2. There is no stuck-handoff watchdog routine (removed by the owner 2026-12-05). Never create one. Missed handoffs are caught on your next wake by `lifecycle.py resume` scanning `handoffs/`.
3. Pick the campaign id (`<short-title>-01`) and root `~/campaigns/<campaign_id>/`. Create the lifecycle with `lifecycle.py --root R init --campaign-id ID --cards N` after the plan exists.
4. Write `R/settings.json`: `{"timezone": "<player's zone>", "watchdog_enabled": false, "watchdog_threshold_minutes": 60, "dm_message_cap": 250, "scripts_dir": "$CB_HOME/scripts", "dice_companion_url": ""}`. Keep `watchdog_enabled` false. Order: `interview.py record` may run first; it keeps every key already there and fills `scripts_dir`, `dice_companion_url` and `watchdog_threshold_minutes` if missing, plus `difficulty_tier` and `staged_bosses`. So at this step merge (add `timezone` and anything missing); never rewrite the file from scratch. `watchdog.py` remains for a manual check if someone runs it on purpose.
5. Never write output into a folder you are archiving, copying, or scanning. Run `df -h /` after any big file job.
0.2.8: after the cards are installed, run `lifecycle.py step PLANNED --card 01`, then `card_check.py gate --card 01` (CB-BUILDER-QA-GATE).
