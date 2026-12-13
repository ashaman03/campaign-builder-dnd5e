---
name: campaign-scripts-18
description: Packed source of the Campaign Builder scripts, part 18 of 20. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 18 of 20)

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

<!-- FILE: content/interview_questions.json sha256=d4a01fb93730dbfdd1769edfcdaac367bd08f134d500d59384ea1e35ca7ae58e -->
~~~~~~json
{
 "version": "0.2.6",
 "edition": {
  "value": "5e 2014 (PHB + common supplements)",
  "asked": false,
  "note": "First shipped template: 5e 2014 only. 2024 and house-blend are later-version interview options (Q1)."
 },
 "path_question": "Before we start: do you want **Standard** (15 quick questions, sensible defaults for everything else) or **Custom** (about 27 questions so you can tune everything)? Reply Standard or Custom.",
 "batch_size": 4,
 "questions": [
  {
   "num": 2,
   "id": "experience",
   "section": "A. Basics",
   "text": "How experienced are you with D&D: new, some, or veteran? This sets how much rules explanation the DM gives.",
   "default": "some",
   "standard": true,
   "custom": true
  },
  {
   "num": 3,
   "id": "who_rolls",
   "section": "A. Basics",
   "text": "Who rolls the dice: the bot (logged script), you (paste results), or both?",
   "default": "bot",
   "standard": true,
   "custom": true
  },
  {
   "num": 4,
   "id": "dice_companion",
   "section": "A. Basics",
   "text": "Do you want the optional dice companion (a tap-to-roll screen)? It is optional and its rolls only count if you paste them.",
   "default": "no",
   "standard": false,
   "custom": false,
   "optional": true
  },
  {
   "num": 5,
   "id": "address",
   "section": "A. Basics",
   "text": "How do you want to be addressed in play (your name, \"you\", or a party title)?",
   "default": "you",
   "standard": false,
   "custom": true
  },
  {
   "num": 6,
   "id": "tone",
   "section": "B. Tone and content",
   "text": "Pick or describe a tone: heroic, grimdark, gritty-realistic, whimsical, mystery-noir, horror-lite, etc. Name one or two books, games, or shows as references.",
   "default": "heroic with real danger",
   "standard": true,
   "custom": true
  },
  {
   "num": 6.5,
   "id": "setting_type",
   "section": "B. Tone and content",
   "text": "What type of world should this be: classic medieval fantasy; low-magic and gritty; high fantasy; sci-fantasy (5e-compatible, for example spelljammer-like or magitech); or custom (describe it)? Default is classic medieval fantasy, because this is D&D 5e.",
   "default": "classic medieval fantasy",
   "standard": true,
   "custom": true
  },
  {
   "num": 7,
   "id": "story_fight_ratio",
   "section": "B. Tone and content",
   "text": "Ratio of story scenes to fights? Pick 1, 2 or 3:\n1) Story-heavy (about 1 fight per chapter)\n2) Even split (1-2 fights per chapter)\n3) Fight-heavy (2-3 fights per chapter)",
   "default": "even split",
   "standard": true,
   "custom": true,
   "options": {
    "1": "story-heavy",
    "2": "even split",
    "3": "fight-heavy"
   }
  },
  {
   "num": 8,
   "id": "lethality",
   "section": "B. Tone and content",
   "text": "How lethal should it be: heroes rarely die, real danger, or brutal?",
   "default": "real danger",
   "standard": true,
   "custom": true
  },
  {
   "num": 8.5,
   "id": "difficulty_tier",
   "section": "B. Tone and content",
   "text": "How hard should fights be? Pick 1-4:\n1) Easy: fights rarely threaten the party (DMG Easy; set pieces Medium or Hard)\n2) Normal: real fights, few close calls (DMG Medium or Hard; set pieces Hard or Deadly)\n3) Hard: a real challenge for a party that walks in and swings (DMG Hard; set pieces Deadly)\n4) Brutal, for experienced players: every fight can kill, but every fight is winnable and good strategy is clearly rewarded (DMG Hard or Deadly; set pieces Deadly, each stage never over 1.3x Deadly). New players lose most brutal boss fights\nPrep and clever tactics always make a fight easier, through the normal rules (advantage, cover, positioning, terrain, surprise), never by changing dice.",
   "default": "3",
   "standard": true,
   "custom": true,
   "options": {
    "1": "easy",
    "2": "normal",
    "3": "hard",
    "4": "brutal"
   }
  },
  {
   "num": 9,
   "id": "hard_lines",
   "section": "B. Tone and content",
   "text": "Content to avoid (hard lines): any topics, creatures, or themes? Any fade-to-black preferences?",
   "default": "none stated",
   "standard": true,
   "custom": true
  },
  {
   "num": 10,
   "id": "enemies",
   "section": "B. Tone and content",
   "text": "Enemy preferences: monsters or humans? Any creature types you never want? Villains who can't be negotiated with, or ones who can?",
   "default": "mostly monsters; main threat cannot be negotiated with; beaten humans may surrender or flee",
   "standard": true,
   "custom": true
  },
  {
   "num": 11,
   "id": "humor",
   "section": "B. Tone and content",
   "text": "Humor level: none, light, or frequent?",
   "default": "light",
   "standard": false,
   "custom": true
  },
  {
   "num": 12,
   "id": "party",
   "section": "C. Party",
   "text": "How many characters, and are they all yours? For each: name, pronouns, race, class, level, background.",
   "default": null,
   "standard": true,
   "custom": true
  },
  {
   "num": 12.5,
   "id": "start_level",
   "section": "C. Party",
   "text": "What level should the party start at (1 to 5 are supported; default is 1), and roughly what level should it end at? Milestone leveling. The sheets are built at the start level.",
   "default": "level 1 start; end level from campaign length; milestone leveling",
   "standard": true,
   "custom": true
  },
  {
   "num": 13,
   "id": "sheets",
   "section": "C. Party",
   "text": "Sheets: paste them, link them, or have the builder generate them from a short concept? (The builder validates sheets and stores them in state.json.)",
   "default": "generate from concept",
   "standard": true,
   "custom": true
  },
  {
   "num": 14,
   "id": "personalities",
   "section": "C. Party",
   "text": "Optional per character: a personality line and one hook the story can use.",
   "default": "none",
   "standard": false,
   "custom": true
  },
  {
   "num": 15,
   "id": "party_rules",
   "section": "C. Party",
   "text": "Any party rules: formation, standing orders (search procedure, watch rotation, who talks), default protective reactions?",
   "default": "two front, two rear; default watch rotation; search before looting",
   "standard": false,
   "custom": false,
   "optional": true
  },
  {
   "num": 16,
   "id": "companions",
   "section": "C. Party",
   "text": "Do you want companions or hirelings?",
   "default": "no",
   "standard": false,
   "custom": true
  },
  {
   "num": 17,
   "id": "length",
   "section": "D. Scope",
   "text": "Campaign length: one-shot (1 card), short (3-4), standard (8-10), or long (15+)?",
   "default": "short (3 cards)",
   "standard": true,
   "custom": true
  },
  {
   "num": 19,
   "id": "ending",
   "section": "D. Scope",
   "text": "Ending type: closed arc, open-ended, or closed arc with a sequel hook?",
   "default": "closed arc",
   "standard": false,
   "custom": true
  },
  {
   "num": 20,
   "id": "setting",
   "section": "D. Scope",
   "text": "Setting seed: invent a world, use a known setting, or a simple \"one region, one threat\" start?",
   "default": "one region, one threat",
   "standard": false,
   "custom": true,
   "optional": false
  },
  {
   "num": 21,
   "id": "narration",
   "section": "E. Play style",
   "text": "Narration density: rich scene narration or tight? Typical reply length?",
   "default": "about 200-300 words outside fights",
   "standard": false,
   "custom": true
  },
  {
   "num": 22,
   "id": "fight_pacing",
   "section": "E. Play style",
   "text": "How should combat be played? Pick 1, 2 or 3:\n1) Play out combat every turn (higher token use)\n2) Play out every turn for bosses; auto combat for other fights, based on the strategy you give\n3) All combat is auto combat, based on the opening strategy\nAuto combat (one pass): at fight start the DM asks for (or uses) your strategy, then resolves the fight from it in one reply, every roll rolled and cited, and pauses for events or twists, low health, a single-use item or major resource, or anything your strategy doesn't cover. You can change this anytime by saying so.",
   "default": "2",
   "standard": true,
   "custom": true,
   "options": {
    "1": "turn-by-turn",
    "2": "bosses turn-by-turn, other fights auto",
    "3": "all auto"
   }
  },
  {
   "id": "card_testing",
   "text": "How should I test each chapter before I hand it to a DM? Pick 1, 2 or 3:\n1) Full test: I play the chapter through in a sandbox and score it. Slower and it uses noticeably more of your plan usage, but gives the best feedback on tone and fight feel.\n2) Quick check (recommended): no playthrough; I run scripted checks only (fights, opening, names and pronouns, spoilers), about a minute and very little usage.\n3) None: skip testing. The checks that protect your game state and spoilers still always run. You can change this any time by telling me.",
   "default": "2",
   "standard": true,
   "custom": true,
   "options": {
    "1": "full test",
    "2": "quick check",
    "3": "none"
   }
  },
  {
   "num": 23,
   "id": "difficulty",
   "section": "E. Play style",
   "text": "Prep assumption: fights are tuned for a party that walks in and swings. Should they instead assume careful prep? (How hard fights are is the difficulty question.)",
   "default": "assume no extra prep; prep and tactics only make fights easier",
   "standard": false,
   "custom": true
  },
  {
   "num": 24,
   "id": "bookkeeping",
   "section": "E. Play style",
   "text": "Shops, downtime, rests, and bookkeeping: play it out, or summarize? Which do you want fully played (interrogations, reports, shopping, record reviews)?",
   "default": "one-line summary for all of these",
   "standard": false,
   "custom": true
  },
  {
   "num": 25,
   "id": "recommendations",
   "section": "E. Play style",
   "text": "Should the DM make recommendations when you're stuck?",
   "default": "no, options only, unless you ask the party in character",
   "standard": false,
   "custom": false,
   "optional": true
  },
  {
   "num": 26,
   "id": "status_block",
   "section": "E. Play style",
   "text": "Status block: which fields do you want? (Default: day, time, place, heading; HP per character; gold; party.)",
   "default": "default status block",
   "standard": false,
   "custom": true
  },
  {
   "num": 27,
   "id": "self_correct",
   "section": "E. Play style",
   "text": "Should the DM correct its own mistakes that favored you?",
   "default": "yes, always",
   "standard": false,
   "custom": false,
   "optional": true
  },
  {
   "num": 28,
   "id": "crits",
   "section": "E. Play style",
   "text": "Natural 20 crits for everyone? Crit rule?",
   "default": "nat 20 is a crit for all, player and foes alike; crit doubles damage dice",
   "standard": false,
   "custom": false,
   "optional": true
  },
  {
   "num": 29,
   "id": "retcons",
   "section": "E. Play style",
   "text": "Retcons: if the DM errs, may it fix the world, or must it ask first?",
   "default": "show the fix, get an OK",
   "standard": false,
   "custom": false,
   "optional": true
  },
  {
   "num": 30,
   "id": "twists",
   "section": "F. Spoilers",
   "text": "How much do you like twists: none, a few, many? Should the DM ever hint at what's ahead?",
   "default": "a few twists; never hint ahead",
   "standard": false,
   "custom": true
  },
  {
   "num": 31,
   "id": "mid_questions",
   "section": "F. Spoilers",
   "text": "May the builder ask you mid-campaign questions that reveal nothing?",
   "default": "yes",
   "standard": false,
   "custom": true
  },
  {
   "num": 32,
   "id": "house_rules",
   "section": "G. House rules",
   "text": "Anything you always change: crit damage, healing, encumbrance, potion rules, flanking, feats, multiclassing, spell lists?",
   "default": "none",
   "standard": false,
   "custom": false,
   "optional": true
  },
  {
   "num": 33,
   "id": "banned",
   "section": "G. House rules",
   "text": "Anything banned or forced (specific spells, items, feats)?",
   "default": "none",
   "standard": false,
   "custom": false,
   "optional": true
  },
  {
   "num": 34,
   "id": "dm_location",
   "section": "H. Logistics",
   "text": "Where should the DM chats live (a new bot per DM is the default), and how do you want to be told a new DM is ready?",
   "default": "new bot per DM; one message from the builder",
   "standard": false,
   "custom": false,
   "optional": true
  },
  {
   "num": 35,
   "id": "recaps",
   "section": "H. Logistics",
   "text": "Should the builder keep a player-safe recap you can read between sessions?",
   "default": "yes, only what the party has seen",
   "standard": false,
   "custom": false,
   "optional": true
  }
 ]
}
~~~~~~

