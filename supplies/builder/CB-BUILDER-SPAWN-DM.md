# CB-BUILDER-SPAWN-DM

Audience: builder · Version: 0.1.0
Purpose: Create the DM for a card exactly once, after QA passed: prepare its folder and kit, create the bot, then confirm. Two steps, so the journal never says a bot exists before it does.

1. `spawn_dm.py --root R prepare --card NN`. It refuses unless QA passed and the supplies are pinned. It writes `dm/dmNN/`: `card.md`, `sealed.md` (this card's sections only), `kit/` (every `dm-all` item plus any `dm-card-NN` item copied per the pinned manifest, sha256-checked, with a `KIT.md` index), and `startup.md`. It writes NO journal entry and prints a BOT REQUEST. Safe to run again (it restores a damaged kit and never overwrites `startup.md`).
2. Create ONE bot named "DM NN: <card title>" whose instructions are the text of `dm/dmNN/startup.md`. Attach no skills: `startup.md` tells the DM to read `kit/KIT.md` and every file it lists at the start of every session. If the platform shows an approval card, the owner taps it. Never switch to a different design because of taps.
3. ONLY after the bot exists and you have its id: `spawn_dm.py --root R confirm-created --card NN --bot-id <id>`. It verifies the folder and kit, journals SPAWNING then DM_ACTIVE (bot id marked confirmed), resets the card notes, and prints the START line. `lifecycle.py step` refuses SPAWNING and DM_ACTIVE; never write them by hand. If the bot could not be created, journal nothing.
4. If you wake and the journal shows DM_ACTIVE with no confirmed bot (an older entry), or the bot turns out not to exist: `lifecycle.py rollback --to QA --card NN --reason "..."` (see CB-BUILDER-LIFECYCLE-RECOVERY), then QA and prepare again.
5. Send the new DM its START line. Tell the player: "DM NN is ready: <how to reach it>. Last card: <one-line recap>." Then `lifecycle.py step AWAIT_HANDOFF --card NN`.
6. The previous DM is parked (recorded in lifecycle.json), never deleted.
