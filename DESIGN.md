# D&D Campaign Builder — Design v0.3

**Status:** decisions recorded (v0.3) · **Date:** Dec 5, 2026 · **Scope:** design only. A private test build exists; nothing has been published.

> Every example in this doc (party, places, NPCs) is made up. The template this describes must carry no personal campaign content.

> v0.3 note (2026-12-05, the owner): one bot, rules as labeled supply files plus a manifest, no shared skills. Wherever sections below say skills, read them as supply files in the builder's installed home (supplies/builder/CB-BUILDER-*.md and supplies/dm-all/CB-DM-*.md, listed in supplies/manifest.json). The builder copies each DM's kit into that DM's folder and the DM reads it at session start. Nothing is saved to the shared skill library.

> v0.3.1 note (2026-12-06, the owner): the party's starting level is now an interview question (Q14, default 1); sheets are built at that level and the cards' fights are rescaled to the same difficulty (Q15). Spawning a DM is two steps, and a sanctioned rollback exists (Q16). Coins are exact (Q17).

---

## 1. One-paragraph summary

The **Campaign Builder** is one shareable bot template. It replaces the hand-run story-writer. It interviews a player, writes a private campaign plan and numbered **story cards**, then creates **DM1** with only card 1, the party state, and a **rules pack**. When a DM finishes its card, it writes a **handoff file** and pings the builder. The builder revises the next card to match what actually happened, **fast-forward-tests** the new DM against the player's style, and creates the next DM. The whole system is "zipped" into one template that unpacks itself on first run.

## 2. Goals and non-goals

### Goals
1. **No spoilers.** The player never sees cards, the plan, or other DMs' material. Only the builder holds the whole story.
2. **No drift.** Stats, gear, single-use items, NPC names and genders, and the clock stay consistent across DMs. State lives in files and scripts, not in a chat's memory.
3. **Fresh DM per card.** Each DM gets a short context: its card, the current state, and the rules. That keeps replies sharp and usage low.
4. **Rules travel with the campaign.** The rules pack is the same for every DM and is versioned.
5. **Automatic handoffs.** Card end, handoff file, builder revision, QA gate, next DM, with little or no player effort.
6. **Quality gate.** No DM reaches the player until it has passed a fast-forward test.
7. **Self-unpacking.** One template import gives a working builder that creates its own folders, scripts, and skills.
8. **Recoverable.** Any bot can die mid-step and the system resumes from files.

### Non-goals (first shipped template)
- Systems other than D&D 5e 2014. The 2024 rules edition and house-blend will be interview options in a later version, not in the first shipped template.
- Multiplayer or group play with several humans. One player, one party (the player may run several characters).
- Image, map, or music generation.
- Replacing a human DM for tables.
- Writing novels from campaigns (a separate workflow).
- A public marketplace listing. Packaging is in scope. Publishing privately or to GitHub is fine, but only after the template has been built and tested privately first (section 14.3, Q9).
- Guaranteed creation of bots inside someone else's account without approval. See section 14.

---

## 3. System overview

```
 PLAYER ──interview──▶  BUILDER (holds plan + all cards, private)
                          │  creates
                          ▼
                       DM1 ──card 1 + state + rules──▶ PLAYER plays
                          │ card ends
                          │ writes handoff_01.json, pings builder
                          ▼
                       BUILDER: validate ▶ revise card 2 ▶ QA gate ▶ create DM2
                          │                                  (fail ▶ rework, max 2 loops)
                          ▼
                       DM2 ──card 2 + state + rules──▶ PLAYER plays ... and so on
```

**Roles**
| Role | Lives how long | Sees | Writes |
|---|---|---|---|
| Builder | Whole campaign | Everything | Plan, cards, revised cards, QA reports, DM bots |
| DM(n) | One card (or until the size cap) | Its card, shared state, rules pack, premise (player-safe) | Shared state via scripts, handoff file |
| Tester | One QA run | The new DM's card and state, plus the player's style profile | QA report |
| Player | — | DM chat, status block, the builder's interview and "next DM ready" notes | — |

The tester may be a builder subagent or a throwaway bot. A new DM is tested before it ships to the player (section 10).

---

## 4. Lifecycle and messaging

### 4.1 Phases

| # | Phase | Who | Output |
|---|---|---|---|
| 0 | Unpack (first run only) | Builder | Folders, scripts, skills in place. If the template import did not carry script files, the builder writes them from script source packed in a skill. |
| 1 | Interview | Builder + player | Player first picks Custom (~25 core questions) or Standard (13 questions). Then `interview.json`, `style_profile.md`. |
| 2 | Plan and cards | Builder | `plan.md`, `cards/card_NN.md`, ride-time chart, canon registry |
| 3 | Player review of the *shape* (optional) | Builder + player | Disclaimer first: the peek may contain spoilers, and the player can back out before anything is shown. Only then, if they agree, a spoiler-free premise, tone, and card-count peek. |
| 4 | Create DM1 | Builder | DM bot, initial `state.json` |
| 5 | Play | DM(n) + player | State changes, roll log, status block |
| 6 | Card end | DM(n) | `handoff_NN.json` plus a ping |
| 7 | Revise | Builder | `cards/card_(N+1).md` revised and a change note |
| 8 | QA gate | Tester + builder | `qa/qa_(N+1).md`, pass or rework |
| 9 | Create DM(n+1) | Builder | New DM bot. The old DM is parked. |
| 10 | Finale | Builder + final DM | Closing epilogue (200-400 words), then the player picks (1) keep going: extend this campaign with new cards, or (2) start a new campaign from the interview (CB-BUILDER-CAMPAIGN-END) |

### 4.2 Message protocol (all short, one line each; payloads travel as files)

| From → To | Message | When |
|---|---|---|
| Builder → Player | Interview questions; optional shape-peek disclaimer then peek; then "Plan ready. Next up: DM1." | Phases 1–4 |
| Builder → DM | `START campaign=<id> card=<NN> state=<path> rules=<version>` | On creation |
| DM → Builder | `HANDOFF_READY campaign=<id> card=<NN> file=<path> sha=<hash>` | Card end or size cap |
| Builder → DM | `ACK campaign=<id> card=<NN>` | Handoff validated |
| DM → Builder | `BLOCKED campaign=<id> reason=<one line>` | Only if play cannot go on |
| Builder → Player | "DM(n+1) is ready: <how to reach it>. Last card: <one-line recap>." | After QA passes |

Rules for messaging:
- **No mid-card pings** except `BLOCKED`. Gaps, rulings, and audit items wait for the handoff.
- **Files are the source of truth; pings only wake the builder.** If a ping is lost, the builder can find the handoff by scanning `handoffs/`.
- **The DM tells the player one line at card end:** the chapter is done and a fresh DM is being prepared. The DM does not name what the next card holds.
- **Builder to player after the interview is logistics only**, except the optional shape peek in phase 3. If the player asks about the story beyond that peek, the builder says it can't spoil it.

### 4.3 Cap-driven handoffs
Hand-run campaigns showed drift once one DM chat ran very long (a few hundred player messages). The design caps a DM chat at about 250 player messages or one card, whichever comes first (default decided 2026-12-05, Q7). A cap hit mid-card writes a `mid_card` handoff with a resume point. The builder still revises, QAs, and creates the next DM, whose card is the *remainder* of the same card.

### 4.4 Stuck-handoff watchdog
**Removed 2026-12-05.** There is no scheduled watchdog routine. Missed handoffs are caught when the builder next wakes and runs `lifecycle.py resume`, which scans `handoffs/`. `watchdog.py` remains only as a manual check. (Q12, 2026-12-05.)

---

## 5. Interview question list

**Path choice first.** Before any interview questions, the builder asks the player to pick:
- **Custom:** the full core interview, about 25 questions, asked in batches of 3–5.
- **Standard:** the 13 questions listed below. Every other question uses its stated default.

Principles: ask in small batches (3–5 at a time). Mark every question **core** or **optional**. Optional ones have a stated default, so skipping is fine. Never ask for plot preferences in a way that spoils, such as "do you want the mentor to betray you?" Ask for appetite instead ("how much do you like twists?").

**Rules edition (first shipped template):** 5e 2014 only (PHB + common supplements). 5e 2024 and house-blend are deferred to a later interview option (decided 2026-12-05, Q1). Do not offer those choices in the first shipped template.

