# Campaign Builder for D&D 5e

**Unofficial fan tool, not affiliated with Wizards of the Coast.** Uses 5e 2014 rules mechanics. "D&D" and "Dungeons & Dragons" are trademarks of Wizards of the Coast. Monsters and rules terms come from the System Reference Document 5.1 (see [SRD-ATTRIBUTION.md](SRD-ATTRIBUTION.md)); no other Wizards of the Coast text is included.

Built with Grok Bot by MagicTurtle, a mechanical engineer.

A bot-run tabletop campaign needs three things most chatbots lose over a long game: a story that does not spoil itself, rules that do not drift, and numbers (HP, items, dice, NPCs) that stay the same from session to session. Campaign Builder is a package of plain Python scripts and rule files that makes one assistant bot act as a **builder**. It interviews a player, writes the whole campaign as sealed story cards, and then creates **one fresh DM bot per card**. Each DM gets only its own card, a kit of rules, and the exact party state from the DM before it.

Python 3 standard library only. No network, no dependencies.

## How it works

```
 player
   |  interview (Standard 15 questions, or Custom 27)
   v
 BUILDER  -- writes the plan + numbered story cards (sealed, never shown to the player)
   |  tests each card (full / quick / none)
   v
 DM 01  --plays card 01-->  handoff file (party state, items, NPCs, time, location)
   |                              |
   |   builder validates + ACKs <-'
   v
 DM 02 ... DM NN  --> final epilogue --> keep going / start a new campaign
```

1. **Interview.** Standard has 15 questions, Custom 27 (37 with the optional extras). Answers change the output: tone, lethality, hard lines, how the DM addresses you, who rolls, story-to-fight ratio, fight difficulty, start level, card testing and more are written into every DM's rules.
2. **Sealed cards.** The builder writes a private plan and numbered cards. Each card has a player-safe opening hook and sealed secrets. Fights are budgeted with the 5e 2014 XP bands and validated before a card is accepted.
3. **One DM per card.** `spawn_dm.py` builds a kit (rules supplies, a rules profile made from the interview, and a startup file) for that card only. A DM checks its own kit with a hash check before it plays.
4. **Handoffs.** When a card ends, the DM writes a handoff file (location, time, HP, items with charges, NPCs, open threads). The builder validates it, rejects tampered or incomplete files, and then spawns the next DM with the state carried over exactly.
5. **Epilogue and next campaign.** After the last card the DM posts a closing epilogue and offers a choice: keep going, or start a new campaign (fully unrelated, the same characters, or the same universe at a different time, or any mix). Same-universe campaigns carry the lore over with a world-bible export and import, and sealed secrets are checked so they never leak into player-facing files.

## Features (v0.2.12)

- **Fight difficulty setting:** easy, normal, hard or brutal, mapped to the 5e 2014 XP bands. A card whose fights do not match the setting is refused, and so is a campaign whose regular fights mostly sit outside the main band. Brutal is capped so it stays brutal but always winnable.
- **Staged boss fights:** every boss or set-piece fight has stages (2 on easy and normal, 3 on hard and brutal). Each stage has a clear trigger, says what changes, and lists its own clever-play options and a winnable path. HP carries over between stages. A whole staged fight is checked against a floor and a ceiling for the chosen difficulty (normal: 1.0 to 1.4 x Deadly; hard: at least 1.6 x Deadly).
- **Automatic boss power-up:** at a stage change, when the party is clearly winning (party HP at 60% or more, nobody at 0, healing used at 25% of party max HP or less, spell slots used at 50% or less), the boss can get a random boost rolled with the dice script and logged. Boosts can go up to 20% over the difficulty ceiling, the same boost type never fires twice in one fight, and it is off on easy. A boss too thin on HP for its next stage can heal up to that stage's minimum, logged the same way.
- **Undersized-party warning:** if a character dies, the cards stay as written. The builder warns that the party is undersized and suggests recruiting a replacement or seeking resurrection, and lets the player carry on as is. The DM offers the options once, in character.
- **Tactics are rewarded through normal rules and story only** (advantage, cover, positioning, terrain, surprise). Dice are never modified or fudged. Every fight must list its clever-play options and a winnable path.
- **Dice honesty:** natural 20 is a crit for everyone, and every damage number comes from its own roll, logged in a roll log that can be verified.
- **Real game state:** level-ups, Hit Dice, death saves, wipe choices, buffs, potions and item quantities, life drain, and a status block on every reply.
- **Fight mix:** story-heavy, even split or fight-heavy, with everyday wording understood ("story mode", "half and half", "combat heavy").
- **Rules profile in every DM kit,** built from the interview answers, so the player's choices reach every DM directly.
- **Spoiler safety:** no spoilers after the interview, an optional peek behind a disclaimer, and sealed-secret leak checks.
- **Consistency tools:** NPC registry, pronoun check, time and travel-time checks, inventory and charges tracking, rolls-first honesty.
- **Per-card testing is an interview choice:** full, quick (default) or none. Integrity and spoiler checks always run.
- **Usage guard:** when usage is low, only the testing level is downgraded. Story quality is never reduced.
- **New campaign at the end or any time:** unrelated, same characters, same universe at another time, mixes or free text.
- **Self-naming:** builders name themselves "`Campaign Builder for D&D 5e - <Title>`" so several can be kept apart.

