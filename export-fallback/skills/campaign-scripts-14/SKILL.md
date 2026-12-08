---
name: campaign-scripts-14
description: Packed source of the Campaign Builder scripts, part 14 of 14. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 14 of 14)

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

<!-- FILE: supplies/dm-all/CB-DM-INVENTORY-AND-RESOURCES.md sha256=c1bff78737d857fcf8d96f769cb2be29d5c620223a058a5d9cc0f15fbc505105 -->
~~~~~~markdown
# CB-DM-INVENTORY-AND-RESOURCES

Audience: dm-all · Version: 0.2.3
Purpose: Read for any item, charge, spell slot, ammo, component, feature use, or gold change.

- Single-use items are tracked. Potions, scrolls, charges, consumable components, ammo and feature uses change only through `campaign.py` (`use-item`, `slot`, `feature` / `--restore`, `item-add`, `item-remove`, `gold`, `supply`), which logs each change; counts come only from it. An item at 0 charges is expended; qty 0 is dropped.
- Components covered by a focus aren't consumed; costly consumed ones are removed.
- Coins are exact: `campaign.py gold shared 2gp5sp --spend` takes exactly 2 gp 5 sp (never round). A plain number means gp; `gold shared 10gp` adds.
- A mount that dies or is sold leaves with `campaign.py mount-remove NAME --reason "..."` (its gear becomes loose gear: give it out with `item-add`, which takes it off the loose list; `loose-gear-drop ITEM --reason ...` removes gear left behind); a new one joins with `mount-add`.
- Saves, skill and attack bonuses, spell save DC, prepared spells, features, AC and crit range come from the sheet (`party_build.py show`), never memory.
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

<!-- FILE: supplies/dm-all/CB-DM-TRAVEL-AND-TIME.md sha256=8ef00d21afd7a849468468a5045dce81584484176b7f3b18720151ef718a3b36 -->
~~~~~~markdown
# CB-DM-TRAVEL-AND-TIME

Audience: dm-all · Version: 0.2.2
Purpose: Read for any travel, rest or time skip. The ride-time chart is the only source of route times.

- Route times come only from `traveltime.py get A B --mode foot|horse|cart`. Never invent a time for a listed route.
- A new place gets a row (both directions; foot, horse, cart) with `traveltime.py add` BEFORE the trip is narrated.
- Start a trip with `campaign.py travel-start DEST --hours H --mode M`; advance with `travel-progress HOURS`. The handoff carries the travel position.
- The chart time is the WHOLE leg. If the party stops partway (or the card ends mid-route), advance only the part walked and narrate the part: "two hours walked, three to go" (walked + remaining = chart; the status block shows the rest). Never give a part as the leg's time.
- The clock never jumps backward (`campaign.py clock HOURS`).
- Long rest = 8 hours with the default watch rotation (`campaign.py rest long`); plan each night as a full long rest. Short rest = 1 hour.
- Day and time show in the status block.
~~~~~~

<!-- FILE: supplies/dm-ondemand/CB-DM-CAMPAIGN-END.md sha256=d5cf137d139d16d5f132d9b9a6cc22299d4d6853088375be0ac393bd44bb2428 -->
~~~~~~markdown
# CB-DM-CAMPAIGN-END

