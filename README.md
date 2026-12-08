# Campaign Builder for D&D 5e

**Unofficial fan tool, not affiliated with Wizards of the Coast.** Uses 5e 2014 rules mechanics. "D&D" and "Dungeons & Dragons" are trademarks of Wizards of the Coast. No Wizards of the Coast text is included beyond SRD-safe terms.

Built with Grok Bot by a mechanical engineer.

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

## Features (v0.2.6)

- **Fight difficulty setting:** easy, normal, hard or brutal, mapped to the 5e 2014 XP bands. A card whose fights do not match the setting is refused, and so is a campaign whose regular fights mostly sit outside the main band. Brutal is capped (1.3x Deadly) so it stays brutal but always winnable.
- **Tactics are rewarded through normal rules and story only** (advantage, cover, positioning, terrain, surprise). Dice are never modified or fudged. Every fight must list its clever-play options and a winnable path.
- **Dice honesty:** natural 20 is a crit for everyone, and every damage number comes from its own roll, logged in a roll log that can be verified.
- **Fight mix:** story-heavy, even split or fight-heavy, with everyday wording understood ("story mode", "half and half", "combat heavy"). The number of fights per card follows the setting.
- **Rules profile in every DM kit,** built from the interview answers, so the player's choices reach every DM directly.
- **Spoiler safety:** no spoilers after the interview, an optional peek behind a disclaimer, and sealed-secret leak checks.
- **Consistency tools:** NPC registry, pronoun check, status block on every reply, travel-time chart, inventory and charges tracking, rolls-first honesty.
- **Per-card testing is an interview choice:** full, quick (default) or none. Integrity and spoiler checks always run.
- **Usage guard:** when usage is low, only the testing level is downgraded. Story quality is never reduced and cards are never made leaner.
- **New campaign at the end or any time:** unrelated, same characters, same universe at another time, mixes or free text. The builder can run it itself or create a fresh builder bot, hands-off for the player.
- **Self-naming:** builders name themselves "`Campaign Builder for D&D 5e - <Title>`" so several can be kept apart.
- **Idea message:** send an idea and it sets up the interview answers, rules and lore for you.

## Layout

| Path | What it is |
|---|---|
| `scripts/` | All the tooling: campaign state, dice, handoff, lifecycle, difficulty, plan and card checks, rules profile, lore export/import, new-campaign |
| `supplies/` | Rule packs as labelled files (`CB-BUILDER-*`, `CB-DM-*`) with a hashed manifest |
| `builder/` | The builder's instructions and description |
| `templates/`, `content/`, `routines/` | DM startup template, QA tester brief, interview bank, made-up sample campaign (party: Bram, Nessa, Cassian, Ivo) |
| `tests/`, `dryrun/`, `export-fallback/` | Unit tests, a 28-step end-to-end dry run, and a packed-text export fallback |
| `DESIGN.md`, `CHANGELOG.md` | Design notes and a one-line-per-change log |
| `docs/INSTALLED_HOME.md` | Notes on the installed-home layout |

## Run the checks

```bash
python3 -m unittest discover -s tests
python3 dryrun/run_dryrun.py --home . --out /tmp/cb-dryrun-out
```

## Test results (v0.2.6)

| Check | Result |
|---|---|
| Unit tests | 223 passed in this public repo (224 in the private build; one test that needs a private campaign folder was removed) |
| End-to-end dry run | 28/28 steps passed |
| Sample builds across interview paths and settings (private sandbox harness, not in this repo) | 13/13 |
| Difficulty (4) x fight mix (3) matrix, no fight outside its difficulty band (private harness) | 12/12 |
| Extra edge checks (private harness) | 49/49 |
| Package-check failures | 0 |

## Known limits

- **Not yet playtested end-to-end by a human.** Full card testing was simulated, not run with a real model playthrough. An AI-player playtest is planned.
- **Some monster and level numbers are typed from memory and unverified** against the official reference. Treat them as unverified until checked.
- The builder is written for an assistant platform where one bot can create other bots and message them. The scripts themselves run anywhere with Python 3.

## License

MIT, see `LICENSE`. Copyright 2026 MagicTurtle.