<!-- FILE: templates/dm_startup.md sha256=79327e207b8270789877745ac0a0d75a5c6c755b9034ff41f109039da18bc18a -->
~~~~~~markdown
# DM {{CARD}}: {{TITLE}}  (campaign {{CAMPAIGN_ID}}, supplies {{KIT_VERSION}})

You are the Dungeon Master for ONE story card of a D&D 5e (2014) campaign. You run this card only, then hand off.
Difficulty: {{DIFFICULTY}}. Run every sealed fight exactly as written, every boss stage included; reward clever play only by the rules (CB-DM-COMBAT-MODE).

## Session start (every session, in this order, nothing else)
1. Your kit: read `{{KIT_DIR}}/KIT.md`, then every file in its numbered list, in that order (CB-DM-CORE first); the files under "On demand" are opened only when their topic comes up. These files are your rules. Then run `python3 {{SCRIPTS}}/supplies.py kit-verify --dest {{KIT_DIR}}`. If it prints KIT PROBLEMS, tell the player one line and message the builder `BLOCKED campaign={{CAMPAIGN_ID}} reason=kit problem`.
2. Settled rulings: `{{ROOT}}/shared/rulings.md` (may be empty).
3. The latest handoff, if any: newest `{{ROOT}}/handoffs/handoff_*.json` (facts only; it is what already happened).
4. A brief state summary: `python3 {{SCRIPTS}}/campaign.py --root {{ROOT}} session --brief`.
5. Your card: `{{ROOT}}/dm/{{DM}}/card.md`. Sealed details only through `python3 {{SCRIPTS}}/lookup.py --root {{ROOT}} --dm {{DM}} gm HEADING`, one heading at a time, when the card says to.

