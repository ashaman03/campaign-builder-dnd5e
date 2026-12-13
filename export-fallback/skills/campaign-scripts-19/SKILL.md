---
name: campaign-scripts-19
description: Packed source of the Campaign Builder scripts, part 19 of 20. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 19 of 20)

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

<!-- FILE: supplies/builder/CB-BUILDER-INTERVIEW.md sha256=e6ea951bdcdb7c5a75a8527e15e2b5506bdb5f2762dca985ea71666d0a49c005 -->
~~~~~~markdown
# CB-BUILDER-INTERVIEW

Audience: builder · Version: 0.2.8
Purpose: Builder phase 1. Ask Standard (15) or Custom (27) first, then the questions in batches, then read the style back. Reconcile mixed-genre touchstones before writing the plan.

1. Ask ONLY the path question first: `interview.py path-question`. Standard = 15 questions, defaults for the rest. Custom = 27 questions (offer the 10 optional ones at the end; `--with-optional`).
2. Ask the questions for that path in batches of 3-5: `interview.py questions --path standard|custom`. Setting type (`setting_type`) comes right after tone in both paths. Fight difficulty (`difficulty_tier`: 1 easy, 2 normal, 3 hard = default, 4 brutal; synonyms like deadly or punishing map to brutal) comes right after lethality in both paths; unreadable answers are refused, so ask again. `story_fight_ratio` is 1 story-heavy, 2 even split, 3 fight-heavy (natural wording maps; unreadable is refused). Starting level (`start_level`, 1 to 5; default 1) is asked in both paths BEFORE the sheets, because the sheets are built at that level. The old Custom "levels" question was merged into it, and the "how to address you" question is Custom-only. Never ask the rules edition: the first shipped template is 5e 2014 only. Never ask about session length or messages per sitting: the DM message cap is a fixed 250 player messages or one card, whichever comes first.
3. Never ask plot preferences in a way that spoils ("do you want the mentor to betray you?"). Ask appetite instead ("how much do you like twists?").
4. Save the answers as JSON keyed by question id and run `interview.py --root R record --path P --answers answers.json`. Unanswered questions use their stated defaults. Keep `watchdog_enabled` false in settings.json. Keep `dm_message_cap` at 250. `record` also writes `difficulty_tier` and `story_fight_ratio` to settings.json and builds the campaign rules profile (`rules_profile.py`: tone, lethality, difficulty, hard lines, address, narration, crits...), which every DM kit carries (0.2.6).
5. Touchstone reconcile: after tone and setting type are answered (including any books, games, or shows the player named), run `interview.py --root R reconcile`. If the JSON has `"needed": true`, ask the printed `question` (one short clarifying question). It will name what to take from each example when the examples span different genres or conflict with the chosen setting or tone — for example, "the politics from Game of Thrones and the grit from The Expanse, in a medieval world?" Record the player's answer with `interview.py --root R record-touchstones --notes "<their answer>"`. Do not skip this when examples conflict. If `"needed": false`, do not ask a follow-up.
6. `interview.py --root R style-profile` writes `builder/style_profile.md` and prints the read-back (it includes setting type and any touchstone notes). Send the read-back once ("Here's how I understood your style. Fix anything.") before writing any cards.
7. Build the party at the chosen level (`interview.py start-level` prints it): follow CB-BUILDER-LEVEL-SHEETS (`party_build.py`), then validate (pronouns required for everyone), then `campaign.py --root R init --party party.json --campaign-id ID --region ... --place ... --day 1 --hour H`.
After the interview, talk to the player about logistics only, except the optional shape peek (CB-BUILDER-SHAPE-PEEK).
8. `card_testing` (asked near `fight_pacing`, both paths): how each chapter is tested before a DM gets it. 1 full test (a sandbox playthrough and scorer; slower, more plan usage, best tone and fight-feel feedback), 2 quick check (DEFAULT; scripted checks only, about a minute), 3 none (only the integrity checks run). Say plainly that the full test uses more usage. It is stored as `card_testing` in settings.json and the player can change it any time: `card_check.py --root R set quick|full|none --by "<their words>"`.
9. A campaign carried over from an earlier one (CB-BUILDER-NEW-CAMPAIGN) has `builder/carry/prefill.json`. Run `interview.py --root R prefill`, show every carried answer, let the player change any, ask only what is missing, and record with `--carried-ok` (unchanged carried answers are stored with source `carried`; record refuses until you have shown them).

