---
card_id: "02"
title: "The Thistle Hollow"
arc_role: main
party_level: 4
status: draft
length_target_player_messages: 100
schema_version: 1
---
# Card 02: The Thistle Hollow
## Goal and end condition
The card ends when: the party has found the empty stone sockets at the Old Shrine and decides what to do next (confront the warden, or go below the shrine). Cap handoff at ~250 player messages.

## Start (player-safe)
Day/time/place come from state.json. The party is on the road from Marlow Crossing with 3 hours of the walk left. The grove comes into view: grey bark, leaves curled, no birds.

## Party goal (player-safe)
- Why here: Heading up the hill to the Thistle Hollow, three hours of road left, after the night the wolves came down into Marlow Crossing.
- What they want: Find out what is killing the grove and stop it. If the party took Maren's job: 100 gp on success (20 gp already paid); if they refused it, they came to see for themselves.
- Party thoughts: Ivo thinks the rot spreads from somewhere up the hill, not from the edges. Cassian suspects the grove is being poisoned or cursed, and that someone in town knows more than they said.
- First moves: Keep walking and study the dying trees; follow the worst of the rot uphill; look for the shrine Maren mentioned.

## Scenes (3-6)
1. Arrival - the last 3 hours of the road; the trees get worse toward the hill's crown / fail-forward: the path itself leads to the shrine
   - GM-only: the rot spreads from the Old Shrine   - Reveal when: Nature DC 13 or following the worst trees   - Sealed: `lookup gm SCENE_02_1`
2. The waking trees - dead wood moves; the fight starts when they step between the oldest rows
3. The Old Shrine - six empty sockets in a ring of stone; fresh chisel marks / fail-forward: if they miss the marks, Maren's notes mention the shrine stones
   - GM-only: the toll-seal marks on the sockets   - Reveal when: Investigation DC 12 at the sockets   - Sealed: `lookup gm SCENE_02_3`
4. Choice - head back to confront the warden, or try the stair under the shrine now

## Fights (pointers only)
- The waking trees: `lookup gm FIGHT_02_A`; budget: DMG Hard at level 4; negotiable: no
  - Block (sealed): monsters, counts, HP, AC, attacks, tactics, phases, surrender/flee rules, loot.

## People (name, gender/pronouns, one line, registry id)
- NPC-031 Maren Oakhollow (she/her), grove-keeper; may come along if asked (non-combatant, stays back).

## Clues and choices
- The sockets held warding stones; the chisel marks carry the Marlow toll seal (Investigation DC 12, or Maren recognizes the seal).
- A stair under the shrine floor breathes cold air (Perception DC 10).
- Choice: confront the warden first (Old Shrine -> Marlow Crossing is 1 h + 5 h on foot), or go below now. Either way the card ends here.

## Travel legs
- Marlow Crossing -> Thistle Hollow: finish the last 3 h of the 5 h foot leg. Thistle Hollow <-> Old Shrine: 1 h on foot. Never invent a different time.

## State seeds
- Maren's notes (mundane item, given to the party). Thread T-02 (main): "Learn who took the shrine stones."

## Rewards
- None in coin. Milestone: level 5 at the end of this card.

## Do not invent
- Who sold the stones (only the seal is evidence), what is under the stair.

## Continuity
- Planted: toll-seal marks; the stair.   Paid off: the bare trees (card 01).

## Next card
- 03 in both branches (start location follows the handoff).
