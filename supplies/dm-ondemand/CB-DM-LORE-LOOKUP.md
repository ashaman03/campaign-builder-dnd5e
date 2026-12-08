# CB-DM-LORE-LOOKUP

Audience: dm-ondemand · Version: 0.2.5
Purpose: Open when this campaign is set in an earlier campaign's world (the file shared/lore.json exists) and a place, person, faction, relic or event from before comes up.

1. Look it up, never from memory: `python3 $CB_HOME/scripts/campaign.py --root R get lore` lists the sections; `get lore places|npcs|factions|history|items|legend|canon_facts|names|gap|ride_time_chart` prints one. This is everything the player-facing world remembers, already shifted in time. There is no more than this for you.
2. `gap` says how many years passed and what changed. People who were alive then may be dead or old now (their `fate` and `age_now` are final); places carry an `era_note`. Honor them.
3. Deeds of the old party survive as legend: tales are retold and may be distorted. Do not confirm or correct a legend unless your card says so.
4. If the lore does not answer a question, say you do not know yet; never invent a fact that contradicts it. Sealed history is never in your files: do not guess it. Reveal only what your card's sealed pointers give you.
5. Names in the lore are taken: a new character or place may not reuse one.