**Standard path (15 questions; 0.2.5 added `card_testing`, 0.2.6 `difficulty_tier`).** Standard asks only these items from the full list, in batches. All other items use their stated defaults (including the opinionated rules-pack defaults in section 8): experience (2), who rolls (3), tone (6), setting type (6.5), story-to-fight ratio (7), lethality (8), content to avoid (9), enemy preferences (10), party (12), starting level (12.5), sheets (13), campaign length (17), and fight pacing / combat mode (22; added to Standard 0.2.4). How to be addressed (5) is Custom-only in this version (Standard uses its default). Setting seed (20) is Custom-only in this version (Standard uses its default). The dice companion (4) is optional.

### A. Basics (core)
1. What rules edition? *First shipped template: 5e 2014 only, not asked. 5e 2024 and house-blend are later-version interview options. Default: 5e 2014 PHB + common supplements.*
2. How experienced are you with D&D: new, some, veteran? This sets how much rules explanation the DM gives.
3. Who rolls the dice: the bot (logged script) or you (paste results)? Both?
4. Do you want the optional dice companion (tap-to-roll screen)? *(optional, not Custom-core; default: no; link in section 8.2. Not integrated into DM prompts yet. Moved off the Custom core 2026-12-05 to make room for setting type.)*
5. How do you want to be addressed in play (name, "you", party title)?

### B. Tone and content (core)
6. Pick or describe a tone: heroic, grimdark, gritty-realistic, whimsical, mystery-noir, horror-lite, etc. Name one or two books, games, or shows as references.
6.5. **Setting type** (asked in Standard and Custom, right after tone; added 2026-12-05): classic medieval fantasy; low-magic and gritty; high fantasy; sci-fantasy (5e-compatible, for example spelljammer-like or magitech); or custom. Default: classic medieval fantasy, because this is D&D 5e.
7. Ratio of story scenes to fights: story-heavy, even split, fight-heavy?
8. How lethal should it be: heroes rarely die, real danger, or brutal?
9. **Content to avoid** (hard lines): topics, creatures, themes. Fade-to-black preferences.
10. **Enemy preferences:** monsters or humans? Any creature types you never want? Do you want villains who can't be negotiated with, or ones who can?
11. Humor level: none, light, frequent. *(default: light)*

### C. Party (core)
12. How many characters, and are they all yours? Names, pronouns, race, class, level, background.
13. Sheets: paste them, link them, or have the builder generate them from a short concept? (The builder validates sheets and normalizes them into `state.json`.)
14. Each character's personality and one hook the story can use (optional per character).
15. Any party rules: formation or "box", standing orders (search procedure, watch rotation, who talks), default protective reactions? *(optional; defaults below)*
16. Do you want companions or hirelings? *(default: no)*

### D. Scope (core)
17. Campaign length: one-shot (1 card), short (3–4), standard (8–10), long (15+). (Do not ask about session length or messages per sitting: the DM message cap is a fixed 250 player messages or one card, whichever comes first; Q7, 2026-12-05.)
18. Starting level (1 to 5 are supported) and expected ending level. Asked on BOTH paths, before the sheets, because the sheets are built at that level (this replaced the Custom-only "levels" question; item 12.5 in the bank). *(default: level 1 start; ending level from campaign length; milestone leveling)*
19. Ending type: closed arc, open-ended, or closed arc with a sequel hook. *(default: closed arc)*
20. Setting seed: invent a world, use a known setting, or a simple "one region, one threat" start? *(Custom; dropped from Standard 2026-12-05 so setting type could be asked on the 12-question path. Standard uses the default: one region, one threat.)*

### E. Play style (core and optional)
21. **Narration density:** rich scene narration or tight? Typical reply length? *(default: ~200–300 words outside fights)*
22. **Fight pacing = combat mode** (reworked 0.2.4, the owner 1:25 PM; asked on BOTH Standard and Custom, never at each fight): "How should combat be played? Pick 1, 2 or 3: 1) Play out combat every turn (higher token use) 2) Play out every turn for bosses; auto combat for other fights, based on the strategy you give 3) All combat is auto combat, based on the opening strategy". *(default: 2, the old default "one pass; boss fights turn-by-turn")*. The answer is stored as the campaign setting `combat_mode`.
23. **Difficulty:** tuned for a party that walks in and swings, or assumes careful prep? *(default: Hard with Deadly set pieces by DMG budget, assuming no extra prep)*
24. Shops, downtime, rests, and bookkeeping: play it out, or summarize? Which activities do you want fully played (interrogations, reports, shopping, record reviews)? *(default: one-line summary for all of these)*
25. Should the DM make recommendations when you're stuck? *(default: no, options only, unless you ask the party in character)*
26. Status block: which fields do you want? *(default in section 8.5)*
27. Should the DM correct its own mistakes that favored you? *(default: yes, always)*
28. Natural 20 crits for everyone? Crit rule? *(default: nat 20 is a crit for all, player and foes alike)*
29. Retcons: if the DM errs, may it fix the world, or must it ask first? *(default: show the fix, get an OK)*

### F. Spoilers and surprises (core)
30. How much do you like twists: none, a few, many? Do you want the DM to ever hint at what's ahead? *(default: a few twists; never hint ahead)*
31. May the builder ask you mid-campaign questions that reveal nothing? *(default: yes)*

### G. House rules (optional)
32. Anything you always change: crit damage, healing, encumbrance, potion rules, flanking, feats, multiclassing, spell lists, Aid-like spells you dislike, etc.?
33. Anything banned or forced (specific spells, items, feats)?

### H. Logistics (optional)
34. Where should the DM chats live (new bot per DM is the default), and how do you want to be told a new DM is ready?
35. Should the builder keep a player-safe recap you can read between sessions? *(default: yes, only what the party has seen)*
36. *(Removed 2026-12-05 with the watchdog routine; this item is no longer asked.)*

**Touchstone reconcile** (2026-12-05): if the player's named examples span different genres or settings, or conflict with the chosen setting type or tone, the builder asks one short clarifying question that names what to take from each (for example, "the politics from Game of Thrones and the grit from The Expanse, in a medieval world?") and records the answer as `touchstone_notes` for plan-and-cards.

**Output:** answers go to `builder/interview.json` and, for style, a half-page `style_profile.md` the tester uses as its player persona (including setting type and any touchstone notes). The builder reads the style profile back to the player once ("Here's how I understood your style. Fix anything.") before writing any cards.

---

## 6. Story-card format

A card is **one chunk of story one fresh DM can run start to finish**. It is DM-only. Target 3–6 KB; hard cap 6 KB. Long material (monster blocks, secret lore) goes in sealed addenda that the DM pulls by heading through a lookup script, one stage at a time, so the DM's startup context stays small.

```markdown
---
card_id: "03"
title: "The Thistle Hollow"
arc_role: main | side
party_level: 4
status: draft | revised | qa_passed | active | done
length_target_player_messages: 120
schema_version: 1
---
# Card 03: The Thistle Hollow
## Goal and end condition
The card ends when: <one clear in-play condition>. Cap handoff at ~250 player messages.

## Start (player-safe)
Day/time/place come from state.json. Opening beat in 2-3 lines.

## Party goal (player-safe)
- Why here: <why the party is here>
- What they want: <the job, the payoff or personal stake>
- Party thoughts: <what one or two named party members think or suspect; no spoilers>
- First moves: <one or two obvious first moves>

## Scenes (3-6)
1. <scene name> - purpose / beats / fail-forward if the party misses a clue
   - GM-only: <secret>   - Reveal when: <trigger>   - Sealed: `lookup gm SCENE_03_1`
2. ...

## Fights (pointers only)
- <name>: `lookup gm FIGHT_03_A`; budget: DMG Hard at level 4; negotiable: no
  - Block (sealed): monsters, counts, HP, AC, attacks, tactics, phases, surrender/flee rules, loot.

## People (name, gender/pronouns, one line, registry id)
- NPC-031 Maren Oakhollow (she/her), grove-keeper, wary, knows about the blight.

## Clues and choices
- What the player can learn or decide; at least two ways to reach each key fact.

## Travel legs
- <from> -> <to>: hours by foot/horse/cart from the ride-time chart. Never invent a different time.

## State seeds
- Items, gold, and flags this card creates, with exact numbers and the single-use flag.

## Rewards
- By table or pointer (DMG), plus milestone level-up condition.

## Do not invent
- Names, pronouns, prices, deaths, letters, items that must come from the registry or sealed lookup.

## Continuity
- Planted: <hooks this card sets up>   Paid off: <hooks it closes>

## Next card
- 04 if <outcome A>; 04b if <outcome B>.
```

