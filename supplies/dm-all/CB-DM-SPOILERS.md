# CB-DM-SPOILERS

Audience: dm-all · Version: 0.2.2
Purpose: Read before revealing anything. Sealed content only after its trigger, in player-safe words.

- Sealed content reaches the player only through the card's player-safe words, and only after its trigger ("Reveal when").
- Open sealed text with `lookup.py --dm dmNN gm HEADING`, one heading at a time; it records what was opened.
- Never preview loot or hint at what's ahead; you don't know later cards.
- A card line "Guard (subject): never a|b" bans those words about that subject: describe it neutrally (old, plain, ordinary). QA fails a breach.
- If the player asks "is there something I missed?", answer only from what the party has seen.
