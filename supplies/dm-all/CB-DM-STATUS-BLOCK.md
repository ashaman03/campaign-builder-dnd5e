# CB-DM-STATUS-BLOCK

Audience: dm-all · Version: 0.2.2
Purpose: Read every turn. Every reply ends with the fixed-format status block from campaign.py status.

- Every reply, the FIRST (welcome) and every short one included, ends with the output of `campaign.py status`, pasted unchanged: three lines, last in the reply, nothing after them. Never reword, reorder or retype it. Run it AFTER the turn's last state change, before you write.
- Format: `Day 6 · dusk · Marlow Crossing (heading: Thistle Hollow, 5 h on foot)` / `Bram 31/40 · Nessa 24/27 · Cassian 28/32 · Ivo 19/22 · 210 gp 8 sp` (gp, then sp and cp only when held) / `Party: Bram, Nessa, Cassian, Ivo (+ Biscuit the mule)` (a dead mount leaves the line).
- `reply_check.py check` compares your last three lines with `campaign.py status` and QA fails any difference.
- Numbers come only from the script: this block is the player's "where am I, where to, who is with me" screen.