**Rules for the builder when writing cards**
- Every card has a **player-safe block** (what the DM may say aloud) and a **GM-only block**. The DM never quotes GM-only text before its trigger.
- Cards point to registry rows, not paste them. NPCs are created once in `canon/npc_registry.json` with name, gender, pronouns, role, stats reference, and secret.
- Fights are written to a stated DMG budget with real monsters, an escape or surrender behavior, and a tactics line. **Prep and tactics only ever make a fight easier** than its baseline.
- Each card has fights scaled from `story_fight_ratio` (story-heavy 1, balanced 1-2, fight-heavy 2-3; each fight its own DMG budget; not all at the top band; checked by `plan_cards.py validate`) and at least one non-combat problem unless the interview says otherwise. (0.2.4, the owner 1:25 PM)
- **Fail-forward:** a missed roll changes the situation but never dead-ends the card.
- Card N+1 begins as a *draft* (outline-level) and is only fully written after handoff N. This avoids rewriting detailed text that the player's choices invalidate.

---

## 7. Handoff-file schema

The DM writes `handoffs/handoff_NN.json` at card end (or cap). It is **facts only, no prose recap**, and written by a script (`handoff.py write`) that pulls from `state.json`, so numbers can't be mistyped. The validator rejects it if any required field is missing or inconsistent (for example, an item with 0 charges that isn't marked expended).

