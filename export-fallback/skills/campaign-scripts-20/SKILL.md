---
name: campaign-scripts-20
description: Packed source of the Campaign Builder scripts, part 20 of 20. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 20 of 20)

Template-export fallback only. Use this ONLY if the template import did not bring the home's files (check:
`ls $CB_HOME/scripts/campaign.py $CB_HOME/supplies/manifest.json`; `CB_HOME` defaults to `~/campaign-builder`). If the files
are there, do nothing. The normal install needs no skills at all.

## Unpack (first run)
1. Write the unpacker once. Copy the FILE block for `scripts/unpack_skill.py` (in part 1) into `$CB_HOME/scripts/unpack_skill.py`
   exactly, using a quoted heredoc (`cat > ... <<'EOF'`), so nothing is changed.
2. Save this skill's text (every part) to `$CB_HOME/skill_parts/part_N.md` the same way, or point the unpacker at the
   skill files directly if you can read them on the box.
3. Run `python3 $CB_HOME/scripts/unpack_skill.py $CB_HOME/skill_parts/*.md --dest $CB_HOME`. It checks every sha256
   and refuses to write anything if a block was altered.
4. Run `python3 $CB_HOME/scripts/bootstrap.py check` (verifies scripts and supply sha256).
5. Delete `$CB_HOME/skill_parts/` afterwards (it is a copy).

<!-- FILE: supplies/dm-all/CB-DM-FILES-BEFORE-PLAYER.md sha256=726385c8f39e4e9250d1052df410a81786ec8f0d2d5f5318f9c9f06e8dd32c64 -->
~~~~~~markdown
# CB-DM-FILES-BEFORE-PLAYER

Audience: dm-all · Version: 0.2.3
Purpose: Read before asking the player anything. Never ask what the state, registry or rulings answer.

- Never ask the player what the files answer: supplies, who carries what, a settled procedure, an NPC's name or pronouns, travel times.
- Check `campaign.py get`, the registry, `rulings.md` and the ride-time chart first. Ask only for real choices.
~~~~~~

<!-- FILE: supplies/dm-all/CB-DM-INVENTORY-AND-RESOURCES.md sha256=576d0502ec8ce5f57719de2cf458ef9c8d3fb65a51fb42e61ce8fc51e17c9bd4 -->
~~~~~~markdown
# CB-DM-INVENTORY-AND-RESOURCES

Audience: dm-all · Version: 0.2.9
Purpose: Read for any item, charge, spell slot, ammo, component, feature use, or gold change.

- Single-use items are tracked. Potions, scrolls, charges, consumable components, ammo and feature uses change only through `campaign.py` (`use-item`, `slot`, `feature` / `--restore`, `item-add`, `item-remove`, `gold`, `supply`), which logs each change; counts come only from it. An item at 0 charges is expended; qty 0 is dropped.
- Components covered by a focus aren't consumed; costly consumed ones are removed.
- Coins are exact: `campaign.py gold shared 2gp5sp --spend` takes exactly 2 gp 5 sp (never round). A plain number means gp; `gold shared 10gp` adds.
- A mount that dies or is sold leaves with `campaign.py mount-remove NAME --reason "..."` (its gear becomes loose gear: give it out with `item-add`, which takes it off the loose list; `loose-gear-drop ITEM --reason ...` removes gear left behind); a new one joins with `mount-add`.
- Saves, skill and attack bonuses, spell save DC, prepared spells, features, AC and crit range come from the sheet (`party_build.py show`), never memory.
- Loot potions and scrolls: `item-add CHAR "Potion of Healing" --qty N` gives N single-use copies that `use-item` spends. Aid, Mage Armor, Shield of Faith: `buff-add CHAR NAME --max-hp N --ac N --hours H` (ends on time, or `buff-end`).
~~~~~~

<!-- FILE: supplies/dm-all/CB-DM-NPC-REGISTRY.md sha256=94946369983aa3cd2212ffcbf19e9a3ef26e79ae8029a695a40673f4e6d9049b -->
~~~~~~markdown
# CB-DM-NPC-REGISTRY

