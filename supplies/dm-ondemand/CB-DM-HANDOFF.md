# CB-DM-HANDOFF

Audience: dm-ondemand · Version: 0.2.8
Purpose: Open at card end or the size cap (~250 player messages). Write, validate, send the handoff.

1. Card end: `handoff.py write --card NN`. Size cap mid-card: `handoff.py write --card NN --status mid_card --resume-point "<exact next beat>"`.
2. The script builds the file from state.json and your card notes, validates it, and only then marks it `.done`. If it refuses, fix the state with `campaign.py` and retry (max 2 tries), then message the builder `BLOCKED campaign=<id> reason=<one line>`.
3. Message the builder the exact `HANDOFF_READY ...` line the script printed. Nothing else; no sealed contents beyond heading names.
4. Tell the player one line: "That's the end of this chapter. A fresh DM is being prepared." No "Your call."; then the status block. FINAL card: closing epilogue instead (CB-DM-CAMPAIGN-END).
5. Wait for `ACK campaign=<id> card=NN`. After ACK, stop playing.
During play, keep notes for the handoff as they happen: `campaign.py note decision|deviation|tone|do_not_invent "..."`.
0.2.8: write the handoff LAST, after every coin, item, HP and clock change (a later change breaks its hash and the builder rejects it; then fix state and run `handoff.py write` again). The card's thread seeds are added when the DM is confirmed; add any new thread with `thread-add ID "text" --type main|side`. The handoff carries the fallen and any boss fight in progress. Read its WARN lines (a refused rest the story ignored, notes that call a dead PC alive, an NPC killed but still alive in the registry) and fix the story or the state before you send HANDOFF_READY.
On the road, run `travel-progress HOURS` as time passes (the clock and the place never move by themselves). If the party arrives at another hour than the card assumes, keep the encounter and adjust light, guards and who is awake.