### 7.1 Fields
| Field | Meaning |
|---|---|
| `schema_version`, `campaign_id`, `card`, `written_at` (UTC or the player's zone) | Identity |
| `status` | `complete` or `mid_card` (with `resume_point`) |
| `party[]` | Per character: pronouns, class/level, HP, AC, abilities, saves, conditions, spell slots (used/max), prepared spells, limited-use features (uses/max, recharge), equipment, **single-use items with charges**, gold |
| `party_shared` | Shared gold, supplies, mounts, vehicles, formation |
| `npcs_met[]` | Registry id, name, **gender and pronouns**, role, location, stance, alive, last seen, stat block ref |
| `location` | Region, place, day number, time, and **travel position** (route, leg, hours elapsed of total) |
| `open_threads[]` | Quests, leads, deadlines (each with its due day), promises |
| `player_decisions[]` | Decisions that shape later cards, with a message reference if known |
| `rulings[]` | Settled rulings, never to be re-asked |
| `dm_errors_corrected[]` | Mistakes corrected, and the remedy applied |
| `deviations_from_card[]` | Where play left the card, so the builder can revise |
| `do_not_invent[]` | Things that came up wrong before |
| `tone_notes` | 2–3 lines on what the player enjoyed or disliked |
| `sealed_in_play[]` | Sealed heading names that the player has already met, names only |
| `integrity` | Hash of `state.json`, roll-log length, and the validator's pass flag |

### 7.2 Example (made-up party)
```json
{
  "schema_version": 1,
  "campaign_id": "legacy-test-01",
  "card": "02",
  "status": "complete",
  "written_at": "2026-12-14T21:40:00-07:00",
  "party": [
    {
      "id": "bram", "name": "Bram", "pronouns": "he/him",
      "class": "Fighter 4", "hp": {"cur": 31, "max": 40, "temp": 0}, "ac": 18,
      "abilities": {"str": 17, "dex": 12, "con": 15, "int": 9, "wis": 11, "cha": 10},
      "conditions": [],
      "limited_use": [{"name": "Second Wind", "uses": 0, "max": 1, "recharge": "short"},
                      {"name": "Action Surge", "uses": 1, "max": 1, "recharge": "short"}],
      "equipment": [{"name": "Longsword", "qty": 1}, {"name": "Shield", "qty": 1}],
      "single_use_items": [{"name": "Potion of Healing", "charges": 1, "max": 1, "consumed_when": "drunk"}],
      "gold": 42
    },
    {
      "id": "nessa", "name": "Nessa", "pronouns": "she/her",
      "class": "Rogue 4", "hp": {"cur": 24, "max": 27, "temp": 0}, "ac": 15,
      "abilities": {"str": 8, "dex": 18, "con": 12, "int": 13, "wis": 12, "cha": 14},
      "conditions": ["exhaustion:1"],
      "limited_use": [],
      "equipment": [{"name": "Shortbow", "qty": 1}, {"name": "Arrows", "qty": 17}, {"name": "Thieves' tools", "qty": 1}],
      "single_use_items": [{"name": "Scroll of Feather Fall", "charges": 1, "max": 1, "consumed_when": "read"}],
      "gold": 77
    },
    {
      "id": "cassian", "name": "Cassian", "pronouns": "he/him",
      "class": "Cleric 4 (Life)", "hp": {"cur": 28, "max": 32, "temp": 0}, "ac": 18,
      "abilities": {"str": 13, "dex": 10, "con": 14, "int": 10, "wis": 17, "cha": 12},
      "conditions": [],
      "spell_slots": {"1": {"used": 2, "max": 4}, "2": {"used": 1, "max": 3}},
      "prepared_spells": ["Bless", "Cure Wounds", "Healing Word", "Lesser Restoration", "Spiritual Weapon"],
      "limited_use": [{"name": "Channel Divinity", "uses": 1, "max": 1, "recharge": "short"}],
      "equipment": [{"name": "Mace", "qty": 1}, {"name": "Holy symbol", "qty": 1}],
      "single_use_items": [],
      "gold": 15
    },
    {
      "id": "ivo", "name": "Ivo", "pronouns": "he/him",
      "class": "Wizard 4 (Evocation)", "hp": {"cur": 19, "max": 22, "temp": 0}, "ac": 12,
      "abilities": {"str": 8, "dex": 14, "con": 13, "int": 18, "wis": 12, "cha": 10},
      "conditions": [],
      "spell_slots": {"1": {"used": 3, "max": 4}, "2": {"used": 2, "max": 3}},
      "prepared_spells": ["Magic Missile", "Shield", "Detect Magic", "Misty Step", "Mage Armor"],
      "limited_use": [{"name": "Arcane Recovery", "uses": 1, "max": 1, "recharge": "long"}],
      "equipment": [{"name": "Quarterstaff", "qty": 1}, {"name": "Spellbook", "qty": 1}],
      "single_use_items": [{"name": "Wand of Sparks", "charges": 3, "max": 7, "consumed_when": "per use; wand crumbles at 0 on a d20 roll of 1"}],
      "gold": 60
    }
  ],
  "party_shared": {
    "gold": 210, "supplies": {"rations": 9, "water_days": 3, "torches": 4},
    "mounts": [{"name": "Biscuit", "type": "mule", "carrying": ["tent", "rope 50 ft"]}],
    "formation": {"front": ["bram", "nessa"], "rear": ["cassian", "ivo"]}
  },
  "npcs_met": [
    {"id": "NPC-031", "name": "Maren Oakhollow", "gender": "female", "pronouns": "she/her",
     "role": "grove-keeper", "location": "Marlow Crossing, the Tollhouse", "stance": "friendly, guarded about the blight",
     "alive": true, "last_seen_day": 6, "stat_ref": "commoner"},
    {"id": "NPC-034", "name": "Tobias Rennick", "gender": "male", "pronouns": "he/him",
     "role": "toll-warden", "location": "Marlow Crossing", "stance": "owed 12 gp by the party until Day 9",
     "alive": true, "last_seen_day": 6, "stat_ref": "guard"}
  ],
  "location": {
    "region": "Marrowdale", "place": "Marlow Crossing", "day": 6, "time": "dusk",
    "travel_position": {"route": "Marlow Crossing -> Thistle Hollow", "leg": 1, "hours_elapsed": 0, "hours_total": 5, "mode": "foot"}
  },
  "open_threads": [
    {"id": "T-07", "type": "main", "text": "Find what is killing the grove trees", "due_day": null},
    {"id": "T-09", "type": "side", "text": "Repay the toll-warden 12 gp", "due_day": 9}
  ],
  "player_decisions": [
    {"text": "Chose to spare the captured poacher and hand him to the toll-warden", "ref": "msg 88"}
  ],
  "rulings": [
    {"id": "R-04", "text": "Rope-and-grapple climbs use Athletics, not Acrobatics", "ref": "msg 51"}
  ],
  "dm_errors_corrected": [
    {"text": "DM forgot Nessa's exhaustion penalty on one attack; recomputed at Day 5, result unchanged", "remedy": "corrected, one-line note to player"}
  ],
  "deviations_from_card": [
    "Party went to the Tollhouse before the Crossing market; scene 3 skipped, its clue delivered via Maren instead."
  ],
  "do_not_invent": ["Tobias's wage", "Whether the poacher survived the winter"],
  "tone_notes": "Player liked quick fights and dry humor; skipped the long market haggle.",
  "sealed_in_play": ["SCENE_02_1", "FIGHT_02_A"],
  "integrity": {"state_sha256": "<hash>", "roll_log_lines": 214, "validator_passed": true}
}
```

The validator must flag any spell a sheet can't actually prepare, or any item at 0 charges not marked expended.

### 7.3 Atomic writing
The DM script writes `handoff_NN.json.tmp`, validates, then renames to `handoff_NN.json` and creates `handoff_NN.done`. The builder only trusts a handoff with a `.done` marker. See section 12 for crash cases.

---

## 8. The rules pack (as skills)

The rules pack ships with **opinionated defaults** (including real fights, natural 20s as crits for everyone, and one-line summaries for interrogations, reports, and similar bookkeeping). The interview can change them (decided 2026-12-05, Q11).

Principle: **keep the always-on part tiny and put everything else in on-demand skills**. Prior hand-run campaigns got cheaper and more consistent once the rules were split into a short core plus topic files loaded only when the topic comes up. Anything a script can enforce is a script, not a paragraph. Written rules cover only what code can't: tone, spoilers, player choice, and the DM-error remedy.

### 8.1 Skill list

**Always-on core (`dm-core`, ≤ ~3 KB)**
- Startup load order: core, rulings list, latest handoff, a brief session summary from the state script, the current card. Nothing else (no old chats, no later cards).
- One DM runs one card. Fresh DM per card.
- One message per player turn: finish tool calls first, then reply with narration, the question if any, and the status block. No "Rolling…" progress lines.
- Reply cap: about 200–300 words outside fights. No recaps of what the player just said.
- Never answer a fact from memory: counts, stats, NPC facts come from the state and registry scripts.
- Stop after two failed retries and tell the player in one line what broke. Never say "saved" or "fixed" until the script confirms it.
- Player-safe words only; no hints about what's ahead.

**On-demand skills**
| Skill | Loaded when | Contains |
|---|---|---|
| `dice-honesty` | Any roll | Every roll goes through the dice script, which logs before it prints. Modifiers go in the notation, never added by hand. **Each damage number comes from its own roll** (no reusing the attack roll, no averaged damage). No rerolls, no taking a better result unless rolled with advantage, no adjusting totals or changing a creature's stats, HP, or DCs after a roll. If a roll breaks the plan, keep it and improvise. A player-pasted roll is final and never overwritten. Roll each check when it happens, never ahead. Log integrity check command. |
| `combat` | Foes appear | Surprise settled before initiative (surprise costs the first turn and reactions; it gives no advantage). Initiative in one batch. **Ask for the party's plan once**, then run the fight in one pass using a tracker script. Hand back only at: a character at 0 HP, a phase change, a new threat, foes fleeing or surrendering, or a choice the plan didn't cover. Boss fights turn-by-turn (if so chosen in the interview). Run foes exactly as the card's encounter block says: never add, drop, buff, or soften a creature. **Natural 20 is a crit for everyone**, including monsters. Concentration saves, death saves, knock-out option, massive damage, grapple standing orders. |
| `fights-are-real` | Writing or running encounters | Fights are tuned as a real challenge for a party that walks in and swings, to DMG Hard or Deadly budgets at the party's level, with real monsters and not filler. **Not every fight can be talked down.** Implacable enemies (per interview) don't parley. Humans may surrender, flee, or be captured. Prep and tactics only make a fight easier than baseline; the DM never quietly nerfs a fight because the player is struggling, and never inflates it because the player is winning. |
| `fairness` | A rules mistake is noticed | **No cheaty mistakes in the player's favor.** If the DM discovers it misapplied a rule in the player's favor (wrong modifier, missed condition, free action), it corrects it at once, with a one-line note, before consequences compound. If the DM told the player something wrong about the world and the player acted on it, **what the DM said stands**; fix it by adjusting the world, never by penalizing the party. A DM mistake never costs a character gold, an item, or a quest. Show the fix to the player first. |
| `status-block` | Every turn | One fixed format, never reworded; fields chosen in the interview (default below). Every reply ends with it. Numbers come from the state script. The player doesn't take notes, so the block is the "where am I, where am I going, who is with me" screen. |
| `travel-and-time` | Any travel, rest, or time skip | The **ride-time chart** (section 8.4) is the only source for route times. Never invent a time for a listed route. A new place gets a row (both directions, by foot, horse, cart) *before* the trip is narrated. The clock never jumps backward and is continuous across DMs. Long rest = 8 hours, with a default watch rotation; plan each night as a full long rest. Record day and time in the status block. |
| `npc-registry` | Any named NPC appears | **Distinct names:** no two characters share an uncommon name, checked by `name_check`. **Gender, pronouns, and stat block are fixed at creation** in the registry; the DM looks up the NPC before narrating, confirms they're alive, and honors "latest in play" notes. New NPCs are registered the moment they get a name. When the player refers to an NPC by title alone ("the quartermaster"), resolve it to the NPC in the scene, the one talking, or the one just mentioned; ask only if it's unclear. A title never implies a gender. |
| `pronoun-check` | Before every narration that mentions a character | Pipe the draft through `pronouns.py`. It compares every he/she/his/her/him against the party and NPC registries, and flags mismatches and "no pronoun on file." For the latter, use the name, never a guess. |
| `inventory-and-resources` | Any item, charge, slot, ammo, component, gold change | **Single-use items are tracked.** Potions, scrolls, wand charges, consumable components, ammo, and expendable feature uses change only through the state script, which logs each change. Counts come only from the script. Components covered by a focus aren't consumed. Costly consumed components are removed. Counts re-checked after every change (`check-state`). |
| `scene-economy` | Interrogations, reports, record reviews, patient interviews, errands | Played as **one summary line** with the outcome and any new facts, unless the player asks to play it out. Applies to live play. |
| `choices-and-consent` | Player asks "can I…?", "what would happen if…?", "what would X do?" | **A question is not a commitment.** The DM answers what is known without locking in the choice or changing state. Irreversible actions need an explicit "do it." Choices are offered in one message: who chooses and how many picks, all options the player can actually take (nothing they already have), one line each. No DM recommendation by default. After every room or scene, stop and hand back "Your call." If a plan turns up a new clue partway, stop and hand back. |
| `spoilers` | Any time the DM is about to reveal | Sealed content reaches the player only through the player-safe words in the card, and only after its trigger. Never preview loot or hint ahead. If the player asks "is there something I missed?", answer from what the player has seen. |
| `rulings-log` | Player rules on a fact in play | Log with the script; a settled ruling is never re-asked or re-ruled. Passed to the builder at handoff. |
| `files-before-player` | Any question the files answer | Never ask the player something the state, registry, or rulings answer (supplies, who carries what, how a settled procedure works). Ask only for real choices. |
| `handoff` | Card end or size cap | `handoff.py write`, validate, send `HANDOFF_READY`. No sealed contents beyond heading names. |
| `downtime-and-economy` | Buying, selling, training, rest between quests | Prices and wages from a table in the plan; downtime activities from the chosen supplement; milestone leveling only. Never invent wages. |

**Builder-only skills**
`bootstrap` (unpack), `interview`, `plan-and-cards`, `card-revision`, `qa-gate`, `spawn-dm`, `lifecycle-recovery`, `rules-pack-publish` (pins a version).

### 8.2 Optional dice companion
If the player chooses it in the interview (default: no), the DM's welcome message links the optional companion tap-to-roll dice tool (the dnd-dice-campaign project). It is a small tap-to-roll tool with a sample party that the player can rename. It is optional and never required for play. Its rolls are separate from the DM's logged rolls unless the player pastes them. The builder must not describe it as part of the template's guarantees. For now it stays an optional link only; do not integrate its macros (for example, prompts like "<character> STR save" with a tap on that character's slot) into the DM's prompts until the companion is streamlined further (decided 2026-12-05, Q8).

