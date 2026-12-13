# Campaign Builder for D&D 5e: release notes 0.2.12

Written after the privacy scrub of the public copy. Only made-up sample names appear here.

## Changes since 0.2.11

- Party slots are counted once. Adding a replacement character after a death no longer makes the party look oversized when cards are revised and checked.
- A boss stage change where exactly one boost fits now takes that boost without a roll (this used to crash).
- Item and potion counts reported after use come from the real stack.
- After a party wipe, "stop" works on any card.
- The boss top-up heal fires only when the party is smashing the boss, and its largest possible heal is counted in the build-time power-up room.
- Every boss stage, including stage 1, is guarded from the moment it starts until the end of its first full round (up to 8 x party level of HP per stage change).
- Brutal: the whole-fight ceiling is 2.25 x Deadly (was 2.6), and stage 1 may be Hard. Campaigns pinned before 0.2.12 keep the old 2.6 ceiling. Older bosses that are over the limit only because of guard HP are migrated instead of refused.
- Smaller fixes: clock, travel, epilogue and pronoun checks; a save or check is never counted as a crit; duplicate open threads are refused; the undersized-party warning shows during a card; clearer Mage Armor wording; a missing card gives a clean error.

## Public copy

- Real names and private references are removed. The author and copyright holder is MagicTurtle.
- Sample setting names are the generic public ones (Thistle Hollow, Marlow Crossing).
- Monster data is SRD 5.1 only, credited in SRD-ATTRIBUTION.md (CC-BY-4.0).

## Checks on this copy

- Unit tests: 375 passed.
- End-to-end dry run: 28/28 steps passed.
- Export-fallback test: passed.
- Names, paths, email and token grep: clean.