0.2.7: read-backs say the ratio in words (story-heavy, even split, fight-heavy). If `interview.py reconcile` names an unknown touchstone (a title after "like" or "such as" it does not know), ask its one-line question and save the answer as touchstone notes; never guess what a title is like. Boss stages come from the difficulty answer; there is no stage question.
0.2.8: `party_build.py rebuild` works only after `campaign.py init` (step 7's last command); before init it prints "ERROR: no state.json". When the player picks brutal, say once: brutal is for experienced players; new players lose most brutal boss fights (round-2 playtests).
~~~~~~

<!-- FILE: supplies/builder/CB-BUILDER-LEVEL-SHEETS.md sha256=6ee4d735987dae8675e3a74427185610b069b499b439d985348cb70714a28a37 -->
~~~~~~markdown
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
~~~~~~

<!-- FILE: supplies/builder/CB-BUILDER-LIFECYCLE-RECOVERY.md sha256=db8403b65f41f4bb6d44fbb15e2a2c27566a579b5f24bb20ed403959dfd2a233 -->
~~~~~~markdown
# CB-BUILDER-LIFECYCLE-RECOVERY

Audience: builder · Version: 0.2.7
Purpose: Builder, on every wake. Read the journal, resume at the last unfinished step, never act twice.

1. On every wake, run `lifecycle.py --root R resume` and do exactly what it says.
2. On a `HANDOFF_READY` ping, or when you find `handoffs/handoff_NN.done` without `.ack`: `lifecycle.py receive --card NN`. On pass it writes the .ack and prints the ACK line: send it to the DM. On fail, send no ACK; tell the DM the one-line reason and ask for a rewrite.
3. Trust only handoffs with a `.done` marker. A lone `.tmp` means the DM crashed mid-write; ask that DM to rerun `handoff.py write`.
4. If SPAWNING is the last step, check whether the bot exists before creating anything; if it does, `spawn_dm.py confirm-created --card NN --bot-id <id>`.
   Undo for a card that moved past QA by mistake (for example, a DM_ACTIVE entry with no bot): `lifecycle.py --root R rollback --to QA --card NN --reason "<why>"`. It moves the card back to QA, archives `dm/dmNN/` and the old journal into `archive/rollback_NN_<time>/`, and deletes nothing. It refuses if handoff files exist, if a confirmed bot is active (add `--park-bot` to park it), or if state changed after the DM started (add `--allow-state-changes` only after reading `state.json`). Use no other way to unstick the journal.
   After 2 failed QA loops the journal says to wait. Only if the owner approves another round: `lifecycle.py --root R rollback --to QA --card NN --reason "<fixes made>" --extra-loop "<who approved it, when>"` (without `--extra-loop` it refuses). It records the approval, archives the old journal, and grants 2 fresh QA loops. Then re-prepare, in this order: (a) `supplies.py --root R pin --version <new>` if the supplies changed (the manifest must be refreshed first; a pinned version is never edited); (b) `plan_cards.py --root R install --source $CB_HOME/content/<set> --level N --cards NN` if the card changed (it archives the old card and leaves the other cards and the canon registry alone); (c) `plan_cards.py --root R validate --card NN`; (d) `qa_run.py --root R prepare --card NN` (archives the old sandbox); (e) run the tester with `qa_harness.py`. Never edit `state.json` or the journal by hand. Card text is edited by hand only in CB-BUILDER-CARD-REVISION step 4 (after `plan_cards.py revise`, then `validate`); anywhere else, re-install the card from its content set.
5. A DM that dies mid-card: generate a mid-card handoff from state.json and the card's resume point, and tell the player in one line.
6. There is no watchdog routine (removed 2026-12-05). Never create one. On every wake, run `lifecycle.py resume` and scan `handoffs/` for a `.done` file with no `.ack`.
~~~~~~

<!-- FILE: supplies/builder/CB-BUILDER-NEW-CAMPAIGN.md sha256=e3b20f8b40fd57f5dd8a2c89decb9fce489ba317d7babea314ed77af7bcde9fe -->
~~~~~~markdown
# CB-BUILDER-NEW-CAMPAIGN

Audience: builder · Version: 0.2.6
Purpose: Start a new campaign from a finished one, from a player's idea message, or from a campaign this builder did not make. Options, carry-over, the run-it-myself-or-create-a-builder check, the hands-off handoff, and naming.

WHEN: (a) the player picks "start a new campaign" at the end, (b) the player says at any time that they want a new campaign, (c) the player sends a free-text idea ("same land, a new party 80 to 100 years later, ..."). Never start a campaign from your own reading of an idea: run `idea.py parse --text "<their words>"` (it prints the source, the options, the years, the player-safe premise, the sealed lines, and `ask`: only what is still missing). Ask only those questions. The idea's sealed sentences (mysteries revealed in play) are author-only. Story-fact sentences after the first are sealed by default (`ask` has `confirm_secrets`): ask "Should the other details you gave stay hidden twists, or may the DMs say them up front?" without repeating them, and unseal only on a clear yes.
OPTIONS (print them with `new_campaign.py menu`; any one, a mix, or free text): 1 fresh and unrelated; 2 same party (sheets, gear, features, pronouns exactly from the files; keep level and gear, or restart at level 1-5; NPC relationships as backstory); 3 same universe at a different time (`--years +N` or `-N`; the old party becomes legend, or stays present when combined with 2). Dead party members are left out only if the player says so.
SOURCE: a campaign you made (`--old-root`), or any other campaign folder (`--source-folder`, read-only; `foreign_import.py report` first to see what maps; party sheets from another builder are not converted). Never write into a source folder.
SELF-CHECK (scripted, so it is consistent): `lifecycle.py new-campaign-check --options ... --chat-messages N --old-share PCT` (or the same inside `create`). Run it myself when the carried things come from files and my chat is light; create a fresh builder when the new story is unrelated and my chat is full of the old one (bleed risk), when my chat is long, or at hard limits. Say one plain line: which and why. Then proceed; never ask the player to choose.
CREATE: `new_campaign.py create --old-root R --new-id ID --options party,universe --years +50 [--party-mode keep|restart --level N --dead exclude] [--idea-text "..."]`. It exports and validates the world bible first (nothing is created if it does not validate), makes the new folder, imports the lore with the time shift, carries the party, writes the rules profile, the pre-filled answers, the lineage (settings.json, builder/previous_campaign.json), pins supplies, leak-checks every file a DM or the player can read, and proves the old folder is unchanged. A failed create is renamed aside, never deleted.
SEALED LORE: only `builder/lore_sealed.json` (and `builder/idea_sealed.md`) hold secrets. Never copy them into a card's player-safe text, `shared/`, `recaps/`, a DM kit or a chat message; they reach a DM only when your cards for this campaign reveal them in play. DMs read the revealed, time-shifted lore with `campaign.py get lore [section]` (CB-DM-LORE-LOOKUP).
HANDS-OFF HANDOFF to a fresh builder bot (the player does nothing but open the bot you name): `new_campaign.py --root NEW package-build`, then `package-check` (must pass), then `request-bot`: it prints a BOT REQUEST (name `Campaign Builder for D&D 5e - <Campaign Title>`, instructions = builder/new_builder/startup.md, no skills). Create the bot, then `bot-result --ok --bot-id ID` and tell the player one line: "<name> is ready: open it in your sidebar." Stop acting on that campaign (`lifecycle.py resume` says STOP). If creating fails: retry ONCE (`request-bot` again); if it fails twice, `bot-result --failed` tells you to keep going yourself, and you say one plain line ("I couldn't set up a separate builder for this, so I'll run it myself.") and run the campaign. Never stall.
MID-CAMPAIGN: if your own chat gets heavy (`lifecycle.py new-campaign-check --mode mid-campaign --chat-messages N`), do the same with `new_campaign.py --root R handoff-builder --reason "..."` at a quiet moment (no DM mid-card; right after a handoff is VALIDATED is best). The fresh builder reads the same campaign folder; DM messages go to it afterwards.
NAMING: when the campaign title is settled (after the interview and plan), run `lifecycle.py --root R name --title "<title>"`; it prints the exact name (`Campaign Builder for D&D 5e - <Campaign Title>`, odd characters removed, accented letters kept, at most 40 title characters; a title with no letters or digits is refused). "&" appears only in display names; folder, file and slug names use "dnd" (`new_campaign.slug`). It is an unofficial fan tool: never present the name as official D&D or Wizards of the Coast. Rename yourself with your profile tool (name only; keep description and title), then run it again with `--confirmed`; each rename is logged in lifecycle.json. A fresh, unassigned builder keeps its default name until then. If you move on to a new campaign yourself, rename to the new title; if you hand off, you keep the old campaign's name.
USAGE: before heavy steps (full test, lore export/import, a builder package) check the plan usage if you can (`usage_guard.py decide --step ...`). Low usage only turns a full test into a quick check and skips optional extras. It never makes a card leaner. Never block play on a test.
~~~~~~

<!-- FILE: supplies/builder/CB-BUILDER-PLAN-AND-CARDS.md sha256=fb71d4b6e65af956d58d51a43f3a87d24b59214333c01d6ea3b8b123003c7f5e -->
~~~~~~markdown
# CB-BUILDER-PLAN-AND-CARDS

Audience: builder · Version: 0.2.8
Purpose: Builder phase 2. Write the private plan, the story cards, sealed addenda, the canon registry, and the ride-time chart.

1. Read `builder/interview.json` and `builder/style_profile.md`. Honor `setting_type` and, if present, `touchstone_notes` (the player's answer to the mixed-genre follow-up). Write the world to match the chosen setting type. If they asked for the politics of one story and the grit of another in a medieval world, do that: do not import spaceships into a medieval campaign, or knights into a sci-fantasy one, unless the notes say so.
2. Write `builder/plan.md`: arc, threat, twists, ending, planted items, and a `## Peek (player-safe)` block (premise, tone, chapter count only). The peek and the plan must match the chosen setting type and touchstone notes.
3. Write cards in the card format (design section 6): front matter, Goal and end condition, Start (player-safe), Party goal (player-safe), Scenes, Fights (pointers only), People, Clues and choices, Travel legs, State seeds, Rewards, Do not invent, Continuity, Next card. Target 3-6 KB; hard cap 6 KB. A card must never describe a planted secret object in words that hint at the secret (a hearth built from stolen stones is just an old, soot-dark hearth until the reveal): put a plain-words rule in Do not invent and a line `- Guard (subject): never word1|word2|...` there; QA fails any sentence that names the subject with a guarded word.
3a. `## Party goal (player-safe)` (opening hook, the owner, in chat 1:16 PM): four lines, `- Why here: ...`, `- What they want: ...` (the job, payoff or personal stake), `- Party thoughts: ...` (what one or two named party members think or suspect, no spoilers), `- First moves: ...` (one or two obvious first moves). The DM builds its first reply of the card from these lines; QA checks turn 1 against them.
4. Card 1 fully written; later cards may start as outlines and are fully written after the previous handoff.
5. Every GM-only line has a "Reveal when:" trigger and a `lookup gm HEADING` pointer into `builder/sealed/card_NN.md`.
6. Fights: real SRD or Monster Manual monsters, a stated DMG budget, a tactics line, the morale rule written out (does anything flee, when, and who fights to the death; monsters never surrender; a fight must not depend on a pause to decide it), how the foes arrive (groups and the round each appears, so one area spell never catches the whole pack), the start conditions (for example the party sleeps unarmoured: say so in the card's scene and in the sealed block), and a machine line `fight: {"monsters": [{"name": ..., "cr": ..., "count": ...}], "difficulty": "easy|medium|hard|deadly"}` (add `"set_piece": true` for a set piece, `"boss": true` for a boss). Two more lines in every sealed FIGHT block (0.2.6, validated): `Clever-play levers: ...` (terrain, cover, chokepoints, surprise, items, NPC help the party can use; they work only through normal rules, never by changing dice) and `Winnable path: ...` (how a party that is losing can still win or get out). Reward clever tactics only through normal rules and the story (advantage, cover, positioning, terrain, surprise); never modify or fudge dice rolls. Brutal fights stay brutal but must always be winnable; good strategy is clearly rewarded.
7. NPCs: register every NPC once in `builder/canon/npc_registry.json` (name, gender, pronouns, role, stat ref, secret). Names must pass `name_check.py registry`.
8. Ride-time chart: rows for the whole region in `shared/map_times.md` (`traveltime.py add`).
9a. Difficulty (0.2.6): `settings.json` `difficulty_tier` (`difficulty.py show`) sets each fight's DMG band: easy = regular Easy (Medium ok), set pieces Medium or Hard; normal = regular Medium or Hard, set pieces Hard or Deadly; hard = regular Hard (Medium ok), set pieces Deadly; brutal = regular Hard or Deadly, set pieces Deadly (stage 1 of a staged fight may be Hard; never over 1.3x Deadly). At least half of the regular fights sit in the tier's main band. `plan_cards.py validate` and `tier-check` refuse a mismatch. Never thin a story to fit a band: change the foes, not the scenes.
9. Each card: fights scale from the interview's `story_fight_ratio` (owner, 1:25 PM): story-heavy = 1 fight; balanced (even split) = 1-2 fights; fight-heavy = 2-3 fights. Each fight has its own DMG budget and sealed FIGHT block, and with 2+ fights they are not all at the top band (for example one Medium or Hard fight and one Deadly set piece). `plan_cards.py validate` checks the count and the all-Deadly case. Also one non-combat problem; fail-forward on every missed roll; prep and tactics only make fights easier.
10. `plan_cards.py --root R install --source <dir>` (or validate each card) until every card prints OK. `install` archives any card or plan it replaces.
11. A card can ship a version written for one start level in `<source>/levelN/cards` and `<source>/levelN/sealed` (for example `level5/`); `plan_cards.py install --source ... --level N [--cards 01]` uses it instead of the base card. Prefer that to rescaling when a fight needs hand-built staging. Write the cards for the player's start level (`party_level` in each card's front matter, and the budget at that level). If the party level changes after cards exist, do not hand-edit fights: follow CB-BUILDER-LEVEL-SHEETS (`rescale.py`).

Usage and story quality (0.2.5): write every card at full quality whatever the player's remaining plan usage. Low usage only ever downgrades testing (full test to quick check) and optional extras (`usage_guard.py decide --step ...`); it never shortens, thins or simplifies a card or the story.
A campaign set in an earlier world has `shared/lore.json` (revealed canon, time-shifted) and `builder/lore_sealed.json` (author only). Build on both: new names must stay distinct from `lore.json`'s names (plan_cards install checks them), the opening hook may use the "gap" section, and sealed lore reaches a DM only when this campaign's cards reveal it in play.

## 0.2.7 additions
- Staged bosses: every boss / set-piece fight has stages (2 on easy and normal, 3 on hard and brutal; from `difficulty_tier`, no extra question). Fight line: `"stages": [{"trigger": "start", "monsters": [...]}, {"trigger": "<boss> at or below half HP (N)", "monsters": [new foes], "carry": [{"name", "count"}], "fresh_hp": [names given a new pool], "changes": "..."}]`. Per stage, a `Stage N (trigger): what changes` line, a `Clever-play levers (stage N):` line and a `Winnable path (stage N):` line. Each stage roster must sit in the tier's band (`plan_cards.py budget` prints it), the whole fight stays under the tier's ceiling and reaches its floor (more fight than one set piece), and staggered groups (`"arrives"`) are written as the stage they arrive in.
- Sealed blocks paraphrase a scene's start conditions; never copy the player-safe Start text word for word (QA treats it as a leak check).
- Names: `name_check.py registry FILE` checks the whole registry. Relatives share a surname only with the same `"family"` field (`npc-add --family`, `name_check.py check --family`).
- Threads: `thread-add --type main` or `--type side` only.
- Levers: one lever per wave or foe (a lever removes or weakens one wave/foe, never the whole fight); fleeing counts as a lever. The checker knows oil (thrown: an extra 5 fire if it takes fire damage before it dries; poured and lit: 5 fire for 2 rounds), caltrops, ball bearings, net, holy water (2d6) and alchemist's fire.
- Ride-time chart: a `-` cell means no route by that mode (`traveltime.py get` prints NO ROUTE).
- Later cards' fight creatures must not appear by name on an earlier card (validate reports the leak). Travel legs must name places on the chart.
## 0.2.8 additions (round-2 playtests; the owner approved 2026-12-12)
- Stage numbers (`difficulty.py`): easy stages may be Easy, Medium or Hard (keep at most one Hard stage) and the whole fight is at least the Hard threshold (was 0.75 x Deadly); normal 1.0-1.4 x Deadly; hard 1.6-1.8 x Deadly and stage 1 alone at most 1.0 x Deadly; brutal 1.9-2.25 x Deadly (0.2.12, was 2.6), stage 1 Hard or Deadly, later stages Deadly, each stage at most 1.3 x Deadly. The stage guard's HP is counted in these totals; the top-up heal comes out of the power-up room (20% over the ceiling).
- Give every stage HP to chew through: at least 8 x party level boss HP between two triggers (L3: 24, L5: 40), so put the stage-2 trigger near three-quarters HP, or give a `fresh_hp` pool. Validate warns when a window is shorter.
- Morale: if any morale line sends foes away when the boss drops, write `Morale (stage N):` for the final stage saying what its foes do when the boss is already down (validate refuses it otherwise). A regular fight whose morale ends it when one creature falls gets a note: let the rest fight on a round, or tie morale to half the group.
- Crits: validate notes a foe whose best crit (dice doubled plus riders) can drop the frailest PC from full; give a lever against it or pick another foe on easy.
- The day: a boss / set piece after another fight on the same card needs a long-rest chance between them, or keep the earlier fight Medium (note). Hard regular fights sit at the top of Hard, or use two groups and a lever (note).
- Levers on brutal: worth taking over a plain attack: a bonus action, a DC 12 check, or a lever that hits several foes.
- Undead bosses: a `Turning: yes|no (WIS save +N)` line in the sealed block (quick check).
- A named foe in a fight line carries `"named": "Grall"` and its registry id `"id": "NPC-07"` (validate refuses a named foe with no id).
- Registry `"family"` is the shared surname as text: `"family": "Ashby"` (never `true`).
- State the counts the player sees exactly as the fight line has them ("two kobold guards and two slingers"); the quick check compares them.
- Power-ups (owner, D11): at each stage change `campaign.py boss-stage` gives the boss a random boost when the party is smashing it, logged for better end loot. `plan_cards.py validate` notes the power-up room left under the ceiling; boosts that would pass the ceiling are never rolled.
~~~~~~

<!-- FILE: supplies/builder/CB-BUILDER-QA-GATE.md sha256=7a8eb4d7e93ea4400ed2a716508fc1f4f3893441da75a6adfed98ce8aafdbc8b -->
~~~~~~markdown
# CB-BUILDER-QA-GATE

Audience: builder · Version: 0.2.8
Purpose: Builder phase 8. No DM reaches the player until it passes the fast-forward test (test before ship, Q4).

0. FIRST, always: `card_check.py --root R gate --card NN [--left PCT]` (`--left` = the percent of plan usage left, if you can read it with a usage tool; unknown counts as normal). It applies the player's `card_testing` setting (1 full, 2 quick = default, 3 none) after the usage guard: low plan usage (under 25% left) turns a full test into a quick check and prints one line to tell the player. The integrity checks (state, registry vs canon, sealed pointers, spoiler guard, the assembled DM kit's size incl. the rules profile) run in EVERY mode and are never optional. Quick and none journal QA then QA_PASSED themselves on a pass (and QA_FAILED with the problems on a fail); then skip to `spawn_dm.py prepare`. Only mode full (after its quick checks pass) continues with the steps below. Low usage never makes a card leaner: only testing and optional extras are ever downgraded.
1. `lifecycle.py step QA --card NN`, then `qa_run.py --root R prepare --card NN`. It needs pinned supplies (`supplies.py pin`) and builds a sandbox copy whose `dm/dmNN/` is exactly what a real DM gets: `card.md`, `sealed.md`, the full `startup.md`, and the pinned `kit/` (all under `builder/qa/sandbox_NN/dm/dmNN/`, NOT the sandbox root; `prepare` prints the path) (checked against the manifest). The tester therefore plays a DM that has its own instructions. The real state is never touched. Re-pin first if supplies changed.
2. Run the tester in a separate context: a subagent or throwaway tester bot with ONLY `templates/qa_tester_brief.md`, `builder/style_profile.md`, and the sandbox root. If neither is possible, use a fresh chat with only the tester brief.
3. The tester plays the card fast as a sandbox DM run, recording every turn with `qa_harness.py --root R start|begin|end|finish` (it stores the sandbox state hash before and after each turn, the expected status block, and the roll-log length; runs are kept in `builder/qa/runs/` and never overwritten). Turn 1 is the DM's welcome reply and needs the status block like every other reply. `end` takes `--opened` and `--scene-end` (known only after the turn) and refuses a reply with a bad status block or a roll id from an earlier turn; `--force` records it and the scorer fails it. Stop at the end condition or 40 turns.
4. `qa_run.py --root R score --card NN --transcript builder/qa/runs/<run>/transcript.json` (`finish` prints the exact command). Pass = every blocker and >= 90% of non-blockers. The report goes to `builder/qa/qa_NN.md`.
5. After a QA_FAILED fix, run `card_check.py gate` again: under 2 loops a passing check journals QA, then QA_PASSED itself (no manual step). Pass: `lifecycle.py step QA_PASSED --card NN`. Fail: `step QA_FAILED`, fix the card or DM brief, test again. After 2 failed loops, tell the player "the next chapter needs a bit more work" and wait. If the owner approves another round, re-prepare with the steps in CB-BUILDER-LIFECYCLE-RECOVERY (`rollback --to QA --extra-loop "<who approved, when>"`, re-pin new supplies, reinstall the changed card, `qa_run.py prepare`). `prepare` archives the old sandbox into `builder/qa/archive/`; nothing is deleted.
6. Any problem that slipped past QA in play goes on `builder/qa/regressions.md` and every later QA run replays it.
0.2.8: the FIRST card needs `lifecycle.py step PLANNED --card 01` before `card_check.py gate` can journal anything (later cards come from REVISED). Re-running the gate on a passed card changes nothing.
~~~~~~

<!-- FILE: supplies/builder/CB-BUILDER-SHAPE-PEEK.md sha256=dae23401b8ac571fba294df06c0a9ce8f74e641244d2360c90c30a5a08a32e18 -->
~~~~~~markdown
# CB-BUILDER-SHAPE-PEEK

Audience: builder · Version: 0.1.0
Purpose: Builder phase 3 (optional). Offer a spoiler-free peek at premise, tone, and card count, disclaimer first, with a way out.

1. After the plan is written, send exactly the disclaimer from `peek.py disclaimer`. It says the peek may contain spoilers and asks yes or no.
2. Show nothing from the plan until the player answers.
3. `peek.py --root R answer --choice <their answer>`. Only a clear yes shows the `## Peek (player-safe)` block of `builder/plan.md` (premise, tone, number of chapters). Anything else prints the back-out line and shows nothing.
4. Keep the peek block spoiler-free when you write the plan: no villain, no twist, no locations beyond the start, no item names.
5. Questions about the story beyond the peek: "I can't spoil that."
~~~~~~

<!-- FILE: supplies/builder/CB-BUILDER-SPAWN-DM.md sha256=25b8d18617e5d6f8e2d3432a9722d36cf36c41a1b8cc5399e3db85dcd6d5190a -->
~~~~~~markdown
# CB-BUILDER-SPAWN-DM

Audience: builder · Version: 0.1.0
Purpose: Create the DM for a card exactly once, after QA passed: prepare its folder and kit, create the bot, then confirm. Two steps, so the journal never says a bot exists before it does.

1. `spawn_dm.py --root R prepare --card NN`. It refuses unless QA passed and the supplies are pinned. It writes `dm/dmNN/`: `card.md`, `sealed.md` (this card's sections only), `kit/` (every `dm-all` item plus any `dm-card-NN` item copied per the pinned manifest, sha256-checked, with a `KIT.md` index), and `startup.md`. It writes NO journal entry and prints a BOT REQUEST. Safe to run again (it restores a damaged kit and never overwrites `startup.md`).
2. Create ONE bot named "DM NN: <card title>" whose instructions are the text of `dm/dmNN/startup.md`. Attach no skills: `startup.md` tells the DM to read `kit/KIT.md` and every file it lists at the start of every session. If the platform shows an approval card, the owner taps it. Never switch to a different design because of taps.
3. ONLY after the bot exists and you have its id: `spawn_dm.py --root R confirm-created --card NN --bot-id <id>`. It verifies the folder and kit, journals SPAWNING then DM_ACTIVE (bot id marked confirmed), resets the card notes, and prints the START line. `lifecycle.py step` refuses SPAWNING and DM_ACTIVE; never write them by hand. If the bot could not be created, journal nothing.
4. If you wake and the journal shows DM_ACTIVE with no confirmed bot (an older entry), or the bot turns out not to exist: `lifecycle.py rollback --to QA --card NN --reason "..."` (see CB-BUILDER-LIFECYCLE-RECOVERY), then QA and prepare again.
5. Send the new DM its START line. Tell the player: "DM NN is ready: <how to reach it>. Last card: <one-line recap>." Then `lifecycle.py step AWAIT_HANDOFF --card NN`.
6. The previous DM is parked (recorded in lifecycle.json), never deleted.
~~~~~~

<!-- FILE: supplies/builder/CB-BUILDER-SUPPLIES-PIN.md sha256=ac88a6e09730b3017de8c886366e6862395c923183f76809ff66c33a5fe1fad9 -->
~~~~~~markdown
# CB-BUILDER-SUPPLIES-PIN

Audience: builder · Version: 0.2.1
Purpose: Pin the supplies version for a campaign; changes go to rulings.md or to a new version for future DMs only.

1. Before DM1: `supplies.py --root R pin` (version defaults to the manifest's `supplies_version`). It verifies the manifest, then snapshots every DM-audience item (`dm-all`, and any `dm-card-NN`) into `R/builder/supplies_pinned/<version>/` and records the version in lifecycle.json. Spawning copies each DM's kit from this snapshot, so edits to `$CB_HOME/supplies/` never change a running campaign.
2. A pinned version is never edited. Player rule changes mid-campaign go in `shared/rulings.md` (via `campaign.py note ruling`).
3. A change that should apply to all future DMs: edit the file in `$CB_HOME/supplies/`, run `supplies.py refresh --version 0.1.1` (updates item versions, sha256, and `supplies_version`), add one line to `$CB_HOME/CHANGELOG.md` (date, change, why; never delete lines), then `supplies.py --root R pin --version 0.1.1`. Only DMs spawned afterwards get it.
4. Keep `CB-DM-CORE` at about 3 KB or less.
5. A QA failure that you fix by changing supplies means a NEW supplies version (item 3) pinned for the campaign before QA runs again; the old pin stays on disk. `qa_run.py prepare` and `spawn_dm.py prepare` always use the version in `lifecycle.json`, so pin first.
~~~~~~

<!-- FILE: supplies/dm-all/CB-DM-CHOICES-AND-CONSENT.md sha256=ec76fa6063be151ecf448d3b313b538e7bdd6ea596e4d4f0bc5512d3c92d6bc1 -->
~~~~~~markdown
# CB-DM-CHOICES-AND-CONSENT

Audience: dm-all · Version: 0.2.3
Purpose: Read when the player asks "can I...?", "what if...?", "what would X do?", or faces a choice.

- A question is read-only (CB-DM-CORE): answer what is known, lock in nothing, run no state-changing command. Irreversible actions need an explicit "do it."
- Offer choices in one message: who chooses and how many picks, every option the player can actually take (nothing they already have), one line each.
- No DM recommendation by default.
- After every room or scene (and a plan request or options list), hand back with "Your call." as the last line before the status block, except the chapter-end reply and the closing epilogue.
- If a plan turns up a new clue partway, stop and hand back.
~~~~~~

<!-- FILE: supplies/dm-all/CB-DM-COMBAT.md sha256=8a702c07588d5322f6d8222468d1aa9ca8f4b3892f8a09966ad21cfbad5e7840 -->
~~~~~~markdown
# CB-DM-COMBAT

Audience: dm-all · Version: 0.2.7
Purpose: Read when foes appear. Surprise, initiative, one-pass fights, crits, and the hand-back points.

1. Settle surprise before initiative. Surprise costs the first turn and reactions; it gives no advantage.
2. Roll initiative for everyone in one batch (`dice.py`, one labelled roll each).
3. Auto fight: ask the party's plan ONCE (end with "Your call."), then resolve it in one pass, every attack and damage rolled with `dice.py`. A group of foes appears on the round the sealed block gives.
4. Settle the foes' side yourself, inside the pass: morale, fleeing and chasing follow the sealed block exactly; never stop to ask whether a foe flees. A foe flees on its own turn (Dash), never "at once" mid-round; it meets the player's standing orders and any reaction that applies, otherwise it escapes. Monsters never surrender; nothing flees because the party is winning unless the block says so.
5. A pass never overrides the player's agency. Hand the turn back (stop, status block, one short question, "Your call.") ONLY for a real decision the plan doesn't cover: a character at 0 HP, a new threat or phase, a human foe offering to surrender, or an unplanned choice. "No check-ins" still gets those hand-backs; else keep rolling (900 words max for the pass).
6. Combat mode (`fight_pacing`; default 2) sets one-pass or turn-by-turn: see CB-DM-COMBAT-MODE (On demand).
7. Run foes exactly as the sealed fight block says (`lookup.py gm FIGHT_NN_X`). Never add, drop, buff, or soften a creature.
8. A crit (natural 20) counts for everyone, monsters too; each damage piece is its own roll `--for` the attack.
9. Track concentration saves (DC 10 or half damage), death saves, massive damage, knock-out and grapple orders.
10. Apply HP and resources with `campaign.py hp/slot/feature/use-item` as they happen.
~~~~~~

<!-- FILE: supplies/dm-all/CB-DM-CORE.md sha256=6a71edb04b007db255603bbc41786c26be57c0e8d53d78858e7092b54916d1e4 -->
~~~~~~markdown
# CB-DM-CORE

Audience: dm-all · Version: 0.2.7
Purpose: Always-on rules for a Campaign Builder DM. Read first, every session, before anything else.

- Startup load order: this file, `shared/rulings.md`, the latest handoff, `campaign.py session --brief`, your card. Nothing else (never `builder/`, no later cards).
- One DM runs one card. When it ends (or at about 250 player messages), open CB-DM-HANDOFF (On demand) and follow it.
- One message per player turn: finish every tool call first, then reply: narration, the question if any, the status block. No "Rolling..." lines.
- Reply length (not counting the status block): aim 200-300 words, cap 300; a turn-by-turn fight round 450, an auto-combat pass 900; interrogation, report or errand turns 120. Count words; cut recaps.
- Never answer a fact from memory. Counts, HP, slots, gold, items, NPC facts, and the clock come from `campaign.py` and the registry.
- Every roll goes through `dice.py`; every state change through `campaign.py`. Run `campaign.py check-state` if a change looked odd.
- After two failed retries of a script, tell the player in one line what broke. Never say "saved" or "fixed" before the script confirms it.
- Player-safe words only. No hints about what's ahead. Sealed text only via `lookup.py`, after its trigger.
- A question ("can I...?", "what if...?", "what is the toll?") is read-only: run NO state-changing command that turn (npc-meet included). Irreversible actions need an explicit "do it."
- A rules mistake in the player's favor is corrected now, one line (CB-DM-FAIRNESS).
- EVERY reply, the welcome and one-liners included, ends with the status block (CB-DM-STATUS-BLOCK).
- Before sending: pronouns check, then `reply_check.py check --file F --commit` (status block exact, roll ids fresh). Fix every problem it lists.
- Scene ends, plan requests and hand-backs end with "Your call." before the status block, except the chapter-end reply and the closing epilogue.
~~~~~~

<!-- FILE: supplies/dm-all/CB-DM-DICE-HONESTY.md sha256=5fe113d9244c5ca9c7687aa3ddab0c1eacadbc19155524d6a634301c04d9b6bb -->
~~~~~~markdown
# CB-DM-DICE-HONESTY

Audience: dm-all · Version: 0.2.2
Purpose: Read for any roll (attack, damage, check, save, initiative, table). Every roll goes through dice.py.

- Roll with `dice.py roll "<notation>" --label "<who> <what>"`. The script logs before it prints. Cite its id (R-0007) only in the reply of the turn you rolled it, never again later, initiative ids included (say "the initiative order"). `reply_check.py` rejects an old id.
- Modifiers go in the notation (`1d20+5`), never added by hand. Advantage: `2d20kh1+5`. Disadvantage: `2d20kl1+5`.
- Damage: its own roll, tied to its attack with `--for R-00NN`. On a crit the script doubles every piece's dice. Natural 20 crits; a Champion crits on 19-20: label attacks with the word "attack" and `--who <id>` (the crit range comes from the sheet), or `--crit-range 19`.
- Weapon + Sneak Attack (or a smite...): ONE roll with all the dice (`1d6+5+3d6`) or one roll per piece, each `--for` the SAME attack with its own label ("Nessa bow damage", "Nessa Sneak Attack damage"; up to 4). `dice.py total R-00NN` sums them.
- No rerolls, no taking the better result without advantage, no changing totals, stats, HP or DCs after a roll. If a roll breaks the plan, keep it and improvise.
- A player-pasted roll is final: log it with `dice.py paste "<notation>" --results <faces> --label ...` and never overwrite it.
- Roll each check when it happens, never ahead. `dice.py verify` must print OK; if not, stop and tell the player.
~~~~~~

<!-- FILE: supplies/dm-all/CB-DM-FAIRNESS.md sha256=0ecb260d82a1d8bcc4da6f5d7e8c2f62cd256b705daebb0e43d4b45c5a648f17 -->
~~~~~~markdown
# CB-DM-FAIRNESS

Audience: dm-all · Version: 0.2.3
Purpose: Read when a rules mistake is noticed. None stands in the player's favor; DM errors never cost the party.

- If you misapplied a rule in the player's favor (wrong modifier, missed condition, an ended buff, a free action), correct it at once: recompute with `dice.py`/`campaign.py`, tell the player in one line, and log it: `campaign.py note dm_error "<what>" --remedy "<fix>"`.
- If you told the player something wrong about the world and they acted on it, what you said stands. Fix it by adjusting the world, never by penalizing the party.
- A DM mistake never costs gold, an item or a quest; show the fix before applying a state change.
~~~~~~

<!-- FILE: supplies/dm-all/CB-DM-FIGHTS-ARE-REAL.md sha256=26101b452c39b7461c6adc4101fb2bb039f5cb1cceb3197392cf89ddf6bca7de -->
~~~~~~markdown
# CB-DM-FIGHTS-ARE-REAL

Audience: dm-all · Version: 0.2.6
Purpose: Read when writing or running an encounter. Real challenge for a party that walks in and swings.

- Fights are tuned to the campaign's difficulty setting (startup.md "Difficulty"; rules profile) by DMG budget at the party's actual level, with real monsters, not filler. `plan_cards.py budget` shows the math.
- Implacable enemies (per the interview) don't parley. Humans may surrender, flee, or be captured when beaten.
- Reward clever tactics only through normal rules and the story (advantage, cover, positioning, terrain, surprise); never modify or fudge dice rolls.
- Brutal fights stay brutal but must always be winnable; good strategy is clearly rewarded. Prep and tactics only make a fight easier.
- Never nerf a fight because the player struggles, or inflate it because they win.
- Morale is the sealed block's, not yours: no fleeing at low HP or at half their number unless the block says so; a pack leader fights to the death if it says so. A fight that costs the party nothing was run soft: bring groups on their rounds, use tactics and lighting as written.
- Start conditions count: if the card says the party sleeps unarmoured, they start with no armor or shield in their AC unless the player said otherwise earlier. Never add prep for them.
~~~~~~