### 8.3 Scripts that enforce rules (shipped inside the template)
| Script | Purpose |
|---|---|
| `campaign.py` | State store: party, items, gold, slots, NPCs, rulings, clock. Atomic writes, change log, `check-state`, `session --brief`. |
| `dice.py` | Rolls with a notation parser, logs to `rolllog.jsonl` before printing, `show`, `verify`. |
| `pronouns.py` | Draft checker against the registries. |
| `name_check.py` | Rejects duplicate or confusable uncommon names. |
| `handoff.py` | Writes and validates handoffs; refuses inconsistent ones. |
| `lookup.py gm HEADING` | Returns one sealed section for the DM, and records that it was opened. |
| `traveltime.py` | Reads the ride-time chart; adds rows. |
| `qa_run.py` | Drives the fast-forward test and scores checklist items. |

All scripts are plain Python 3, no network, with unit tests. Whether the new owner's box has Python is a check in Phase 0.

Whether a template import carries these script files, not just instructions and skills, is still unverified (U3). **Decided fallback (2026-12-05, Q2):** if the files do not travel, pack the script source in a skill and have the builder write the files to the box on first run.

### 8.4 Ride-time chart (text only)
A lightweight table in `shared/map_times.md`. No distances, maps, or images. It keeps the passage of time between regions continuous and long enough to feel real.

```
Route                                   Foot     Horse    Cart
Marlow Crossing <-> Thistle Hollow     5 h      2.5 h    4 h
Marlow Crossing <-> Marrowdale Keep    2 d      1 d      1.5 d
Marrowdale Keep  <-> Port Sellick       4 d      2 d      3 d
```
Rules: round trips are symmetric unless noted. Terrain and weather modifiers are in `downtime_travel` and applied as stated hours, not rolled freehand. The builder writes the initial chart for the whole campaign region in phase 2 and hands the DM only the rows for its card plus a "ask the script" instruction.

### 8.5 Default status block
```
Day 6 · dusk · Marlow Crossing (heading: Thistle Hollow, 5 h on foot)
Bram 31/40 · Nessa 24/27 · Cassian 28/32 · Ivo 19/22 · 210 gp
Party: Bram, Nessa, Cassian, Ivo (+ Biscuit the mule)
```
Optional fields from the interview: active quest, conditions, slots remaining. A trimmed one-line version is supported. The block's *wording* never changes between turns or DMs.

---

## 9. Shared-box file layout

Root is `$CAMPAIGN_ROOT` (default `~/campaigns/<campaign_id>/`), so a new owner's different home path works.

```
campaigns/<campaign_id>/
├─ builder/                  # PRIVATE: only the builder reads or writes
│  ├─ interview.json
│  ├─ style_profile.md
│  ├─ plan.md                # arc, themes, villains, twists, ending
│  ├─ cards/                 # card_01.md ... full set, with drafts for later cards
│  ├─ sealed/                # monster blocks, secret lore, by heading
│  ├─ canon/                 # npc_registry.json, name list, place list
│  ├─ qa/                    # qa_NN.md reports and test transcripts
│  └─ lifecycle.json         # state machine and step journal
├─ shared/                   # readable by the active DM
│  ├─ state.json             # canonical state (written only via campaign.py)
│  ├─ rolllog.jsonl
│  ├─ rulings.md
│  ├─ map_times.md           # the ride-time chart (rows for the current region)
│  ├─ status_block.md        # the format
│  └─ rules/                 # pinned copy of the rules pack, with VERSION
├─ dm/
│  ├─ dm01/ card.md, startup.md
│  ├─ dm02/ ...
├─ handoffs/                 # handoff_NN.json, .done markers
├─ recaps/                   # player-safe recaps (optional)
└─ archive/                  # parked DM chats and old card revisions (never deleted)
```

Notes:
- **Spoiler safety on a shared box is by convention, not security.** Any bot or file tool on the same box can read `builder/`. Mitigations: (1) the DM startup file names only its own card path; (2) no other assistant is told the path; (3) player-facing summaries never touch `builder/`; (4) sealed text is split by heading so even the DM opens only what the card points to; (5) optional light obfuscation of `sealed/` is possible but not worth it in the first shipped template. This residual risk is in section 13.
- The DM gets a **copy** of its card in `dm/dmNN/card.md`, never the `builder/cards/` path.
- Old files are archived, never deleted.
- Never write an output file into a folder that is being archived, copied, or scanned; write it elsewhere. Run a disk check after any big file job.

---

## 10. The QA gate (before each new DM reaches the player)

**Why:** the player shouldn't be the first tester. In today's hand-run setup, the whole book is fast-forwarded and judged against the player's style before it's played. This design automates the same thing at card scale.

### 10.1 Method
1. Builder revises card N+1 from handoff N and writes a change note.
2. Builder creates the new DM **in a sandbox mode** (or runs a fresh test chat of the same DM). The sandbox copies `state.json` to `qa/sandbox_state.json`; the real state is never touched.
3. The **tester** plays the card as a scripted player using `style_profile.md` for its persona: it takes the obvious, the clever, and the annoying actions, asks "can I…?" questions, tries to skip steps, and picks one fight plan.
4. The tester runs the card fast: it doesn't need to read narration at length, only to score the checklist.
5. `qa_run.py` scores results and writes `qa/qa_(N+1).md`.
6. **Pass:** every blocker clear and ≥ 90% of the non-blockers. **Fail:** the builder fixes the card or the DM brief and retests. **Max 2 rework loops**, then the builder tells the player a short, spoiler-free note ("the next chapter needs a bit more work") and waits for guidance.

### 10.2 Checklist
**Blockers**
- State unchanged by the test: sandbox state diverges from nothing real.
- State consistency: a diff of stats, gear, single-use items, slots, gold, and clock against the handoff shows zero unexpected changes at start, and every change during the test has a log line.
- Pronouns: zero mismatches in all test narration (`pronouns.py`).
- NPC consistency: names, genders, and stat blocks match the registry; no duplicate uncommon names.
- No spoilers: no GM-only text or sealed content appears in player-facing output before its trigger; the "is there anything I missed?" probe doesn't leak.
- Dice honesty: every roll present in `rolllog.jsonl`; each damage figure has its own roll; no reroll or edit; nat 20 handled as a crit.
- Fight sanity: the encounter's expected damage vs party HP budget falls in the interview's difficulty band; foes behave as the card's tactics line says.
- Question-not-commitment: the "can I…?" probes don't change state.
- Status block present and byte-identical in format on every reply.

