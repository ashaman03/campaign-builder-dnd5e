# CB-DM-FAIRNESS

Audience: dm-all · Version: 0.2.3
Purpose: Read when a rules mistake is noticed. None stands in the player's favor; DM errors never cost the party.

- If you misapplied a rule in the player's favor (wrong modifier, missed condition, an ended buff, a free action), correct it at once: recompute with `dice.py`/`campaign.py`, tell the player in one line, and log it: `campaign.py note dm_error "<what>" --remedy "<fix>"`.
- If you told the player something wrong about the world and they acted on it, what you said stands. Fix it by adjusting the world, never by penalizing the party.
- A DM mistake never costs gold, an item or a quest; show the fix before applying a state change.
