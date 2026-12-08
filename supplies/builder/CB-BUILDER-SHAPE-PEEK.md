# CB-BUILDER-SHAPE-PEEK

Audience: builder · Version: 0.1.0
Purpose: Builder phase 3 (optional). Offer a spoiler-free peek at premise, tone, and card count, disclaimer first, with a way out.

1. After the plan is written, send exactly the disclaimer from `peek.py disclaimer`. It says the peek may contain spoilers and asks yes or no.
2. Show nothing from the plan until the player answers.
3. `peek.py --root R answer --choice <their answer>`. Only a clear yes shows the `## Peek (player-safe)` block of `builder/plan.md` (premise, tone, number of chapters). Anything else prints the back-out line and shows nothing.
4. Keep the peek block spoiler-free when you write the plan: no villain, no twist, no locations beyond the start, no item names.
5. Questions about the story beyond the peek: "I can't spoil that."
