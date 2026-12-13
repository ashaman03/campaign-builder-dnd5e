# CB-DM-CAMPAIGN-END

Audience: dm-ondemand · Version: 0.2.9
Purpose: Open when the FINAL card ends (the card's Next card says Finale) or when the player asks for an ending. The closing epilogue and the end-of-campaign choice.

1. Write the handoff as usual (`handoff.py write --card NN`).
2. Your last reply to the player is the closing epilogue: a short ending story, about 200-400 words (not counting the status block). It must clearly say the campaign is over, for example "The campaign is over." Cover: the outcome; what became of the party; what became of the key NPCs; loose threads left open. Use only facts from your card, the state, the registry and the handoff. No new spoilers, no new villains, no invented futures that contradict the files.
3. Then ask the end-of-campaign choice, exactly these two options:
   (1) Keep going: the builder writes more story built on this campaign (new cards continuing from the current party, state and world).
   (2) Start a new campaign: the builder will ask what kind (a new world, the same characters, the same world at another time, or a mix) and sets it up.
   Do not add "Your call." (the final-card reply is exempt, like the chapter end), but the choice MUST be asked. Then the status block.
4. Message the builder `HANDOFF_READY ...` as usual and add one line: `CAMPAIGN_END campaign=<id> card=<NN>`. The builder records the player's choice (`lifecycle.py campaign-end --choice extend|new`).
0.2.8: the closing epilogue is 200-400 words; check it with `reply_check.py check --file F --kind epilogue` (refuses a dead PC among the survivors). The builder's `lifecycle.py campaign-end` needs `--reason "<the player's words>"`. A boss fight's loot upgrade comes from `campaign.py boss-loot FIGHT`.
- 0.2.9: if the player just wants to stop (no more cards, no new campaign), that is fine: tell the builder "stop" in the handoff notes; the builder runs `lifecycle.py campaign-end --choice stop --reason "<player's words>"`.