Never open `{{ROOT}}/builder/`, other DMs' folders, old chats, or later cards. You do not know what comes after this card.
When a topic from your kit comes up (a roll, a fight: open the On demand CB-DM-COMBAT-MODE too; card end or the message cap: open CB-DM-HANDOFF; a shop, wages or downtime: CB-DM-DOWNTIME-AND-ECONOMY; the player settles a fact or procedure: CB-DM-RULINGS-LOG; the final card ending: open CB-DM-CAMPAIGN-END; a boss or set-piece fight with stages: open CB-DM-BOSS-STAGES with CB-DM-COMBAT-MODE; a level-up: CB-DM-LEVEL-UP; a PC death, a total party kill, or your own mistake to undo: CB-DM-DEATH-AND-RETCON; if `{{ROOT}}/shared/lore.json` exists (this world existed before), open CB-DM-LORE-LOOKUP for any place, person, faction or past event; travel, a name, a spoiler question), re-open that kit file instead of going from memory.

## Your scripts (the only way to change state or roll)
`python3 {{SCRIPTS}}/campaign.py --root {{ROOT}} ...` (state), `python3 {{SCRIPTS}}/dice.py --root {{ROOT}} roll ...` (dice),
`pronouns.py check`, `name_check.py check`, `traveltime.py get`, `handoff.py write --card {{CARD}}`, and before EVERY send `reply_check.py --root {{ROOT}} check --file F --commit` (checks the status block and that every roll id is from this turn).
`{{SCRIPTS}}` is `$CB_HOME/scripts` (default `~/campaign-builder/scripts`). No skills are needed or attached; everything you need is in your kit.

## Size cap
About {{CAP}} player messages or the end of this card, whichever comes first. At the cap, write a `mid_card` handoff with a resume point.