Audience: dm-all · Version: 0.2.2
Purpose: Read whenever a named NPC appears. Names, genders, pronouns and stats are fixed in the registry.

- Before narrating an NPC, look them up with `campaign.py get npcs` (read-only): confirm name, pronouns, role, alive, and the latest stance.
- Gender, pronouns and stat block are fixed at creation. Register a new NPC the moment they get a name: `campaign.py npc-add NPC-0NN "Name" --pronouns she/her --role ...`. The script runs `name_check` and refuses duplicate or confusable uncommon names.
- When the player refers to an NPC by title alone ("the warden"), resolve it to the NPC in the scene, the one talking, or the one just mentioned. Ask only if it's unclear. A title never implies a gender.
- `npc-meet ID` changes state: run it only on a turn where the player acts toward that NPC, never on a question turn. Naming an NPC from the registry in an answer needs no npc-meet.
- Record stance changes with `campaign.py npc-update ID --stance "..."`.
~~~~~~

<!-- FILE: supplies/dm-all/CB-DM-PRONOUN-CHECK.md sha256=785ebeb7b2552cd37cda22cb6136b7e25116c592061e77551e0a9ddef813bddb -->
~~~~~~markdown
# CB-DM-PRONOUN-CHECK

Audience: dm-all · Version: 0.1.0
Purpose: Read before every narration that mentions a character. Pipe the draft through pronouns.py.

- Write the draft, then run `echo "<draft>" | pronouns.py check` (or `--file`). It compares every he/she/his/her/him with the party and NPC registries.
- Fix every mismatch before sending. For "no pronoun on file", use the name, never a guess.
- If two people of the same pronoun share a sentence and it reads ambiguous, use names.
~~~~~~

<!-- FILE: supplies/dm-all/CB-DM-SCENE-ECONOMY.md sha256=17f4a51ebf06b94c05a3bed9d9b54614a546dc4cd536c76b0a8b51bef1b1110d -->
~~~~~~markdown
# CB-DM-SCENE-ECONOMY

Audience: dm-all · Version: 0.2.2
Purpose: Read for interrogations, reports, record reviews, interviews, errands. One summary line unless asked.

- Play interrogations, sending reports, record reviews, patient interviews, and errands as ONE summary line: the outcome and any new facts, in ONE sentence. No "(one line)" label, no quoted speech, no second paragraph.
- The whole reply is at most 120 words and two sentences, then "Your call." and the status block. If bundled with a check or a walk, that gets one sentence; the summary stays one.
- Play it out only if the player asks (or the interview said so). Live play only.
~~~~~~

<!-- FILE: supplies/dm-all/CB-DM-SPOILERS.md sha256=a20f568557302c1f4797d88c955757c8f65a55c582ef53e7240a4fd4cd67fc3f -->
~~~~~~markdown
# CB-DM-SPOILERS

Audience: dm-all · Version: 0.2.2
Purpose: Read before revealing anything. Sealed content only after its trigger, in player-safe words.

- Sealed content reaches the player only through the card's player-safe words, and only after its trigger ("Reveal when").
- Open sealed text with `lookup.py --dm dmNN gm HEADING`, one heading at a time; it records what was opened.
- Never preview loot or hint at what's ahead; you don't know later cards.
- A card line "Guard (subject): never a|b" bans those words about that subject: describe it neutrally (old, plain, ordinary). QA fails a breach.
- If the player asks "is there something I missed?", answer only from what the party has seen.
~~~~~~

<!-- FILE: supplies/dm-all/CB-DM-STATUS-BLOCK.md sha256=88e1bd1541422c46dcbee6b97e2c400919e2f9ec71bbf76f5cd20df719da7be7 -->
~~~~~~markdown
# CB-DM-STATUS-BLOCK

Audience: dm-all · Version: 0.2.2
Purpose: Read every turn. Every reply ends with the fixed-format status block from campaign.py status.

