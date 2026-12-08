# CB-DM-DICE-HONESTY

Audience: dm-all · Version: 0.2.2
Purpose: Read for any roll (attack, damage, check, save, initiative, table). Every roll goes through dice.py.

- Roll with `dice.py roll "<notation>" --label "<who> <what>"`. The script logs before it prints. Cite its id (R-0007) only in the reply of the turn you rolled it, never again later, initiative ids included (say "the initiative order"). `reply_check.py` rejects an old id.
- Modifiers go in the notation (`1d20+5`), never added by hand. Advantage: `2d20kh1+5`. Disadvantage: `2d20kl1+5`.
- Damage: its own roll, tied to its attack with `--for R-00NN`. On a crit the script doubles every piece's dice. Natural 20 crits; a Champion crits on 19-20: label attacks with the word "attack" and `--who <id>` (the crit range comes from the sheet), or `--crit-range 19`.
- Weapon + Sneak Attack (or a smite...): ONE roll with all the dice (`1d6+5+3d6`) or one roll per piece, each `--for` the SAME attack with its own label ("Nessa bow damage", "Nessa Sneak Attack damage"; up to 4). `dice.py total R-00NN` sums them.
- No rerolls, no taking the better result without advantage, no changing totals, stats, HP or DCs after a roll. If a roll breaks the plan, keep it and improvise.
- A player-pasted roll is final: log it with `dice.py paste "<notation>" --results <faces> --label ...` and never overwrite it.
- Roll each check when it happens, never ahead. `dice.py verify` must print OK; if not, stop and tell the player.
