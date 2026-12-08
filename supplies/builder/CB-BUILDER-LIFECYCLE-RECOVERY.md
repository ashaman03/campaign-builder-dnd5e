# CB-BUILDER-LIFECYCLE-RECOVERY

Audience: builder · Version: 0.2.1
Purpose: Builder, on every wake. Read the journal, resume at the last unfinished step, never act twice.

1. On every wake, run `lifecycle.py --root R resume` and do exactly what it says.
2. On a `HANDOFF_READY` ping, or when you find `handoffs/handoff_NN.done` without `.ack`: `lifecycle.py receive --card NN`. On pass it writes the .ack and prints the ACK line: send it to the DM. On fail, send no ACK; tell the DM the one-line reason and ask for a rewrite.
3. Trust only handoffs with a `.done` marker. A lone `.tmp` means the DM crashed mid-write; ask that DM to rerun `handoff.py write`.
4. If SPAWNING is the last step, check whether the bot exists before creating anything; if it does, `spawn_dm.py confirm-created --card NN --bot-id <id>`.
   Undo for a card that moved past QA by mistake (for example, a DM_ACTIVE entry with no bot): `lifecycle.py --root R rollback --to QA --card NN --reason "<why>"`. It moves the card back to QA, archives `dm/dmNN/` and the old journal into `archive/rollback_NN_<time>/`, and deletes nothing. It refuses if handoff files exist, if a confirmed bot is active (add `--park-bot` to park it), or if state changed after the DM started (add `--allow-state-changes` only after reading `state.json`). Use no other way to unstick the journal.
   After 2 failed QA loops the journal says to wait. Only if the owner approves another round: `lifecycle.py --root R rollback --to QA --card NN --reason "<fixes made>" --extra-loop "<who approved it, when>"` (without `--extra-loop` it refuses). It records the approval, archives the old journal, and grants 2 fresh QA loops. Then re-prepare, in this order: (a) `supplies.py --root R pin --version <new>` if the supplies changed (the manifest must be refreshed first; a pinned version is never edited); (b) `plan_cards.py --root R install --source $CB_HOME/content/<set> --level N --cards NN` if the card changed (it archives the old card and leaves the other cards and the canon registry alone); (c) `plan_cards.py --root R validate --card NN`; (d) `qa_run.py --root R prepare --card NN` (archives the old sandbox); (e) run the tester with `qa_harness.py`. Never edit `state.json`, a card or the journal by hand.
5. A DM that dies mid-card: generate a mid-card handoff from state.json and the card's resume point, and tell the player in one line.
6. There is no watchdog routine (removed 2026-12-05). Never create one. On every wake, run `lifecycle.py resume` and scan `handoffs/` for a `.done` file with no `.ack`.
