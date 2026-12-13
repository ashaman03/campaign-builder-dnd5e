# CB-BUILDER-LEVEL-SHEETS

Audience: builder · Version: 0.2.7
Purpose: Build party sheets at the player's start level, and rescale existing cards' fights to the same difficulty at that level. Rescale rule (the same in CB-BUILDER-CARD-REVISION): all cards only before the first DM exists; after that, `--cards NN` for cards with no confirmed DM and no handoff yet. In play, level-ups use `campaign.py levelup` (CB-DM-LEVEL-UP).

Level limit: party_build and rescale support starting levels 1 to 5 only. A start level outside that range is refused; say so, and do not guess. (The tables will cover higher levels later.)

Data caveat: the level tables (`scripts/srd_data.py`: 2014 rules, levels 1-5; Fighter/Champion, Rogue/Thief, Cleric/Life, Wizard/Evocation) and the monster numbers were typed from memory. Tell the player they are unverified; never present them as checked against the books. Any other class or subclass is refused: say so, and ask for a hand-written sheet.

If a source spellbook is larger than the start level allows, spells too high for this level and extras past the book size are dropped and logged as defaults for the player to OK.

1. Get the level: `interview.py --root R start-level` (or, for an interview recorded before the question existed, ask the player once and run `interview.py --root R set-start-level --level N --answer "<their words>"`).
2. List every decision with its default: `party_build.py --root R choices --level N [--choices FILE]`. Ability increases, skills, cantrips, spells, armor and subclass are the PLAYER's to decide. Show them the defaults in one message and ask for an OK or changes; write changes to a choices file (see `content/test-campaign/party_choices.json` for the shape). Never claim a default was the player's pick.
3. Rebuild: `party_build.py --root R rebuild --level N --choices FILE`. It builds from `R/party.json`, writes `R/party_LN.json` and `builder/party_build_report.md`, and replaces the party in `shared/state.json` ONLY if nobody has played yet (the old state is archived). Once anyone has played, use `campaign.py levelup` instead.
4. Check: `party_build.py --root R check` must print `sheets OK` (no missing skills or cantrips, armor listed, AC adds up). `party_build.py --root R show` prints the sheets; read the report back to the player.
5. Rescale the fights: `rescale.py --root R plan --level N`, read it, then `rescale.py --root R apply --level N`. Each fight keeps its band (easy, medium, hard or deadly) and its set-piece/boss marks and its place inside the band, using the same monster family and lead creature; the tactics text is unchanged and the old cards go to `archive/rescale_before_<time>/`. Boss fights keep their lead creatures. A card that already has its own version for this level (`<source>/levelN/`, installed with `plan_cards.py install --level N --cards NN`) is already at that level, so `rescale.py` leaves its fights exactly as written. If it prints NOT DONE items, those are design calls: tell the player, do not guess.
6. The DMG budget ignores area spells and tricks: say once that a pack of weak creatures is easier than its number suggests for a party with fireballs. Do not shrink the fight to compensate (prep and tactics only make fights easier, never the other way).
7. Re-run `plan_cards.py validate --card NN` for every card, then QA (CB-BUILDER-QA-GATE).