## Layout

| Path | What it is |
|---|---|
| `scripts/` | All the tooling: campaign state, dice, handoff, lifecycle, difficulty, plan and card checks, rules profile, lore export/import, level-ups, new-campaign |
| `supplies/` | Rule packs as labelled files (`CB-BUILDER-*`, `CB-DM-*`) with a hashed manifest |
| `builder/` | The builder's instructions and description |
| `templates/`, `content/`, `routines/` | DM startup template, QA tester brief, interview bank, made-up sample campaign (party: Bram, Nessa, Cassian, Ivo) |
| `tests/`, `dryrun/`, `export-fallback/` | Unit tests, a 28-step end-to-end dry run, and a packed-text export fallback |
| `DESIGN.md`, `CHANGELOG.md` | Design notes and a one-line-per-change log |
| `SRD-ATTRIBUTION.md` | Required Creative Commons credit for the SRD 5.1 material |
| `docs/INSTALLED_HOME.md` | Notes on the installed-home layout |

## Run the checks

```bash
python3 -m unittest discover -s tests
python3 dryrun/run_dryrun.py --home . --out /tmp/cb-dryrun-out
```

## Test results (v0.2.12)

| Check | Result |
|---|---|
| Unit tests | 375 passed |
| End-to-end dry run | 28/28 steps passed |
| Export fallback (packed skill text rebuilds the home byte for byte, every part under 50,000 characters) | included in the dry run |

## Release notes

### 0.2.12
- Party slots are counted once, so a replacement character no longer makes the party look oversized.
- A boss stage change where exactly one boost fits takes that boost without a roll.
- Item and potion counts reported after use come from the real stack.
- "stop" works on any card after a party wipe.
- The boss top-up heal fires only when the party is smashing the boss, and it is counted in the build-time power-up room.
- Every boss stage is guarded from the moment it starts until the end of its first full round.
- Brutal: the whole-fight ceiling is 2.25 x Deadly (was 2.6) and stage 1 may be Hard. Campaigns pinned before 0.2.12 keep the old ceiling.
- Smaller fixes to the clock, travel, epilogue and pronoun checks, dice crits, duplicate threads, and wording.

### 0.2.11
- The boss power-up never repeats a boost type within one fight, and never picks "heal" right after a boss HP-floor heal.

### 0.2.10
- After a character dies the cards stay as written. Fight budgets use the party size the cards were written for, and a smaller party gets a warning (recruit a replacement, seek resurrection, or carry on) instead of a refusal.

### 0.2.9
- Normal staged bosses 1.0 to 1.4 x Deadly (was 1.3 to 1.8); hard bosses at least 1.6 x Deadly (was 1.4).
- Power-up trigger now uses party HP, healing and spell slots (no round test); off on easy; boosts up to 20% over the ceiling; boss HP-floor heal; stage guard.
- Seven more SRD 5.1 monsters (Giant Rat, Swarm of Rats, Kobold, Giant Wolf Spider, Giant Spider, Ettercap, Specter); average crit damage on hard and brutal.
- Bug fixes: death saves, wipe choice, a "stop" ending, no loot upgrade after a loss, drinkable potions, item quantities, buffs, and the text checkers.

### 0.2.8
- Automatic boss power-up at stage changes, balance fixes for easy and hard bosses, life drain, fallen characters carried in handoffs and the world bible, story-versus-clock warnings, and many smaller playtest fixes.

### 0.2.7
- Staged boss fights, real level-ups, Hit Dice, death and retcon rules, and a long list of playtest fixes.

See `CHANGELOG.md` for the one-line-per-change log.

## Known limits

- Played end to end by AI players in several rounds of playtests on all four difficulties; not yet played by a human group.
- Fight numbers use SRD 5.1 monsters only. Creatures outside the built-in table can still be used by changing counts only (`rescale.py`).
- The builder is written for an assistant platform where one bot can create other bots and message them. The scripts themselves run anywhere with Python 3.

## License

MIT, see `LICENSE`. Monster and rules data from the SRD 5.1 is used under CC-BY-4.0, see [SRD-ATTRIBUTION.md](SRD-ATTRIBUTION.md).
