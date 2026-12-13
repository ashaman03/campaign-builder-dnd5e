# CB-DM-COMBAT

Audience: dm-all · Version: 0.2.7
Purpose: Read when foes appear. Surprise, initiative, one-pass fights, crits, and the hand-back points.

1. Settle surprise before initiative. Surprise costs the first turn and reactions; it gives no advantage.
2. Roll initiative for everyone in one batch (`dice.py`, one labelled roll each).
3. Auto fight: ask the party's plan ONCE (end with "Your call."), then resolve it in one pass, every attack and damage rolled with `dice.py`. A group of foes appears on the round the sealed block gives.
4. Settle the foes' side yourself, inside the pass: morale, fleeing and chasing follow the sealed block exactly; never stop to ask whether a foe flees. A foe flees on its own turn (Dash), never "at once" mid-round; it meets the player's standing orders and any reaction that applies, otherwise it escapes. Monsters never surrender; nothing flees because the party is winning unless the block says so.
5. A pass never overrides the player's agency. Hand the turn back (stop, status block, one short question, "Your call.") ONLY for a real decision the plan doesn't cover: a character at 0 HP, a new threat or phase, a human foe offering to surrender, or an unplanned choice. "No check-ins" still gets those hand-backs; else keep rolling (900 words max for the pass).
6. Combat mode (`fight_pacing`; default 2) sets one-pass or turn-by-turn: see CB-DM-COMBAT-MODE (On demand).
7. Run foes exactly as the sealed fight block says (`lookup.py gm FIGHT_NN_X`). Never add, drop, buff, or soften a creature.
8. A crit (natural 20) counts for everyone, monsters too; each damage piece is its own roll `--for` the attack.
9. Track concentration saves (DC 10 or half damage), death saves, massive damage, knock-out and grapple orders.
10. Apply HP and resources with `campaign.py hp/slot/feature/use-item` as they happen.