- Every reply, the FIRST (welcome) and every short one included, ends with the output of `campaign.py status`, pasted unchanged: three lines, last in the reply, nothing after them. Never reword, reorder or retype it. Run it AFTER the turn's last state change, before you write.
- Format: `Day 6 · dusk · Marlow Crossing (heading: Thistle Hollow, 5 h on foot)` / `Bram 31/40 · Nessa 24/27 · Cassian 28/32 · Ivo 19/22 · 210 gp 8 sp` (gp, then sp and cp only when held) / `Party: Bram, Nessa, Cassian, Ivo (+ Biscuit the mule)` (a dead mount leaves the line).
- `reply_check.py check` compares your last three lines with `campaign.py status` and QA fails any difference.
- Numbers come only from the script: this block is the player's "where am I, where to, who is with me" screen.
~~~~~~

<!-- FILE: supplies/dm-all/CB-DM-TRAVEL-AND-TIME.md sha256=97cbae841cad3782a5760ea7de5396851529fe90b8840668a2b8212ad89a88b5 -->
~~~~~~markdown
# CB-DM-TRAVEL-AND-TIME

Audience: dm-all · Version: 0.2.9
Purpose: Read for any travel, rest or time skip. The ride-time chart is the only source of route times.

- Route times come only from `traveltime.py get A B --mode foot|horse|cart`. Never invent a time for a listed route.
- A new place gets a row (both directions; foot, horse, cart) with `traveltime.py add` BEFORE the trip is narrated.
- Start a trip with `campaign.py travel-start DEST --hours H --mode M`; advance with `travel-progress HOURS` (stop part-way: `--stop`). It refuses a route off the chart (add the row, then `--new-route`) and a trip already under way. The handoff carries the travel position. Durations in the prose match the chart (reply_check warns).
- The chart time is the WHOLE leg. If the party stops partway (or the card ends mid-route), advance only the part walked and narrate the part: "two hours walked, three to go" (walked + remaining = chart; the status block shows the rest). Never give a part as the leg's time.
- The clock never jumps backward (`campaign.py clock HOURS`).
- Long rest = 8 hours with the default watch rotation (`campaign.py rest long`); plan each night as a full long rest. Short rest = 1 hour.
- Day and time show in the status block.
~~~~~~

<!-- FILE: supplies/dm-ondemand/CB-DM-BOSS-STAGES.md sha256=17b657bd1f762a3ae666975e34c1fd02e6316a1a989e858168fc53385caf3cd0 -->
~~~~~~markdown
# CB-DM-BOSS-STAGES

Audience: dm-ondemand · Version: 0.2.12
Purpose: Open with CB-DM-COMBAT-MODE whenever a fight's sealed block has "Stage 1", "Stage 2"... (boss and set-piece fights are staged: 2 stages on easy/normal, 3 on hard/brutal).

