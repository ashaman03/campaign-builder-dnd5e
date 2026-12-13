# CB-BUILDER-CAMPAIGN-END

Audience: builder · Version: 0.2.9
Purpose: Builder phase 10. After the FINAL card's handoff is validated: the closing epilogue, the world bible, and the player's choice to keep going or start a new campaign (with the new-campaign options).

1. When the final card's handoff is validated, step `FINALE --card NN`. The final DM writes the closing epilogue (about 200-400 words) and asks the player: (1) keep going, or (2) start a new campaign (DM file CB-DM-CAMPAIGN-END). If the DM did not ask it, ask the player yourself, with exactly those two options.
2. Whichever they pick, `lifecycle.py campaign-end` exports a WORLD BIBLE of the finished campaign into NEW files under `<campaign>/export/` (`world_bible.json` both layers, builder side only; `world_bible.md` revealed canon only). It edits nothing that already exists. If you must run it by hand: `lore_export.py --root R export` (backfill for an older campaign works the same way; then add factions and legacy with `lore_export.py note`).
3. (1) Keep going: `lifecycle.py --root R campaign-end --choice extend --add N --reason "<player's words>"`. This raises `cards_total` by N (default 3) and journals EXTENDED. Write the new cards N+1.. with CB-BUILDER-PLAN-AND-CARDS, built on THIS campaign's current party, state and world (read the final handoff and `campaign.py session --brief`; do not reset anything). Then step `REVISING --card <N+1>` and run the normal loop.
4. (2) New campaign: follow CB-BUILDER-NEW-CAMPAIGN (offer the options: new world / same party / same world at another time / a mix / free text). The old campaign's folder stays read-only.
5. Both choices are appended to the old campaign's `builder/campaign_end.json`. Refused unless the campaign is at VALIDATED or FINALE on its last card.

0.2.7: once `campaign_end.json` exists, `lifecycle.py resume` no longer offers the ending again. Choosing a new campaign parks the old DM (`park_active`) and exports the world bible first; extending keeps the DM.
- 0.2.9: if the player just wants to stop (no more cards, no new campaign), that is fine: `lifecycle.py campaign-end --choice stop --reason "<player's words>"` ends it at the finale; nothing new is made and every file stays.
