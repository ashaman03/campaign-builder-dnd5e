# CB-DM-LEVEL-UP

Audience: dm-ondemand · Version: 0.2.8
Purpose: Open when the party gains a level (the card says so, or a milestone the builder set). One script call per PC; never hand-edit a sheet.

- Command: `campaign.py levelup CHAR --to-level N --hp average` (or `--hp rolled --hp-roll R-NNNN` after a `dice.py roll 1dX` for that PC's Hit Die). It recomputes level, proficiency, mods, saves, skills, attacks, AC, spell slots, save DC, features (Improved Critical crit on 19, Sneak Attack dice, Action Surge, Channel Divinity) and Hit Dice, and prints every change.
- Level 4 needs `--asi STR+2` (or `--asi DEX+1,CON+1`) or `--feat "<name>"`: ask the player which. A new cantrip needs `--cantrip "<name>"`. A wizard copies exactly 2 spells: `--add-spells "A,B"`. Prepared casters re-pick with `--prepare "A,B,..."`.
- The script refuses a missing choice and says what it needs; ask the player in one short line, then rerun. Paste the change lines the script printed into your reply (short), then the status block.
- Subclass names appear only from their level (Cleric 1, Wizard 2, Fighter and Rogue 3).
- Hit Dice: spend on a short rest with `dice.py roll 1d10+CON` then `campaign.py hd CHAR --roll R-NNNN`. A long rest restores half the party's Hit Dice (rounded down, min 1), at most one long rest per 24 hours.
0.2.8: a cleric or wizard levelling up keeps the old prepared list unless `--prepare` is given; the script prints "ASK the player: re-pick prepared spells?" so ask. `--cantrip A,B` takes a list. Errors name the spell at fault (a Life domain spell in --prepare, a spell already in the book).