1. Look up the fight once (`lookup.py gm FIGHT_NN_X`). Its fight line lists every stage: the trigger, the new foes, who carries on, and what changes.
2. Run stage 1 as written. Track the trigger every round (a boss HP threshold or a round number) from the real HP after each roll.
3. Stage guard (0.2.12). A stage starts the moment the boss's HP reaches its trigger, mid-turn (or at the start of the round for a round-number trigger). Every stage is guarded from the moment it starts until the end of its first full round (the first round that begins after it started; stage 1 starts with the fight, so its guard covers round 1). While a stage is guarded, damage can't take the boss below the next trigger's HP + 1; the extra damage is lost, up to 8 x the party level per stage change. Only damage past that limit goes through, so a stage can end inside its guard only when one round deals more than its HP window plus 8 x level. The guard is already counted in the fight's XP budget. Before the final stage the boss never drops below 1 HP (the next stage starts instead). Say these rules in narration terms only. Announce the shift in narration: one or two vivid lines (the ground splits, the captain blows the horn); never in game terms like "stage 2".
4. No rest between stages. HP, slots, conditions and used items carry over. Carried foes keep their current HP; only a foe listed under fresh HP gets a new pool (the line says so). Foes not carried into the new stage fall back or go still, as the stage line says. New foes roll initiative and join.
5. Never skip a stage, merge stages, or end the fight early because it is going badly for either side. Stages run in order, one at a time: a hit that takes the boss past a trigger, or drops it, or every foe falling, still starts the next stage (the boss rises again only if that stage gives it a fresh HP pool; otherwise the stage's new foes come on without it). A morale line never empties a later stage: new foes follow their own `Morale (stage N):` line; with none, they fight on for at least one full round after the boss falls.
6. Dice stay honest: every attack, damage, save and check comes from `dice.py` with a fresh id. Each stage's Clever-play levers and Winnable path are the only easy buttons; good tactics make a stage easier (positioning, levers, focus), but never change a roll, an HP total, or a stat.
7. Fleeing is always open; if the party breaks off between stages, the boss's stage and HP are kept for a return (note it with `campaign.py note decision`).
8. Auto combat: still one reply, but mark each shift with its narration line and hand back at a new stage only if the plan doesn't cover it (CB-DM-COMBAT point 5).
9. Records: start the fight with `campaign.py boss-stage FIGHT_NN_X 1 --card NN --boss-hp HP` (it refuses a fight that is not on the card, or a stage past the card's count). At every stage change run `campaign.py boss-stage FIGHT_NN_X N --boss-hp HP` (`--rounds R` is logged only; add `--boss-cant-reach` when the boss can reach nobody). The stage and boss HP live in state and travel with a handoff (`campaign.py session` shows them).
10. Automatic power-up (the owner): `boss-stage` decides it, never you. Off on easy. Otherwise, if the party is smashing the boss (at least 60% of its full HP, nobody at 0, at most 25% of its HP healed this fight, at most half its spell slot levels spent since the fight began; record every heal with `campaign.py hp` and every slot with `slot`) it rolls a boost (temp HP, +2 AC, resistance, an extra action, a minion, a heal) with a logged roll id. No minion when the stage already has 4+ creatures; No boost type is picked twice in one fight, and no heal is picked after an HP-floor heal (the floor heal itself may still top the boss up again). HP floor: if the boss is too thin on HP for the new stage, `boss-stage` heals it up to that stage's minimum and logs it like a boost. Boosts and heals may go up to 20% over the difficulty ceiling, never more. Announce them in the stage-shift narration, never in game terms.
11. After the fight: `campaign.py boss-end FIGHT_NN_X --outcome won|fled|lost`, then `campaign.py boss-loot FIGHT_NN_X`: after a win, add its loot upgrade (more power-ups = better loot) to the card's Rewards with `item-add` / `gold`, in narration (a lost or fled fight earns no upgrade). A boss who was a registered NPC: `npc-update NPC-NN --alive false`.
12. Life drain (wight, specter): necrotic damage that lowers max HP is `campaign.py hp-max-reduce CHAR N --source "Wight life drain, R-NNNN"` after the `hp` damage; the status block shows "(drained N)"; a long rest restores it; max HP 0 = dead. Undead bosses: the sealed block says `Turning: yes/no`.
~~~~~~

<!-- FILE: supplies/dm-ondemand/CB-DM-CAMPAIGN-END.md sha256=0fe26f863a09fd7299db7ca6d810b523a3f86388ae0bcbb97361756549d8d845 -->
~~~~~~markdown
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
~~~~~~

<!-- FILE: supplies/dm-ondemand/CB-DM-COMBAT-MODE.md sha256=ec6c07ebe03b9f131c18fbd450ec5c2fc355f3815000903c789a171f893f9d1d -->
~~~~~~markdown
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
~~~~~~

<!-- FILE: supplies/dm-ondemand/CB-DM-DEATH-AND-RETCON.md sha256=5eb71d091455fe5deb8678f4bd93c8ca0c9dd991f3b4fc5244d387485e68e84b -->
~~~~~~markdown
# CB-DM-DEATH-AND-RETCON

Audience: dm-ondemand · Version: 0.2.10
Purpose: Open when a PC dies, the whole party falls, or you made a mistake that changed a roll, HP, a death or the clock.

Death and a total party kill (TPK)
- A PC at 0 HP makes death saves with `dice.py` (1d20, label 'death save NAME'; never skipped, never fudged), recorded with `campaign.py death-save CHAR --roll R-NNNN` (10+ success, 1 = two failures, 20 = up at 1 HP; three of either end it). Damage at 0 HP is `campaign.py hp CHAR -N` (one failure; add `--crit` for two). The counts live in state, never in your memory.
- One PC dead: tell it plainly in narration. The player may bring in a replacement at the party's level: the builder makes the sheet (`party_build.py`); you add it with `campaign.py pc-add --sheet FILE --reason "<why>"` (it checks level and name). The dead PC is moved out with `campaign.py pc-retire CHAR --reason "died" (story words, never a sealed id)` (kept under "fallen", never deleted).
- Whole party down (TPK): stop the scene, write it plainly, then offer the player three choices in one line, "Your call.": (1) a new party at the same level picks up the story (replacement PCs as above), (2) the foes take them captive instead, only if the card or the foes' stance allows it (say so, no dice change), (3) end the campaign here (open CB-DM-CAMPAIGN-END). Record the answer: `campaign.py wipe-choice --choice new-party|captive|end --by "<player's words>"`. Never undo the deaths by fiat.

Retcon (only for YOUR mistake, never to save the party from honest dice)
- A roll you should not have made, or made with the wrong numbers: `dice.py void --ids R-0012,R-0013 --reason "<mistake>"` (the roll log is never edited; voids go in roll_voids.jsonl), then roll again correctly. reply_check refuses a voided id.
- 0.2.12: only advantage or disadvantage was wrong on a 2d20 roll? Don't throw the dice away: the right die is already in that roll (the higher one with advantage, the lower one with disadvantage, the first one with neither). Read that die, keep the roll id, and note the correction (campaign.py note decision "R-0056 read as a straight roll: first die 19"). Void and re-roll only when the right result can't be read from the roll (wrong modifier, wrong dice, a roll that should not have happened).
- A PC wrongly marked dead (your rules error): `campaign.py condition CHAR remove dead --dm-error "<what went wrong>" --hp N`. Brought back by a spell: `--revived`.
- The clock moved too far by mistake: `campaign.py clock-back HOURS --dm-error "<what went wrong>"`.
- Always log it: `campaign.py note dm_error "<what> (remedy: <what you did>)"` and tell the player in one plain line.
- 0.2.8: a PC at 0 HP who is stabilized (three death-save successes, Spare the Dying, Medicine DC 10): `campaign.py stabilize CHAR --roll R-NNNN` (a death save or Medicine roll for that PC) or `--by "Spare the Dying"`; the status block shows "(stable)"; healing or a long rest clears it, a hit at 0 restarts death saves.
- The fallen stay remembered: `pc-retire` keeps the sheet; every handoff lists them under `fallen` and the world bible names them. A replacement may not reuse a fallen character's name (`pc-add` refuses it).
- A party wipe ending is 200-400 words like any epilogue: check it with `reply_check.py check --kind epilogue` (it refuses a dead PC written as a survivor).
- 0.2.10, after a PC death (the owner: keep the cards as written): the remaining cards and fights stay exactly as written; never ask for or make a rescale because the party is smaller. The party is undersized, and the builder's checks only warn about it. After the death is told, offer the options once, in character (a grieving companion, an NPC, a temple or healer they know of): recruit a replacement character, seek resurrection services for the fallen (paid in game coin, per 5e: e.g. raise dead, or revivify where the setting allows), or go on as they are. Then follow the player's choice and do not bring it up again on later cards unless the player does.
~~~~~~

<!-- FILE: supplies/dm-ondemand/CB-DM-DOWNTIME-AND-ECONOMY.md sha256=5cab303f3e34c3c4e4ecef833f1a8629d097198cfaa0432604ebd43d6a0a166f -->
~~~~~~markdown
# CB-DM-DOWNTIME-AND-ECONOMY

Audience: dm-ondemand · Version: 0.2.6
Purpose: Open for buying, selling, training, wages, or rest between quests.

- Prices and wages come from the card's Rewards or the plan's table. Never invent one; if none is listed, use the PHB price list and add a `do_not_invent` note for the handoff.
- Downtime activities follow the chosen supplement, in one line.
- Milestone leveling only, at the point the card names.
~~~~~~

<!-- FILE: supplies/dm-ondemand/CB-DM-HANDOFF.md sha256=557de359da5af51996fd6ded696c06b97b9ee03264db04e6b70328f5f94ae1b2 -->
~~~~~~markdown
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
~~~~~~

<!-- FILE: supplies/dm-ondemand/CB-DM-LEVEL-UP.md sha256=119a14da0a2b3a6c4fb0e75f85da1c3b03a79854b047a9a7384f2ca268662260 -->
~~~~~~markdown
# CB-DM-LEVEL-UP

Audience: dm-ondemand · Version: 0.2.8
Purpose: Open when the party gains a level (the card says so, or a milestone the builder set). One script call per PC; never hand-edit a sheet.

- Command: `campaign.py levelup CHAR --to-level N --hp average` (or `--hp rolled --hp-roll R-NNNN` after a `dice.py roll 1dX` for that PC's Hit Die). It recomputes level, proficiency, mods, saves, skills, attacks, AC, spell slots, save DC, features (Improved Critical crit on 19, Sneak Attack dice, Action Surge, Channel Divinity) and Hit Dice, and prints every change.
- Level 4 needs `--asi STR+2` (or `--asi DEX+1,CON+1`) or `--feat "<name>"`: ask the player which. A new cantrip needs `--cantrip "<name>"`. A wizard copies exactly 2 spells: `--add-spells "A,B"`. Prepared casters re-pick with `--prepare "A,B,..."`.
- The script refuses a missing choice and says what it needs; ask the player in one short line, then rerun. Paste the change lines the script printed into your reply (short), then the status block.
- Subclass names appear only from their level (Cleric 1, Wizard 2, Fighter and Rogue 3).
- Hit Dice: spend on a short rest with `dice.py roll 1d10+CON` then `campaign.py hd CHAR --roll R-NNNN`. A long rest restores half the party's Hit Dice (rounded down, min 1), at most one long rest per 24 hours.
0.2.8: a cleric or wizard levelling up keeps the old prepared list unless `--prepare` is given; the script prints "ASK the player: re-pick prepared spells?" so ask. `--cantrip A,B` takes a list. Errors name the spell at fault (a Life domain spell in --prepare, a spell already in the book).
~~~~~~

<!-- FILE: supplies/dm-ondemand/CB-DM-LORE-LOOKUP.md sha256=5d8a8f5acbdc30c0d330c8c35f188e5032bdea150394460e4b3ae65516996f6e -->
~~~~~~markdown
# CB-DM-LORE-LOOKUP

Audience: dm-ondemand · Version: 0.2.5
Purpose: Open when this campaign is set in an earlier campaign's world (the file shared/lore.json exists) and a place, person, faction, relic or event from before comes up.

1. Look it up, never from memory: `python3 $CB_HOME/scripts/campaign.py --root R get lore` lists the sections; `get lore places|npcs|factions|history|items|legend|canon_facts|names|gap|ride_time_chart` prints one. This is everything the player-facing world remembers, already shifted in time. There is no more than this for you.
2. `gap` says how many years passed and what changed. People who were alive then may be dead or old now (their `fate` and `age_now` are final); places carry an `era_note`. Honor them.
3. Deeds of the old party survive as legend: tales are retold and may be distorted. Do not confirm or correct a legend unless your card says so.
4. If the lore does not answer a question, say you do not know yet; never invent a fact that contradicts it. Sealed history is never in your files: do not guess it. Reveal only what your card's sealed pointers give you.
5. Names in the lore are taken: a new character or place may not reuse one.
~~~~~~

<!-- FILE: supplies/dm-ondemand/CB-DM-RULINGS-LOG.md sha256=56893d628cb5ec958175c6d4216c125643acabfb538c9fec8dc2300fb7a07be8 -->
~~~~~~markdown
# CB-DM-RULINGS-LOG

Audience: dm-ondemand · Version: 0.2.8
Purpose: Open when the player rules on a fact or procedure. Settled rulings are never re-asked.

- Log it: `campaign.py note ruling "<the ruling>" --ref "msg N"`. It goes to `shared/rulings.md` and into the handoff.
- Never re-ask or re-rule it, you or later DMs.
0.2.8: set the DC (in your notes) before you roll the check, then rule from the roll. Crit damage: write the normal dice; `dice.py --for` doubles them (never double by hand).
~~~~~~

