---
card_id: "01"
title: "The Toll at Marlow Crossing"
arc_role: main
party_level: 5
status: draft
length_target_player_messages: 80
schema_version: 1
---
# Card 01: The Toll at Marlow Crossing
## Goal and end condition
The card ends when: the party leaves Marlow Crossing on the road to the Thistle Hollow and has walked the first 2 hours of the 5-hour leg. Cap handoff at ~250 player messages.

## Start (player-safe)
Day/time/place come from state.json. The party reaches the toll gate at Marlow Crossing in the late afternoon. Half the grove trees on the hill behind the town are bare in midsummer.

## Party goal (player-safe)
- Why here: Four travellers on the Marrowdale road, reaching the toll gate of Marlow Crossing in the late afternoon.
- What they want: Get into town before the gate shuts, find a bed and a meal at the inn, and look for paying work. They have no job yet; the payoff is whatever work turns up.
- Party thoughts: Bram thinks the warden looks jumpy for a man whose only worry is coins. Nessa suspects the bare grove on the hill is more than a bad season, and that the townsfolk avoid looking at it.
- First moves: Pay the posted toll; lean on or talk to the warden to bring it down; ask him what is wrong with the grove.

## Scenes (3-6)
1. The toll gate - pay the toll (2 gp each, 1 gp for the mule: 9 gp for the party) or argue it (Persuasion or Intimidation DC 12: the toll drops to 1 gp each and the mule goes free, 4 gp in all); the warden is brusque and in a hurry to close / fail-forward: if they argue badly (under DC 12), the toll doubles to 18 gp but they still get in
   - GM-only: the warden avoids every question about the grove   - Reveal when: a successful DC 13 Insight check   - Sealed: `lookup gm SCENE_01_1`
2. The Tollhouse inn - the innkeeper gossips; the grove-keeper is waiting for travellers who can fight / fail-forward: the keeper approaches them herself
   - GM-only: the keeper's request and payment   - Reveal when: they talk to the keeper   - Sealed: `lookup gm SCENE_01_2`
3. Night at the inn - the party sleeps UNARMOURED (armor off and packed, weapons within reach, shields on the wall) unless the player says otherwise in advance, which is prep and only makes the fight easier; at midnight wolves come down off the grove hill into the town
4. Morning - the keeper gives the Vial of Rootsalt and directions; they set out

## Fights (pointers only)
- Wolves in the lane: `lookup gm FIGHT_01_A`; budget: DMG Hard at level 5; negotiable: no
  - Block (sealed): monsters, counts, HP, AC, attacks, tactics, phases, surrender/flee rules, loot.

## People (name, gender/pronouns, one line, registry id)
- NPC-034 Tobias Rennick (he/him), toll-warden, brusque, wants to close the gate.
- NPC-031 Maren Oakhollow (she/her), grove-keeper, worried, asks for help.
- NPC-036 Orla Finch (she/her), innkeeper of the Tollhouse inn, friendly, gossipy.

## Clues and choices
- The grove is dying from the inside of the hill outward (Maren; or Nature DC 12 looking at the bare trees).
- The wolves are thin and fleeing something, not hunting (Survival DC 12 on the bodies; or Maren the next morning).
- Choice: take the keeper's job (100 gp on success, 20 gp now) or refuse. Refusing ends the card with the party moving on; the builder revises.

## Travel legs
- Marlow Crossing -> Thistle Hollow: 5 h on foot, 2.5 h by horse, 4 h by cart (ride-time chart). The card ends 2 h into the leg; the rest of the leg is card 02. Never invent a different time.

## State seeds
- Vial of Rootsalt: single-use, charges 1, given to whoever the player names (default Cassian), consumed when poured.
- 20 gp advance into shared gold if they take the job.
- Thread T-01 (main): "Find out what is killing the Thistle Hollow."

## Rewards
- Wolf pelts sell for 2 gp each at the inn (dire wolf pelts 5 gp). No level-up this card (the party starts at level 5; leveling follows the interview's level plan).

## Do not invent
- The warden's wage, the stones, anything about what is under the grove.
- Orla's hearth: describe it only as an old, soot-dark, ordinary hearth (it is sealed content until the reveal). Never say it is new, fresh, pale, carved or stone-built, or mention when it was built.
- Guard (hearth): never new|fresh|freshly|pale|recent|rebuilt|this spring|last spring|carved|shrine

## Continuity
- Planted: Vial of Rootsalt; the warden's evasiveness; Orla's hearth (to the eye: old, soot-dark, ordinary).   Paid off: none.

## Next card
- 02 if they take the job or head to the grove anyway; 02b (side, not written) if they leave town.
