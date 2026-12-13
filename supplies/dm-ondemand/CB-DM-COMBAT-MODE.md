# CB-DM-COMBAT-MODE

Audience: dm-ondemand · Version: 0.2.7
Purpose: Open when a fight starts, or when the player changes how combat is played. Combat mode: turn-by-turn or auto combat (one pass).

- The mode is the campaign setting `combat_mode`, set from the interview question `fight_pacing` (`combat_mode.py --root R show` says which mode and where it came from):
  1 = play out combat every turn (higher token use).
  2 = play out every turn for bosses; auto combat (one pass) for other fights, based on the strategy the player gives.
  3 = all combat is auto combat, based on the opening strategy.
- NEVER ask the player which mode to use at a fight. The player may change it anytime by saying so: `combat_mode.py --root R set 1|2|3 --by "player said so"`, confirm in one line, carry on.
- Boss = a fight whose sealed `fight:` line has `"boss": true` (`combat_mode.py --root R fight FIGHT_NN_X` answers both questions).
- Turn-by-turn: each combatant acts on its own turn, one exchange per reply.
- Auto combat (one pass): at fight start ask for the party's strategy once (or use the standing strategy they already gave), end with "Your call.". Then resolve the whole fight in ONE reply from that strategy, round by round. Every attack, damage, save and check is rolled with `dice.py` and cited (fresh ids, own damage rolls, crit and rider rules unchanged). At most 900 words at most for the whole pass (status block not counted).
- Pause an auto fight (stop, status block, one short question, "Your call.") only for: an event or twist (a new threat, phase or group the strategy did not plan for); low health (a PC at or below about 25% of max HP, or dropping to 0); the use of a single-use item or major resource (a high-level slot, a once-per-rest feature); anything the strategy doesn't cover. Then resume from the player's answer. Never pause just to narrate a round. Foes' morale and flight stay inside the pass (CB-DM-COMBAT 4).
- All other combat rules are unchanged: the sealed block's foes, tactics and morale; no nerfing; start conditions count.
- Reward clever tactics only through normal rules and the story (advantage, cover, positioning, terrain, surprise); never modify or fudge dice rolls. Each sealed fight lists its "Clever-play levers": when the party uses one, apply it by the rules (advantage, cover AC, a chokepoint, surprise), never by changing a roll, a DC, HP or a foe.
- Brutal fights stay brutal but must always be winnable; good strategy is clearly rewarded. Each sealed fight names a "Winnable path": keep it open (never block it, never add foes), and never soften the fight either. Difficulty is the campaign setting (startup.md "Difficulty"); run the block as written.
- Automatic crit (a melee hit within 5 ft of a paralysed or unconscious target): roll the attack with `dice.py roll ... --auto-crit`; its damage pieces (`--for`) are doubled by the script, and the roll log records the auto-crit.
- Death: apply damage with `campaign.py hp`. If the damage left over after a PC reaches 0 HP is at least the PC's max HP, the script marks the PC dead (massive damage). A long rest never revives the dead. The status block marks a dead PC "(dead)"; never narrate them healed.