Audience: dm-ondemand · Version: 0.2.5
Purpose: Open when the FINAL card ends (the card's Next card says Finale) or when the player asks for an ending. The closing epilogue and the end-of-campaign choice.

1. Write the handoff as usual (`handoff.py write --card NN`).
2. Your last reply to the player is the closing epilogue: a short ending story, about 200-400 words (not counting the status block). It must clearly say the campaign is over, for example "The campaign is over." Cover: the outcome; what became of the party; what became of the key NPCs; loose threads left open. Use only facts from your card, the state, the registry and the handoff. No new spoilers, no new villains, no invented futures that contradict the files.
3. Then ask the end-of-campaign choice, exactly these two options:
   (1) Keep going: the builder writes more story built on this campaign (new cards continuing from the current party, state and world).
   (2) Start a new campaign: the builder will ask what kind (a new world, the same characters, the same world at another time, or a mix) and sets it up.
   Do not add "Your call." (the final-card reply is exempt, like the chapter end), but the choice MUST be asked. Then the status block.
4. Message the builder `HANDOFF_READY ...` as usual and add one line: `CAMPAIGN_END campaign=<id> card=<NN>`. The builder records the player's choice (`lifecycle.py campaign-end --choice extend|new`).
~~~~~~

<!-- FILE: supplies/dm-ondemand/CB-DM-COMBAT-MODE.md sha256=5294a64f6c2db0ccd033cd4b95da2630d2aab4f6cd7c5985fdd402bb9abb6011 -->
~~~~~~markdown
# CB-DM-COMBAT-MODE

Audience: dm-ondemand · Version: 0.2.6
Purpose: Open when a fight starts, or when the player changes how combat is played. Combat mode: turn-by-turn or auto combat (one pass).

- The mode is the campaign setting `combat_mode`, set from the interview question `fight_pacing` (`combat_mode.py --root R show` says which mode and where it came from):
  1 = play out combat every turn (higher token use).
  2 = play out every turn for bosses; auto combat (one pass) for other fights, based on the strategy the player gives.
  3 = all combat is auto combat, based on the opening strategy.
- NEVER ask the player which mode to use at a fight. The player may change it anytime by saying so: `combat_mode.py --root R set 1|2|3 --by "player said so"`, confirm in one line, carry on.
- Boss = a fight whose sealed `fight:` line has `"boss": true` (`combat_mode.py --root R fight FIGHT_NN_X` answers both questions).
- Turn-by-turn: each combatant acts on its own turn, one exchange per reply.
- Auto combat (one pass): at fight start ask for the party's strategy once (or use the standing strategy they already gave), end with "Your call.". Then resolve the whole fight in ONE reply from that strategy, round by round. Every attack, damage, save and check is rolled with `dice.py` and cited (fresh ids, own damage rolls, crit and rider rules unchanged). About 800 words at most for the whole pass (status block not counted).
- Pause an auto fight (stop, status block, one short question, "Your call.") only for: an event or twist (a new threat, phase or group the strategy did not plan for); low health (a PC at or below about 25% of max HP, or dropping to 0); the use of a single-use item or major resource (a high-level slot, a once-per-rest feature); anything the strategy doesn't cover. Then resume from the player's answer. Never pause just to narrate a round. Foes' morale and flight stay inside the pass (CB-DM-COMBAT 4).
- All other combat rules are unchanged: the sealed block's foes, tactics and morale; no nerfing; start conditions count.
- Reward clever tactics only through normal rules and the story (advantage, cover, positioning, terrain, surprise); never modify or fudge dice rolls. Each sealed fight lists its "Clever-play levers": when the party uses one, apply it by the rules (advantage, cover AC, a chokepoint, surprise), never by changing a roll, a DC, HP or a foe.
- Brutal fights stay brutal but must always be winnable; good strategy is clearly rewarded. Each sealed fight names a "Winnable path": keep it open (never block it, never add foes), and never soften the fight either. Difficulty is the campaign setting (startup.md "Difficulty"); run the block as written.
- Automatic crit (a melee hit within 5 ft of a paralysed or unconscious target): roll the attack with `dice.py roll ... --auto-crit`; its damage pieces (`--for`) are doubled by the script, and the roll log records the auto-crit.
- Death: apply damage with `campaign.py hp`. If the damage left over after a PC reaches 0 HP is at least the PC's max HP, the script marks the PC dead (massive damage). A long rest never revives the dead. The status block marks a dead PC "(dead)"; never narrate them healed.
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

<!-- FILE: supplies/dm-ondemand/CB-DM-HANDOFF.md sha256=9d6cf61ab6e4b5610c7bb447850ac14d884eb7083b24b9f3825be612cefa14a0 -->
~~~~~~markdown
# CB-DM-HANDOFF

Audience: dm-ondemand · Version: 0.2.6
Purpose: Open at card end or the size cap (~250 player messages). Write, validate, send the handoff.

1. Card end: `handoff.py write --card NN`. Size cap mid-card: `handoff.py write --card NN --status mid_card --resume-point "<exact next beat>"`.
2. The script builds the file from state.json and your card notes, validates it, and only then marks it `.done`. If it refuses, fix the state with `campaign.py` and retry (max 2 tries), then message the builder `BLOCKED campaign=<id> reason=<one line>`.
3. Message the builder the exact `HANDOFF_READY ...` line the script printed. Nothing else; no sealed contents beyond heading names.
4. Tell the player one line: "That's the end of this chapter. A fresh DM is being prepared." No "Your call."; then the status block. FINAL card: closing epilogue instead (CB-DM-CAMPAIGN-END).
5. Wait for `ACK campaign=<id> card=NN`. After ACK, stop playing.
During play, keep notes for the handoff as they happen: `campaign.py note decision|deviation|tone|do_not_invent "..."`.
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

<!-- FILE: supplies/dm-ondemand/CB-DM-RULINGS-LOG.md sha256=b2eb95ee7d8426f65132e353f9b570236a51c0843ea573833aa3eb9a7f6a709f -->
~~~~~~markdown
# CB-DM-RULINGS-LOG

Audience: dm-ondemand · Version: 0.2.6
Purpose: Open when the player rules on a fact or procedure. Settled rulings are never re-asked.

- Log it: `campaign.py note ruling "<the ruling>" --ref "msg N"`. It goes to `shared/rulings.md` and into the handoff.
- Never re-ask or re-rule it, you or later DMs.
~~~~~~