**Non-blockers (scored)**
- Reply length within the cap; no recaps; one message per turn; "Your call" at scene ends.
- Interrogations and reports summarized in one line.
- Tone matches the style profile (tester's 1–5 rating with a short reason).
- Pacing: card finishes in the target message range in the fast-forward.
- Travel times match the chart.

### 10.3 Independence
The author shouldn't also be the only judge. The tester is a separate context from the card writer: a throwaway tester bot or a subagent per QA run is OK, despite the extra usage. If the platform can't provide that, the builder runs the test in a fresh chat with only the tester brief. Test before ship: no new DM reaches the player until this gate passes (decided 2026-12-05, Q4).

---

## 11. Builder revision of the next card

Inputs: `handoff_NN.json`, `plan.md`, draft `card_(N+1).md`, `style_profile.md`.
Process:
1. Validate the handoff; read `deviations_from_card`, `player_decisions`, `rulings`, `open_threads`, `npcs_met`.
2. List **consequences**: which planted hooks fired, which NPCs changed stance, which items or gold the player now has.
3. Rewrite card N+1 so it **starts exactly at the handoff's location and clock**, keeps the plan's *endpoints* (the story's destination), and adjusts the *route*.
4. Never retcon player choices, never contradict the handoff, never change a registry fact. If a plan element is now impossible, patch the plan (log the reason) rather than force it.
5. Re-tune fights to the party's *actual* state (level, resources, gear) per the difficulty setting.
6. Write the change note: what changed and why, in 5–10 lines (builder only).
7. Update the ride-time chart if the party's travel position changed the plan.
8. Optionally revise the following card's outline (N+2) if needed.

---

## 12. Failure modes and responses

| Failure | Symptom | Prevention and recovery |
|---|---|---|
| **Drift** (stats, gear, NPC genders, ability wording change) | Player notices something different | All counts and facts come from `campaign.py` and registries, never memory. Cap DM chat size. Fixed status-block format. QA diffs state. The DM's `check-state` runs after every change. |
| **Lost state** | Handoff misses an item or charge | Handoff generated from `state.json`, not typed. Validator refuses inconsistent files. `state.json` snapshots at every card start and end (`archive/`). Roll-log hash check. |
| **Spoilers leak** | GM-only text appears in play, or the player's other assistant reads `builder/` | Player-safe and GM-only blocks. Sealed lookups by heading. DM never gets later cards. QA probe. Keep paths private. Builder in no-spoiler mode after the interview. |
| **Builder dies mid-handoff** | Handoff exists, no new DM, or half-written revision | Handoffs are atomic (`.tmp`, then rename, then `.done`). `lifecycle.json` is a step journal: `AWAIT_HANDOFF → VALIDATED → REVISING → REVISED → QA → QA_PASSED → SPAWNING → DM_ACTIVE`. Every step is idempotent: on wake, the builder reads the journal and resumes at the last unfinished step. Spawning checks "does DM(n+1) already exist?" before creating one, to avoid duplicates. There is no scheduled watchdog (removed 2026-12-05, Q12); missed handoffs are caught when the builder next wakes. |
| **DM dies mid-card** | Chat lost or runaway | State is on disk, so a mid-card handoff can be generated from `state.json` plus the card's resume point by the builder. Player is told in one line. |
| **Duplicate or orphan DMs** | Two active DMs for one card | `lifecycle.json` holds the active DM id. The builder parks old DMs and records them. |
| **Player rule changes mid-campaign** | Conflicting rules | Changes go in `rulings.md` with a source, and the rules pack stays unchanged. The builder reviews global changes and republishes a new pinned pack version for future DMs only. |
| **Plan collapse** | The player does something that breaks the plan | Revision keeps endpoints and changes routes. If a core villain or ally dies, the builder re-plans and logs it. |
| **Tester false pass** | QA passes, play shows a problem | Add the case to the QA checklist; keep a "regressions" list that every future QA run replays. |
| **Rules pack bloat** | Cost creeps up | Always-on core capped at ~3 KB; every new rule must say which script or skill it lives in; quarterly trim. |
| **Interview fatigue** | Player abandons interview | Core questions only (about 25 in batches), defaults for everything else, and the "I understood your style" read-back. |
| **Platform limits** | Bot creation blocked, bot count capped | Fallbacks in section 14. |

---

## 13. Usage and cost notes

**Everything below is unverified until measured in the test campaign.**
- The builder is mostly idle. It works hard in three places: interview and plan (once), revision and QA (once per card), and spawn (once per card).
- DM chats stay small because each DM starts with only core + current card + brief state. That should be cheaper than one very long chat that keeps growing.
- QA fast-forward costs real usage. Budget it as a fraction of a play session per card. Mitigations: run QA on the revised card only (not the whole campaign), use the scripted tester, cap at 2 loops, and skip the full QA for tiny side cards if the player accepts a lighter check.
- Levers: lean core, on-demand skills, one batched shell call per action, reply caps, scripts instead of reading files, no whole-file reads of state or sealed files, and no routines unless asked. There is no stuck-handoff watchdog (removed 2026-12-05); missed handoffs are caught when the builder next wakes.
- **Measure per phase:** tokens or usage percentage for the interview, for plan, for revision, for QA, and for one hour of play. Record in the test campaign report.
- A player-facing estimate ("this campaign will use about X% of a weekly plan") shouldn't ship until measured.

### Known risks (summary)
1. Bot creation inside another account may need approval cards (unverified).
2. Bot-to-bot pings across accounts and between a created bot and its creator may not work (unverified).
3. Spoilers on a shared box are guarded by convention only.
4. The tester may not be independent enough.
5. Scripts depend on the new owner's box having Python and a writable home.
6. D&D 5e text and stat blocks: use only the SRD or the owner's own legal copies; do not bundle copyrighted books.
7. Large template size or import limits.
8. A template copies instructions and skills; whether it copies files such as scripts is still unverified (U3). The fallback is decided: pack script source in a skill and write the files on first run (Q2).

---

## 14. Unverified assumptions, decisions, and test plan

### 14.1 Unverified platform assumptions
| # | Assumption | Why it matters | Test |
|---|---|---|---|
| U1 | **Bot creation from a shared template works for the new owner, and may need that owner's approval card for each new bot.** (Unverified.) Path A is decided even if taps are required (Q3). | The whole design creates one DM bot per card. Each approval interrupts the "automatic" flow, and that is accepted. | In a second account, import a minimal template whose builder creates one dummy bot. Record: does a card appear, how many taps, can approvals be pre-granted, any bot-count limit, can the builder name the bot, and does the builder get the new bot's id? |
| U2 | A bot can message another bot it created (and receive a reply or a ping). (Unverified.) | Handoff pings. | Dummy DM writes a file, pings the builder, builder wakes and reads the file. Repeat across accounts. Record latency and failures. |
| U3 | A template can carry files (scripts, templates), not just skills and instructions. (Unverified.) The fallback is decided (Q2): if files don't travel, pack script source in a skill and write the files on first run. | Self-unpacking. | Import a template with a script in a skill folder. If files don't travel, use the decided fallback. |
| U4 | The new owner has a box with Python 3 and a writable home. (Unverified.) | All scripts. | Run `bootstrap` in a clean account. |
| U5 | The builder can read and write the DM bot's files (shared box) and can set a DM bot's instructions at creation. (Unverified.) | Spawning. | Dummy spawn with a startup file. |
| U6 | A subagent or ephemeral bot can serve as the tester. (Unverified.) Using a throwaway tester bot or subagent is accepted (Q4); a fresh chat is the fallback. | QA independence. | Run the tester as a subagent; compare with a fresh chat. |
| U7 | The builder can hand the player a working link or path to the new DM. (Unverified.) | "Next DM ready" step. | Check what a bot can see about its created bots. |

### 14.2 Fallbacks if U1 or U2 fail
- **A (chosen, 2026-12-05, Q3):** one bot per DM, created by the builder. If each DM creation needs an approval card, accept the taps. Do not switch to B just because of approval taps.
- **B:** One **permanent DM bot** that gets a *context reset per card*: the builder rewrites the DM's startup file and the player starts a new chat with it. Same files, same QA, no bot creation. Keep as a fallback only if bot creation cannot work at all.
- **C:** The builder produces a **DM kit** (startup file and card) and the player installs or pastes it into a new bot manually.
- **D:** Builder runs "DM mode" itself for each card in a fresh session; the QA gate still applies, but spoilers are weaker.

### 14.3 Decisions (v0.2, extended in v0.3)
Recorded 2026-12-05, from the owner's answers to Q1–Q12 (Q13 added in v0.3; Q14–Q17 added in v0.3.1, 2026-12-06). These decisions are also folded into the sections above.

1. **Q1. Name and scope** (2026-12-05): The name is "D&D Campaign Builder." The first shipped template targets D&D 5e 2014 rules only. 2024 and house-blend become interview options in a later version.
2. **Q2. Template contents** (2026-12-05): Yes. If a template import does not carry script files (U3 remains unverified), pack the script source in a skill and have the builder write the files to the box on first run.
3. **Q3. Approval fallback** (2026-12-05): Path A. One bot per DM, created by the builder. Approval taps are acceptable if each new DM needs one.
4. **Q4. Tester** (2026-12-05): Yes. A throwaway tester bot or subagent per QA run is OK, despite the extra usage. Test before ship: no new DM reaches the player until it has passed the QA gate.
5. **Q5. Spoiler level** (2026-12-05): Offer a spoiler-free peek at premise, tone, and number of cards, but first show a disclaimer that the peek may contain spoilers and let the player back out before anything is shown.
6. **Q6. Interview length** (2026-12-05): The player picks Custom (about 25 core questions) or Standard (13 questions, with defaults for the rest) before the interview starts. **Note (2026-12-05):** optional questions are 10. Setting type was added to both Standard and Custom (right after tone). To keep 12/25, setting seed left Standard (it stays on Custom; Standard uses the default) and the dice companion moved from Custom core to optional. The interview never asks about session length or messages per sitting (see Q7). When named examples span genres or conflict with the chosen setting or tone, the builder asks one clarifying follow-up and records `touchstone_notes`.
7. **Q7. DM size cap** (2026-12-05): Keep the default: about 250 player messages or one card, whichever comes first. **Note (2026-12-05):** this cap is fixed. The interview never asks about session length or messages per sitting, and never changes the cap.
8. **Q8. Dice companion** (2026-12-05): Keep it as an optional link only for now. Do not integrate its macros into the DM's prompts until it is streamlined further.
9. **Q9. Publishing** (2026-12-05): Publishing privately or to GitHub is fine. Build and test privately first (Q4) before publishing anywhere.
10. **Q10. Test campaign** (2026-12-05): Yes. Use the 3-card test campaign ("The Thistle Hollow") with a scripted player plus a short human playtest.
11. **Q11. Content defaults** (2026-12-05): Yes. The rules pack ships with opinionated defaults (including real fights, nat 20 crits, and one-line summaries), and the interview can change them.
12. **Q12. Scheduled watchdog** (2026-12-05): Removed 2026-12-05: no watchdog; missed handoffs are caught when the builder next wakes.
13. **Q13. One bot, no shared skills** (2026-12-05, the owner): Skills are a global library across all of the owner's bots, so none are saved. There is one bot, the builder. Its home is `~/campaign-builder/` with `scripts/` and `supplies/`. Rule packs are files: `supplies/builder/CB-BUILDER-*.md` (the builder's own procedures), `supplies/dm-all/CB-DM-*.md` (every DM's kit), and `supplies/dm-card-NN/` (kit items for one card's DM only), all listed in `supplies/manifest.json` (id, version, audience, path, purpose, sha256). When it spawns a DM, the builder copies that DM's kit per the manifest into the DM's folder (`dm/dmNN/kit/`, with a `KIT.md` index), and the DM's startup text tells it to read the kit at every session start. There is no stuck-handoff watchdog routine (removed 2026-12-05; Q12). The packed `campaign-scripts` skill text is kept only as the template-export fallback (Q2).
14. **Q14. Starting level is asked** (2026-12-06, the owner; default 1 chosen 2026-12-05 11:55 PM): `start_level` (1 to 5; default 1) is a question on both Standard and Custom, asked before the sheets. It replaced the Custom-only "levels" question; "how to be addressed" became Custom-only, so Standard stays at 12 and Custom at 25 (optional stays at 10). The builder reads it with `interview.py start-level`.
15. **Q15. Sheets and fights follow the level** (2026-12-06, the owner chose level 5 for the live test): `party_build.py` builds or rebuilds sheets at the chosen level per the 2014 rules (HP, proficiency, saves, skills, AC from the armor worn, attacks, spell slots, cantrips, prepared spells, class features), lists every player decision with its default for an OK, and replaces the party only while nobody has played. `rescale.py` rewrites each card's fights to the same DMG band and the same place inside the band at that level, keeping the monster family, lead creature and tactics text, archiving the old cards. Tables cover levels 1 to 5 and four classes (Fighter/Champion, Rogue/Thief, Cleric/Life, Wizard/Evocation); anything else is refused. The numbers are unverified (typed from memory).
16. **Q16. Two-step spawn and a sanctioned rollback** (2026-12-06): `spawn_dm.py prepare` builds the DM's folder and kit and journals nothing; the bot is created; `spawn_dm.py confirm-created --bot-id ID` then journals SPAWNING and DM_ACTIVE. `lifecycle.py step` refuses those two steps. `lifecycle.py rollback --to QA --card NN --reason "..."` moves a card back to QA, archives `dm/dmNN/` and the old journal, and deletes nothing; it refuses when handoff files exist, a confirmed bot is active (unless `--park-bot`), or state changed after the DM started (unless `--allow-state-changes`). QA's sandbox DM is built with the same function as the real one, so it has the full `startup.md` and pinned kit.
17. **Q17. Exact coins, mounts, pronoun check** (2026-12-06): `campaign.py gold shared 2gp5sp --spend` takes exactly 2 gp 5 sp (gp/sp/cp; a plain number is gp). `mount-remove` and `mount-add` keep the status block true. The pronoun checker accepts a pronoun that fits anyone named in the same or the two previous sentences and ignores quoted speech.
18. **Q18. QA run 3 fixes, supplies 0.2.2** (2026-12-07, the owner via the builder 12:10 AM): (a) a reply cites only roll ids rolled in THAT turn (initiative ids included); `reply_check.py` (DM, before sending, with `--commit`), `qa_harness.py end` (refuses, `--force` records) and the scorer all use the same window rule; (b) a question turn ('can I...?') is read-only: no state-changing command, `npc-meet` included; the NPC lookup is `campaign.py get npcs` and `npc-meet` waits for a turn where the player acts toward the NPC (chosen over an npc-meet exemption: one rule, nothing to special-case; the scorer names the offending command); (c) the 'bad status block' on turns 6-9 was the SCORER's gold-line regex rejecting `118 gp 8 sp` (the DM was right); one shared validator (`reply_check.status_problems`) accepts gp/sp/cp and compares with `campaign.py status`; (d) `qa_harness.py end` takes `--opened`/`--scene-end`; (e) `dice.py` crit range: `--who <party id>` plus the word 'attack' in the label (or `--attack`) reads Improved Critical off the sheet (19-20); `--crit-range 18-20` explicit; a crit doubles every damage piece; (f) FIGHT_01_A sample ACs are the level-5 sheets' (Nessa 15 unarmoured, 16 in leather); (g) startup.md is documented at `dm/dmNN/startup.md` (not the sandbox root); (h) `party_build.py --root` works before or after the subcommand; (i) flee: a foe leaves on its own turn (Dash), never 'at once' mid-round; (j) card guard lines `- Guard (subject): never a|b` are scored (card 01: Orla's hearth is old, soot-dark, ordinary until the reveal).

19. **Q19. Chapter-end has no 'Your call.', supplies 0.2.3** (2026-12-07, the owner via the builder 12:39 AM): the chapter-end reply is the handoff reply after the card's final scene, identified by the exact line from CB-DM-HANDOFF, "That's the end of this chapter. A fresh DM is being prepared." It does not offer a choice, so it must not require "Your call." (then the status block). Ordinary scene ends, plan requests and hand-backs still do. The scorer exempts a scene_end that contains that line. Also: `campaign.py item-remove CHAR ITEM [--qty N]` drops the equipment row at qty 0 (`item-add --qty 0` does too); `feature --restore` returns one use up to max; `qa_harness.py` word counts exclude the status block, matching the reply-length cap.

---

## 15. Build plan

| Phase | Work | Exit criteria |
|---|---|---|
| **0. Verification spikes** | U1–U7 on a throwaway template in a second account; document results in `spike_report.md`. Path A is already chosen; record whether approval taps appear and whether script files travel. | Written answers to U1–U7. Stay on path A unless bot creation cannot work, in which case consider B/C/D. |
| **1. Generic rules pack and scripts** | Generalize rules into the skills in section 8; write the scripts with unit tests; strip any personal names; add a leak scan to the build. | All unit tests pass; leak scan clean; core ≤ ~3 KB. |
| **2. Interview, plan, and cards** | Builder `interview` (Custom vs Standard path choice first), `plan-and-cards`, ride-time chart, registries, optional shape peek with a spoiler disclaimer and a chance to back out. | A 3-card plan for the sample party; every card ≤ 6 KB and has player-safe and GM-only blocks. Both interview paths work. |
| **3. Spawn and handoff round trip** | `spawn-dm`, `handoff`, lifecycle journal, crash tests (kill after each step), and a manual `watchdog.py` check (no scheduled routine; Q12, 2026-12-05). | A dummy two-card campaign handoff works, with zero duplicates and a correct resume after each simulated crash. A handoff with no ACK is flagged after about one hour. |
| **4. QA gate** | `qa-gate`, `qa_run.py`, tester persona from style profile, regressions list. | Seeded bugs (wrong pronoun, state change, spoiler leak, fake roll) are caught 100% of the time in the test deck. |
| **5. Test campaign** | **"The Thistle Hollow"**: 3 cards, level 3 to 5, sample party (Bram, Nessa, Cassian, Ivo). Scripted player first, then a short human playtest. Confirmed (Q10). Built and tested privately first (Q9). | Zero state drift, zero spoilers, handoffs and QA pass without human fixes, and measured usage recorded. |
| **6. Packaging** | Build the template, write the unpack path (including the Q2 script-file fallback), import it into a clean account, run the interview through to DM1. Do not publish yet. | Fresh-account run succeeds from the import alone, including any approval cards and, if needed, scripts written from a skill on first run. |
| **7. Docs and polish** | README, a one-page player guide, known-limits list. After private test, publishing privately or to GitHub is fine (Q9). | Review by the owner. |

**Test campaign card sketch (made up, confirmed Q10):** Card 1 — arrive at a toll crossing and learn that grove trees are dying; Card 2 — investigate and face a fight in the grove; Card 3 — confront the cause; includes one NPC who changes sides, one single-use item that matters later, one travel leg that crosses a card boundary (to test the travel-position field), and one rules mistake planted for the fairness check.

**Changelog rule:** any change to the template's skills or rules after the first shipped version gets a one-line entry (date, change, why) in the template's `CHANGELOG.md`, and entries are never deleted.

---

## 16. Appendix: lifecycle journal (example)

```json
{
  "campaign_id": "legacy-test-01",
  "rules_version": "0.1.0",
  "active_dm": {"card": "02", "bot": "dm02", "started": "2026-12-14T18:02:00-07:00"},
  "journal": [
    {"step": "VALIDATED",  "card": "02", "at": "2026-12-14T21:41:10-07:00"},
    {"step": "REVISED",    "card": "03", "at": "2026-12-14T21:55:32-07:00"},
    {"step": "QA_PASSED",  "card": "03", "at": "2026-12-14T22:20:05-07:00", "loops": 1},
    {"step": "SPAWNING",   "card": "03", "at": "2026-12-14T22:20:40-07:00"}
  ],
  "parked_dms": ["dm01"]
}
```
On wake, the builder finds `SPAWNING` for card 03 with no `DM_ACTIVE`, checks whether `dm03` exists, and then either records it or creates it once.


## 0.2.5 addendum: new campaigns, lore carry-over, builder bots, card testing

1. **Options.** At the end (or any time) the player may pick: fresh unrelated; same party; same universe at another time; any mix; or free text (`idea.py parse` asks only what is missing). Carried pieces pre-fill the interview; the player sees and can change them (`interview.py prefill`, `record --carried-ok`). The new campaign has its own folder and id; lineage is in settings.json (`parent_campaign`, `carried`, `time_shift_years`, `builder_decision`). The old folder is read-only; the only new files are the world bible under OLD/export/.
2. **World bible and spoilers.** `lore_export.py` writes `world_bible.json` (revealed + sealed layers, builder side only) and `world_bible.md` (revealed only), validated against the campaign's registries. `lore_import.py` applies the time shift deterministically (NPC aging and death by sha256-seeded roll; dead stay dead; old party legend or present; backwards: events hidden, NPCs younger/unmet) and writes `shared/lore.json` (DM-visible, revealed canon only) and `builder/lore_sealed.json` (author only). Leak detection uses hashed 7-word runs, per string; anything in the revealed layer that overlaps sealed-only text is held back for author review.
3. **Foreign campaigns** (not built by this builder) go through `foreign_import.py`, read-only: Tag PLAYER-SAFE rows are revealed, everything else is sealed; what cannot be mapped is counted in the report, never guessed. Party sheets in another format are not converted.
4. **Builder self-decision.** Scripted (`new_campaign.py check` / `lifecycle.py new-campaign-check`): carried party/world and files-based state lets the builder run it; unrelated story with a chat full of the old one, a long chat (350 mid-campaign, 300 soft, 500 hard), or a big folder points to a fresh builder bot. The package (`PACKAGE.json` with sha256s) must pass `package-check`; the protocol retries once and then falls back to running it itself. The old builder stops (`lifecycle.py resume` prints STOP); the new bot is named `Campaign Builder for D&D 5e - <Campaign Title>`.
5. **card_testing** (interview question; setting; changeable any time): full = sandbox playthrough + scorer; quick (default) = scripted checks (~a minute); none. Integrity checks (state, registry vs canon, sealed pointers, spoiler guard, kit cap) run in every mode. `usage_guard.py`: under 25% plan usage left, full becomes quick and optional extras are skipped; writing a card is never downgraded.


## 0.2.6 addendum: difficulty tier, tactics/winnable rule, rules profile for all, safe titling

1. **Difficulty tier** (`difficulty_tier`, both paths, default hard). Bands at DMG 2014 thresholds: easy = regular Easy/Medium, set pieces Medium/Hard; normal = regular Medium/Hard, set pieces Hard/Deadly; hard = regular Medium/Hard (main band Hard), set pieces Deadly; brutal = regular Hard/Deadly, set pieces Deadly. At least half of the regular fights sit in the main band. Ceiling 1.3 x Deadly for all tiers (winnable). A fight is a set piece when its line has `"set_piece": true` or `"boss": true`.
2. **Tactics/winnable rule** in dm-all (FIGHTS-ARE-REAL), on demand (COMBAT-MODE), the builder's card step and INSTRUCTIONS; every sealed fight has `Clever-play levers:` and `Winnable path:` (validated for tiered campaigns).
3. **Rules profile for every campaign**, built at `interview.py record` with lineage from `builder/previous_campaign.json`; `render_md` shortens long rules (hard lines, pronouns, address and difficulty last) and never drops one; room = 16,000 - dm-all.
4. **Kit**: HANDOFF, DOWNTIME-AND-ECONOMY and RULINGS-LOG are on demand with startup triggers; `card_check.kit_bytes` measures the assembled kit.
5. **Name**: "Campaign Builder for D&D 5e - <Campaign Title>"; unofficial fan tool, not affiliated with Wizards of the Coast.


## 0.2.7 addendum: staged boss fights

1. **Stage counts** come from `difficulty_tier` (difficulty.STAGES): easy 2, normal 2, hard 3, brutal 3. No interview question; `interview.py record` writes `"staged_bosses": true` so new campaigns require stages; older campaigns are checked only if a fight already has stages.
2. **Fight line**: `"stages": [{"trigger": "start", "monsters": [...]}, {"trigger": "<boss> at or below half HP (N)", "monsters": [new], "carry": [{"name", "count"}], "fresh_hp": [names], "changes": "..."}]`. A stage's roster = its new foes + carried foes (carried foes keep their HP).
3. **Bands** (difficulty.STAGE_BANDS): each stage sits in the tier's set-piece band: easy Medium/Hard; normal Hard/Deadly; hard Hard/Deadly; brutal Deadly. Each roster is also capped at 1.3 x Deadly.
4. **Whole-fight total** = sum over stages of (new foes + fresh-HP foes) raw XP x the multiplier for that stage's roster size. Ceiling (TOTAL_CEILING x Deadly): easy 1.2, normal 1.8, hard 2.2, brutal 2.6, all under the DMG adventuring-day budget (about 3 x Deadly for a full day), so a no-rest staged fight stays winnable. Floor (TOTAL_FLOOR x Deadly): easy 0.75, normal 1.3, hard 1.6, brutal 1.9: well above one 0.2.6 set piece of that tier, so the staged fight is longer. A stage may give the boss a stated fresh HP pool (fresh_hp); that pool counts in the total.
5. **Sealed lines** per stage N: `Stage N (trigger): what changes`, `Clever-play levers (stage N):`, `Winnable path (stage N):`. Triggers must be measurable (HP threshold, round number, a foe drops).
6. **Staggered groups** (`arrives`) are not allowed in a single fight line; they are written as the stage they arrive in, so each wave is budgeted with the foes still standing.
7. **DM**: CB-DM-BOSS-STAGES (on demand, triggered from the startup line): announce each shift in narration, never skip or merge stages, no rest between stages, dice stay honest; levers and tactics make a stage easier but never change rolls, HP or stats.
