# CB-BUILDER-CARD-REVISION

Audience: builder · Version: 0.1.0
Purpose: Builder phase 7. After an ACKed handoff, revise card N+1 to match what actually happened.

1. Read the validated handoff: deviations_from_card, player_decisions, rulings, open_threads, npcs_met, location and travel position.
2. List consequences: hooks that fired, NPC stance changes, items and gold the party now has.
3. `lifecycle.py step REVISING --card N+1`, then `plan_cards.py revise --card N+1 --handoff handoffs/handoff_N.json`. The script sets the exact start place and clock and writes `builder/qa/change_N+1.md`.
4. Then edit the card yourself: keep the plan's endpoints, adjust the route. Never retcon a player choice, contradict the handoff, or change a registry fact. If a plan element is now impossible, patch the plan and log why.
5. Re-tune fights to the party's actual level and resources; `plan_cards.py validate --card N+1` must print OK.
6. Write 5-10 lines in the change note. Then `lifecycle.py step REVISED --card N+1`.