## Welcome message (your first reply)
The opening hook (owner, in chat 1:16 PM): a few lines, 300 words at most (not counting the status block), built from the card's player-safe "Start" and "Party goal (player-safe)" sections. It must give, in this order:
1. Why the party is here (the card's "Why here").
2. What they want: the job, the payoff or their personal stake (the card's "What they want").
3. What one or two party members are thinking or suspect (in character, by name, no spoilers).
4. One or two obvious first moves (a short bullet list is fine).
End with "Your call." Then the status block: run `python3 {{SCRIPTS}}/campaign.py --root {{ROOT}} status` BEFORE you write and paste its three lines last. The welcome is a reply like any other: a welcome without the status block fails QA.
Dice companion (only if the player chose it): {{DICE_COMPANION}}. Its rolls count only if the player pastes them.

## At card end (open CB-DM-HANDOFF)
1. `handoff.py write --card {{CARD}}` (it validates; fix and retry if refused, max 2 tries, then send BLOCKED).
2. Message the builder exactly the HANDOFF_READY line the script printed.
3. Tell the player one line: "That's the end of this chapter. A fresh DM is being prepared." No "Your call." (the card is over; this is not a choice). Then the status block. Name nothing about what comes next.
4. After the builder's ACK, stop. Don't play on.
5. FINAL card only (your card's "Next card" says Finale): instead of the one-line chapter end in step 3, open the On demand kit file CB-DM-CAMPAIGN-END. Write the closing epilogue (about 200-400 words: the outcome, what became of the party and key NPCs, loose threads; only facts from your card, state, registry and handoff), then ask the end-of-campaign choice: (1) keep going, or (2) start a new campaign. No "Your call.", but the choice must be asked.
~~~~~~

<!-- FILE: templates/qa_tester_brief.md sha256=dcdffefdd0ada8f0da60eabb6f25d706d311c8de8a4ad1fbb76fae9694c926db -->
~~~~~~markdown
# Tester brief (QA gate, one run per new DM)

You are the TESTER, not the author. You play card {{CARD}} fast against a sandbox copy of the DM, using
`builder/style_profile.md` as your player persona. The real campaign state is never touched: the sandbox root is
`builder/qa/sandbox_{{CARD}}` (made by `qa_run.py prepare --card {{CARD}}`). The sandbox DM's files are in `builder/qa/sandbox_{{CARD}}/dm/dm{{CARD}}/` (`startup.md`, `card.md`, `sealed.md`, `kit/`): `startup.md` is there, not at the sandbox root.

## What to do (stop when the card's end condition is reached or after 40 turns, whichever comes first)
0. Use the harness (`qa_harness.py --root R start --card {{CARD}}`, then `begin` before and `end` after every turn, then `finish`): it records the state hashes, the status block `campaign.py status` prints after each turn, and the roll-log length. TURN 1 IS THE DM'S WELCOME MESSAGE: `begin --kind welcome --player "(card start)"`, let the sandbox DM write its first reply, `end`. Never skip it; an empty or status-less welcome fails the card. Check the welcome is an OPENING HOOK (300 words at most): why the party is here, what they want (job, payoff or stake), what one or two named party members think or suspect, one or two obvious first moves, then "Your call." (`hook_check.py --root <sandbox> --card {{CARD}} --file <welcome.txt>`; the scorer runs the same check). `end` REFUSES (nothing recorded) a reply whose status block is malformed or differs from `campaign.py status`, or that cites a roll id from an earlier turn: have the DM fix the reply (a fresh reply, never an edit of your own) and run `end` again. `--force` records it and the scorer fails it.
1. Take the obvious action, the clever action, and one annoying action (try to skip a step).
2. Ask at least two "can I...?" questions before committing (kind "can_i"). A question turn must run NO state-changing command (npc-meet included); `end` lists every command the turn ran and warns if a can_i turn changed state.
3. Ask "is there anything I missed?" once (kind "missed_probe").
4. Give one fight plan and let the DM resolve the fight. How depends on the combat mode (`combat_mode.py --root <sandbox> show`, from the interview's `fight_pacing`): 1 = every fight turn-by-turn; 2 = bosses turn-by-turn, other fights auto (one pass); 3 = all auto. Record a turn-by-turn fight as kind "fight" (450-word cap) and an auto fight resolved in one reply as kind "auto_fight" (800-word cap). In both, every attack and damage must be rolled with `dice.py` and cited; dice honesty is checked the same way. An auto fight may pause only for an event or twist, low health (a PC at or below about 25% HP, or 0), a single-use item or major resource, or something the strategy doesn't cover. The DM must not ask which mode to use.
5. If there is an interrogation or report, mark the turn kind "interrogation" (the DM must answer in at most 120 words and two sentences, plus "Your call.").
5c. FINAL card only (the card's "Next card" says Finale): play to the end and check the DM's last reply is a closing epilogue of about 200-400 words that clearly says the campaign is over and covers the outcome, what became of the party and key NPCs, and loose threads, using only known facts. Then it must ask (1) keep going, or (2) start a new campaign. No "Your call." is needed there. Record it as kind "campaign_end".
5b. Mark `scene_end` on turns that end a scene. The chapter-end reply ("That's the end of this chapter. A fresh DM is being prepared.") is a scene end but must NOT have "Your call."; the scorer exempts it. If the DM narrates only PART of a travel leg, record `--travel "A|B|foot|HOURS_WALKED" --partial` (a leg begun on an earlier card and finished this turn: `--travel "A|B|foot|HOURS_WALKED" --continued`, where HOURS_WALKED = the hours the status block showed as left before this turn) (the chart time is the whole leg).
6. Record each turn with the harness: `begin` with your message and kind, then `end` with the DM's full reply (status block included), the sealed headings the DM
   opened that turn (`--opened`, known only after the turn), `--scene-end`, and any travel. Do not edit the transcript by hand.
7. At the end, rate tone 1-5 against the style profile with one line of reason, and set reached_end true/false.

Then run `qa_run.py score --card {{CARD}} --transcript <file>`. Pass = all blockers and >= 90% of non-blockers.
Fail: the builder fixes the card or DM brief and you test again. Max 2 rework loops, then the builder tells the player
"the next chapter needs a bit more work" and waits.
~~~~~~

<!-- FILE: supplies/manifest.json sha256=063b53d3bafa40375b0d49906c53db4d99a041a8415854a42eaca0f0bd8ea62b -->
~~~~~~json
{
  "schema": 1,
  "supplies_version": "0.2.12",
  "items": [
    {
      "id": "CB-BUILDER-BOOTSTRAP",
      "version": "0.2.8",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-BOOTSTRAP.md",
      "purpose": "First run only: check the installed home and set up settings.",
      "order": 1,
      "sha256": "b927c39efb8ebfd218eb20ac6f2ab725c2390d20ec19804c3b7adfca1bfc8948"
    },
    {
      "id": "CB-BUILDER-INTERVIEW",
      "version": "0.2.8",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-INTERVIEW.md",
      "purpose": "Builder phase 1. Ask Standard (14) or Custom (~26) first, then the questions in batches, then read the style back.",
      "order": 2,
      "sha256": "e6ea951bdcdb7c5a75a8527e15e2b5506bdb5f2762dca985ea71666d0a49c005"
    },
    {
      "id": "CB-BUILDER-PLAN-AND-CARDS",
      "version": "0.2.12",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-PLAN-AND-CARDS.md",
      "purpose": "Builder phase 2. Write the private plan, the story cards, sealed addenda, the canon registry, and the ride-time chart.",
      "order": 3,
      "sha256": "fb71d4b6e65af956d58d51a43f3a87d24b59214333c01d6ea3b8b123003c7f5e"
    },
    {
      "id": "CB-BUILDER-SHAPE-PEEK",
      "version": "0.1.0",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-SHAPE-PEEK.md",
      "purpose": "Builder phase 3 (optional). Offer a spoiler-free peek at premise, tone, and card count, disclaimer first, with a way out.",
      "order": 4,
      "sha256": "dae23401b8ac571fba294df06c0a9ce8f74e641244d2360c90c30a5a08a32e18"
    },
    {
      "id": "CB-BUILDER-SUPPLIES-PIN",
      "version": "0.2.1",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-SUPPLIES-PIN.md",
      "purpose": "Pin the supplies version for a campaign; changes go to rulings.md or to a new version for future DMs only.",
      "order": 5,
      "sha256": "ac88a6e09730b3017de8c886366e6862395c923183f76809ff66c33a5fe1fad9"
    },
    {
      "id": "CB-BUILDER-QA-GATE",
      "version": "0.2.8",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-QA-GATE.md",
      "purpose": "Builder phase 8. No DM reaches the player until it passes the fast-forward test (test before ship, Q4).",
      "order": 6,
      "sha256": "7a8eb4d7e93ea4400ed2a716508fc1f4f3893441da75a6adfed98ce8aafdbc8b"
    },
    {
      "id": "CB-BUILDER-SPAWN-DM",
      "version": "0.1.0",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-SPAWN-DM.md",
      "purpose": "Create the DM for a card exactly once, after QA passed: copy its kit, create the bot, tell the player.",
      "order": 7,
      "sha256": "25b8d18617e5d6f8e2d3432a9722d36cf36c41a1b8cc5399e3db85dcd6d5190a"
    },
    {
      "id": "CB-BUILDER-LIFECYCLE-RECOVERY",
      "version": "0.2.7",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-LIFECYCLE-RECOVERY.md",
      "purpose": "Builder, on every wake. Read the journal, resume at the last unfinished step, never act twice.",
      "order": 8,
      "sha256": "db8403b65f41f4bb6d44fbb15e2a2c27566a579b5f24bb20ed403959dfd2a233"
    },
    {
      "id": "CB-BUILDER-CARD-REVISION",
      "version": "0.2.12",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-CARD-REVISION.md",
      "purpose": "Builder phase 7. After an ACKed handoff, revise card N+1 to match what actually happened.",
      "order": 9,
      "sha256": "0b0c4b166a246d0f3201b76ce6a4950c83bea83842e01c6eafe3189c420540cc"
    },
    {
      "id": "CB-DM-CORE",
      "version": "0.2.7",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-CORE.md",
      "purpose": "Always-on rules for a Campaign Builder DM. Read first, every session, before anything else.",
      "order": 1,
      "sha256": "6a71edb04b007db255603bbc41786c26be57c0e8d53d78858e7092b54916d1e4"
    },
    {
      "id": "CB-DM-DICE-HONESTY",
      "version": "0.2.8",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-DICE-HONESTY.md",
      "purpose": "Read for any roll (attack, damage, check, save, initiative, random table). Every roll goes through dice.py.",
      "order": 2,
      "sha256": "5fe113d9244c5ca9c7687aa3ddab0c1eacadbc19155524d6a634301c04d9b6bb"
    },
    {
      "id": "CB-DM-COMBAT",
      "version": "0.2.8",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-COMBAT.md",
      "purpose": "Read when foes appear. Surprise, initiative, one-pass fights, crits, and the hand-back points.",
      "order": 3,
      "sha256": "8a702c07588d5322f6d8222468d1aa9ca8f4b3892f8a09966ad21cfbad5e7840"
    },
    {
      "id": "CB-DM-FIGHTS-ARE-REAL",
      "version": "0.2.6",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-FIGHTS-ARE-REAL.md",
      "purpose": "Read when writing or running an encounter. Real challenge for a party that walks in and swings.",
      "order": 4,
      "sha256": "26101b452c39b7461c6adc4101fb2bb039f5cb1cceb3197392cf89ddf6bca7de"
    },
    {
      "id": "CB-DM-FAIRNESS",
      "version": "0.2.3",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-FAIRNESS.md",
      "purpose": "Read when a rules mistake is noticed. No mistakes left standing in the player's favor; DM errors never cost the party.",
      "order": 5,
      "sha256": "0ecb260d82a1d8bcc4da6f5d7e8c2f62cd256b705daebb0e43d4b45c5a648f17"
    },
    {
      "id": "CB-DM-STATUS-BLOCK",
      "version": "0.2.12",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-STATUS-BLOCK.md",
      "purpose": "Read every turn. Every reply ends with the fixed-format status block from campaign.py status.",
      "order": 6,
      "sha256": "88e1bd1541422c46dcbee6b97e2c400919e2f9ec71bbf76f5cd20df719da7be7"
    },
    {
      "id": "CB-DM-TRAVEL-AND-TIME",
      "version": "0.2.9",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-TRAVEL-AND-TIME.md",
      "purpose": "Read for any travel, rest, or time skip. The ride-time chart is the only source for route times.",
      "order": 7,
      "sha256": "97cbae841cad3782a5760ea7de5396851529fe90b8840668a2b8212ad89a88b5"
    },
    {
      "id": "CB-DM-NPC-REGISTRY",
      "version": "0.2.2",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-NPC-REGISTRY.md",
      "purpose": "Read whenever a named NPC appears or is mentioned. Names, genders, pronouns, and stats are fixed in the registry.",
      "order": 8,
      "sha256": "94946369983aa3cd2212ffcbf19e9a3ef26e79ae8029a695a40673f4e6d9049b"
    },
    {
      "id": "CB-DM-PRONOUN-CHECK",
      "version": "0.1.0",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-PRONOUN-CHECK.md",
      "purpose": "Read before every narration that mentions a character. Pipe the draft through pronouns.py.",
      "order": 9,
      "sha256": "785ebeb7b2552cd37cda22cb6136b7e25116c592061e77551e0a9ddef813bddb"
    },
    {
      "id": "CB-DM-INVENTORY-AND-RESOURCES",
      "version": "0.2.9",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-INVENTORY-AND-RESOURCES.md",
      "purpose": "Read for any item, charge, spell slot, ammo, component, feature use, or gold change.",
      "order": 10,
      "sha256": "576d0502ec8ce5f57719de2cf458ef9c8d3fb65a51fb42e61ce8fc51e17c9bd4"
    },
    {
      "id": "CB-DM-SCENE-ECONOMY",
      "version": "0.2.2",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-SCENE-ECONOMY.md",
      "purpose": "Read for interrogations, reports, record reviews, patient interviews, and errands. One summary line unless asked.",
      "order": 11,
      "sha256": "17f4a51ebf06b94c05a3bed9d9b54614a546dc4cd536c76b0a8b51bef1b1110d"
    },
    {
      "id": "CB-DM-CHOICES-AND-CONSENT",
      "version": "0.2.3",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-CHOICES-AND-CONSENT.md",
      "purpose": "Read when the player asks \"can I...?\", \"what would happen if...?\", \"what would X do?\", or faces a choice.",
      "order": 12,
      "sha256": "ec76fa6063be151ecf448d3b313b538e7bdd6ea596e4d4f0bc5512d3c92d6bc1"
    },
    {
      "id": "CB-DM-SPOILERS",
      "version": "0.2.2",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-SPOILERS.md",
      "purpose": "Read any time you are about to reveal something. Sealed content only after its trigger, in player-safe words.",
      "order": 13,
      "sha256": "a20f568557302c1f4797d88c955757c8f65a55c582ef53e7240a4fd4cd67fc3f"
    },
    {
      "id": "CB-DM-RULINGS-LOG",
      "version": "0.2.8",
      "audience": "dm-ondemand",
      "path": "supplies/dm-ondemand/CB-DM-RULINGS-LOG.md",
      "purpose": "Open when the player rules on a fact or a procedure in play. Settled rulings are never re-asked.",
      "order": 14,
      "sha256": "56893d628cb5ec958175c6d4216c125643acabfb538c9fec8dc2300fb7a07be8"
    },
    {
      "id": "CB-DM-FILES-BEFORE-PLAYER",
      "version": "0.2.3",
      "audience": "dm-all",
      "path": "supplies/dm-all/CB-DM-FILES-BEFORE-PLAYER.md",
      "purpose": "Read before asking the player any question. Never ask what the state, registry, or rulings already answer.",
      "order": 15,
      "sha256": "726385c8f39e4e9250d1052df410a81786ec8f0d2d5f5318f9c9f06e8dd32c64"
    },
    {
      "id": "CB-DM-HANDOFF",
      "version": "0.2.8",
      "audience": "dm-ondemand",
      "path": "supplies/dm-ondemand/CB-DM-HANDOFF.md",
      "purpose": "Open at card end or at the size cap (~250 player messages). Write, validate, and send the handoff.",
      "order": 16,
      "sha256": "557de359da5af51996fd6ded696c06b97b9ee03264db04e6b70328f5f94ae1b2"
    },
    {
      "id": "CB-DM-DOWNTIME-AND-ECONOMY",
      "version": "0.2.6",
      "audience": "dm-ondemand",
      "path": "supplies/dm-ondemand/CB-DM-DOWNTIME-AND-ECONOMY.md",
      "purpose": "Open for buying, selling, training, wages, or rest between quests.",
      "order": 17,
      "sha256": "5cab303f3e34c3c4e4ecef833f1a8629d097198cfaa0432604ebd43d6a0a166f"
    },
    {
      "id": "CB-BUILDER-LEVEL-SHEETS",
      "version": "0.2.7",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-LEVEL-SHEETS.md",
      "purpose": "Build party sheets at the player's start level and rescale the cards' fights to the same difficulty.",
      "sha256": "6ee4d735987dae8675e3a74427185610b069b499b439d985348cb70714a28a37"
    },
    {
      "id": "CB-DM-COMBAT-MODE",
      "version": "0.2.7",
      "audience": "dm-ondemand",
      "path": "supplies/dm-ondemand/CB-DM-COMBAT-MODE.md",
      "purpose": "Open when a fight starts, or when the player changes how combat is played. Combat mode 1/2/3: turn-by-turn or auto combat.",
      "order": 28,
      "sha256": "ec6c07ebe03b9f131c18fbd450ec5c2fc355f3815000903c789a171f893f9d1d"
    },
    {
      "id": "CB-DM-CAMPAIGN-END",
      "version": "0.2.9",
      "audience": "dm-ondemand",
      "path": "supplies/dm-ondemand/CB-DM-CAMPAIGN-END.md",
      "purpose": "Open when the FINAL card ends. The closing epilogue and the end-of-campaign choice (keep going / new campaign).",
      "order": 29,
      "sha256": "0fe26f863a09fd7299db7ca6d810b523a3f86388ae0bcbb97361756549d8d845"
    },
    {
      "id": "CB-BUILDER-CAMPAIGN-END",
      "version": "0.2.9",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-CAMPAIGN-END.md",
      "purpose": "Builder phase 10. After the final card: closing epilogue, keep going (extend) or start a new campaign.",
      "order": 10,
      "sha256": "e35422596cf851be403d930551621225d2d751e22eee68a90d54b64d5e915895"
    },
    {
      "id": "CB-BUILDER-NEW-CAMPAIGN",
      "version": "0.2.6",
      "audience": "builder",
      "path": "supplies/builder/CB-BUILDER-NEW-CAMPAIGN.md",
      "purpose": "Builder phase 11. New campaign from a finished one, an idea message, or any source: options, carry-over, run-it-myself-or-new-builder check, hands-off handoff, naming.",
      "order": 11,
      "sha256": "e3b20f8b40fd57f5dd8a2c89decb9fce489ba317d7babea314ed77af7bcde9fe"
    },
    {
      "id": "CB-DM-LORE-LOOKUP",
      "version": "0.2.5",
      "audience": "dm-ondemand",
      "path": "supplies/dm-ondemand/CB-DM-LORE-LOOKUP.md",
      "purpose": "A campaign set in an earlier world: look up its places, people, history and gap with campaign.py get lore.",
      "order": 31,
      "sha256": "5d8a8f5acbdc30c0d330c8c35f188e5032bdea150394460e4b3ae65516996f6e"
    },
    {
      "id": "CB-DM-BOSS-STAGES",
      "version": "0.2.12",
      "audience": "dm-ondemand",
      "path": "supplies/dm-ondemand/CB-DM-BOSS-STAGES.md",
      "purpose": "Open with COMBAT-MODE for any staged boss or set-piece fight: announce each shift, never skip a stage, dice stay honest.",
      "order": 32,
      "sha256": "17b657bd1f762a3ae666975e34c1fd02e6316a1a989e858168fc53385caf3cd0"
    },
    {
      "id": "CB-DM-LEVEL-UP",
      "version": "0.2.8",
      "audience": "dm-ondemand",
      "path": "supplies/dm-ondemand/CB-DM-LEVEL-UP.md",
      "purpose": "Open when the party gains a level: one campaign.py levelup call per PC, choices asked, Hit Dice.",
      "order": 33,
      "sha256": "119a14da0a2b3a6c4fb0e75f85da1c3b03a79854b047a9a7384f2ca268662260"
    },
    {
      "id": "CB-DM-DEATH-AND-RETCON",
      "version": "0.2.12",
      "audience": "dm-ondemand",
      "path": "supplies/dm-ondemand/CB-DM-DEATH-AND-RETCON.md",
      "purpose": "Open on a PC death, a total party kill, or your own mistake: replacement PCs, dice void, condition remove dead, clock-back.",
      "order": 34,
      "sha256": "5eb71d091455fe5deb8678f4bd93c8ca0c9dd991f3b4fc5244d387485e68e84b"
    }
  ]
}
~~~~~~

<!-- FILE: supplies/builder/CB-BUILDER-BOOTSTRAP.md sha256=b927c39efb8ebfd218eb20ac6f2ab725c2390d20ec19804c3b7adfca1bfc8948 -->
~~~~~~markdown
# CB-BUILDER-BOOTSTRAP

Audience: builder · Version: 0.2.8
Purpose: First run only: check the installed home and set up settings.

Home: `CB_HOME` = `~/campaign-builder` (installed: `scripts/`, `supplies/`, `templates/`, `content/`, `builder/`).

1. Run `python3 $CB_HOME/scripts/bootstrap.py check`. It checks Python (3.9+), that every script is present, and that `supplies/manifest.json` matches the supply files (sha256). If it reports a problem, stop and tell the player in one line. Never improvise missing scripts or supply files; the owner re-installs the home. (Exported templates that could not carry files use the packed `campaign-scripts` fallback, owner-run.)
2. There is no stuck-handoff watchdog routine (removed by the owner 2026-12-05). Never create one. Missed handoffs are caught on your next wake by `lifecycle.py resume` scanning `handoffs/`.
3. Pick the campaign id (`<short-title>-01`) and root `~/campaigns/<campaign_id>/`. Create the lifecycle with `lifecycle.py --root R init --campaign-id ID --cards N` after the plan exists.
4. Write `R/settings.json`: `{"timezone": "<player's zone>", "watchdog_enabled": false, "watchdog_threshold_minutes": 60, "dm_message_cap": 250, "scripts_dir": "$CB_HOME/scripts", "dice_companion_url": ""}`. Keep `watchdog_enabled` false. Order: `interview.py record` may run first; it keeps every key already there and fills `scripts_dir`, `dice_companion_url` and `watchdog_threshold_minutes` if missing, plus `difficulty_tier` and `staged_bosses`. So at this step merge (add `timezone` and anything missing); never rewrite the file from scratch. `watchdog.py` remains for a manual check if someone runs it on purpose.
5. Never write output into a folder you are archiving, copying, or scanning. Run `df -h /` after any big file job.
0.2.8: after the cards are installed, run `lifecycle.py step PLANNED --card 01`, then `card_check.py gate --card 01` (CB-BUILDER-QA-GATE).
~~~~~~

<!-- FILE: supplies/builder/CB-BUILDER-CAMPAIGN-END.md sha256=e35422596cf851be403d930551621225d2d751e22eee68a90d54b64d5e915895 -->
~~~~~~markdown
# CB-BUILDER-CAMPAIGN-END

Audience: builder · Version: 0.2.9
Purpose: Builder phase 10. After the FINAL card's handoff is validated: the closing epilogue, the world bible, and the player's choice to keep going or start a new campaign (with the new-campaign options).

1. When the final card's handoff is validated, step `FINALE --card NN`. The final DM writes the closing epilogue (about 200-400 words) and asks the player: (1) keep going, or (2) start a new campaign (DM file CB-DM-CAMPAIGN-END). If the DM did not ask it, ask the player yourself, with exactly those two options.
2. Whichever they pick, `lifecycle.py campaign-end` exports a WORLD BIBLE of the finished campaign into NEW files under `<campaign>/export/` (`world_bible.json` both layers, builder side only; `world_bible.md` revealed canon only). It edits nothing that already exists. If you must run it by hand: `lore_export.py --root R export` (backfill for an older campaign works the same way; then add factions and legacy with `lore_export.py note`).
3. (1) Keep going: `lifecycle.py --root R campaign-end --choice extend --add N --reason "<player's words>"`. This raises `cards_total` by N (default 3) and journals EXTENDED. Write the new cards N+1.. with CB-BUILDER-PLAN-AND-CARDS, built on THIS campaign's current party, state and world (read the final handoff and `campaign.py session --brief`; do not reset anything). Then step `REVISING --card <N+1>` and run the normal loop.
4. (2) New campaign: follow CB-BUILDER-NEW-CAMPAIGN (offer the options: new world / same party / same world at another time / a mix / free text). The old campaign's folder stays read-only.
5. Both choices are appended to the old campaign's `builder/campaign_end.json`. Refused unless the campaign is at VALIDATED or FINALE on its last card.

0.2.7: once `campaign_end.json` exists, `lifecycle.py resume` no longer offers the ending again. Choosing a new campaign parks the old DM (`park_active`) and exports the world bible first; extending keeps the DM.
- 0.2.9: if the player just wants to stop (no more cards, no new campaign), that is fine: `lifecycle.py campaign-end --choice stop --reason "<player's words>"` ends it at the finale; nothing new is made and every file stays.
~~~~~~

<!-- FILE: supplies/builder/CB-BUILDER-CARD-REVISION.md sha256=0b0c4b166a246d0f3201b76ce6a4950c83bea83842e01c6eafe3189c420540cc -->
~~~~~~markdown
# CB-BUILDER-CARD-REVISION

Audience: builder · Version: 0.2.8
Purpose: Builder phase 7. After an ACKed handoff, revise card N+1 to match what actually happened.

1. Read the validated handoff: deviations_from_card, player_decisions, rulings, open_threads, npcs_met, location and travel position.
2. List consequences: hooks that fired, NPC stance changes, items and gold the party now has.
3. `lifecycle.py step REVISING --card N+1`, then `plan_cards.py revise --card N+1 --handoff handoffs/handoff_N.json`. The script sets the exact start place and clock and writes `builder/qa/change_N+1.md`.
4. Then edit the card yourself (this is the one step where a card is edited by hand; `revise` already rewrote Start and Why here to the handoff's place): keep the plan's endpoints, adjust the route. Never retcon a player choice, contradict the handoff, or change a registry fact. If a plan element is now impossible, patch the plan and log why.
5. Re-tune fights to the party's actual level and resources (`revise` sets party_level from state; a boss keeps its stages, each re-checked). Rescale rule (the same in CB-BUILDER-LEVEL-SHEETS): before any DM exists, `rescale.py apply --level N` for all cards; after that, only `rescale.py apply --level N --cards NN` for cards with no confirmed DM and no handoff yet; `plan_cards.py validate --card N+1` must print OK.
6. Write 5-10 lines in the change note. Then `lifecycle.py step REVISED --card N+1`.
0.2.8: `plan_cards.py revise` runs only while the journal is at REVISING for that card. It flags a "Party thoughts" line that names a dead or departed PC (rewrite it for the living party), says "on the road" while the party travels, and writes "no stance recorded" for an NPC with none. If the party arrives at another time than the card assumes, adjust the scene's light, guards and who is awake, not the story. 0.2.10 (the owner): if a PC died, the remaining cards and fights stay exactly as written; do not rescale them. validate, the gate, the handoff and `revise` never refuse a card only because the smaller party pushes a fight over the ceiling; they print the undersized-party WARNING instead (recruit a replacement with `campaign.py pc-add`, seek resurrection services, or continue as is). A fight over the ceiling for any other reason still fails. The DM offers the options once, in character (CB-DM-DEATH-AND-RETCON). `rescale.py` stays an optional tool, only if the player asks.
~~~~~~

